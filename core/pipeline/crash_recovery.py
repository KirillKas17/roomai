from typing import Optional, List
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from core.database.models import Task as DBTask, Asset as DBAsset, Version as DBVersion
from core.database.repositories.checkpoint_repository import CheckpointRepository
from core.database.repository import TaskRepository
from core.storage.asset_manager import AssetManager
from api.dto.models import TaskDTO, TaskStatus, PipelineStage
from core.logging.logger import get_logger
from core.observability.metrics_registry import MetricsRegistry

logger = get_logger()

class CrashRecoveryEngine:
    @staticmethod
    async def save_checkpoint(task_id: str, stage: PipelineStage, payload: dict, assets: List[str], session: AsyncSession) -> str:
        """Saves current pipeline stage and metadata checkpoint into database."""
        repo = CheckpointRepository(session)
        checkpoint = await repo.create_checkpoint(
            task_id=task_id,
            stage=stage.value,
            payload=payload,
            assets=assets
        )
        logger.info(f"[CrashRecovery] Saved checkpoint for Task {task_id} at stage {stage.value}")
        return checkpoint.id

    @staticmethod
    async def restore_from_checkpoint(task_id: str, session: AsyncSession) -> Optional[TaskDTO]:
        """
        Loads the latest active checkpoint for task and restores it,
        allowing the pipeline to resume from the last saved stage.
        """
        repo = CheckpointRepository(session)
        checkpoint = await repo.get_latest_checkpoint(task_id)
        if not checkpoint:
            logger.info(f"[CrashRecovery] No active checkpoint found for Task {task_id}")
            return None

        # Fetch the task
        task_repo = TaskRepository(session)
        task_dto = await task_repo.get(task_id)
        if not task_dto:
            return None

        # Restore state
        task_dto.current_stage = PipelineStage(checkpoint.stage)
        task_dto.status = TaskStatus.PENDING  # Queue back for execution
        if not task_dto.result:
            task_dto.result = {}
        task_dto.result.setdefault("metadata", {})["checkpoint"] = checkpoint.payload
        
        # Write back to database
        result = await session.execute(select(DBTask).where(DBTask.id == task_id))
        db_task = result.scalars().first()
        if db_task:
            db_task.current_stage = checkpoint.stage
            db_task.status = TaskStatus.PENDING.value
            db_task.result = task_dto.result
            await session.commit()
            
        MetricsRegistry.get_instance().record_checkpoint_recovery(task_id)
        logger.info(f"[CrashRecovery] Restored Task {task_id} to stage {checkpoint.stage} using checkpoint {checkpoint.id}")
        return task_dto

    @staticmethod
    async def clean_orphan_artifacts(session: AsyncSession) -> int:
        """
        Finds all assets uploaded by failed or interrupted tasks,
        cross-references them with successful version releases, and deletes orphaned files.
        """
        logger.info("[CrashRecovery] Running orphan artifact cleanup...")
        
        # 1. Fetch all assets from DB
        assets_res = await session.execute(select(DBAsset))
        all_assets = assets_res.scalars().all()
        
        # 2. Fetch all version artifacts (which are safe)
        versions_res = await session.execute(select(DBVersion))
        all_versions = versions_res.scalars().all()
        
        saved_urls = set()
        for version in all_versions:
            artifacts_list = version.artifacts or []
            for art in artifacts_list:
                if isinstance(art, dict) and "path" in art:
                    saved_urls.add(art["path"])
                elif hasattr(art, "path"):
                    saved_urls.add(art.path)

        # 3. Match and delete orphans
        asset_manager = AssetManager.get_instance()
        deleted_count = 0
        
        for asset in all_assets:
            if asset.path not in saved_urls:
                # Check task status
                task_res = await session.execute(select(DBTask).where(DBTask.id == asset.task_id))
                task = task_res.scalars().first()
                if task and task.status in [TaskStatus.FAILED.value, TaskStatus.CANCELLED.value]:
                    logger.info(f"[CrashRecovery] Deleting orphan asset: {asset.path} (Task status: {task.status})")
                    try:
                        await asset_manager.delete_asset(asset.path)
                        await session.delete(asset)
                        deleted_count += 1
                    except Exception as e:
                        logger.error(f"[CrashRecovery] Failed to delete orphan asset file {asset.path}: {e}")
                        
        if deleted_count > 0:
            await session.commit()
            logger.info(f"[CrashRecovery] Successfully purged {deleted_count} orphaned assets.")
            
        return deleted_count
