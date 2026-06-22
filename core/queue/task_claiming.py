import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Optional, List
from sqlalchemy import select, or_, and_, update
from sqlalchemy.ext.asyncio import AsyncSession
from core.database.models import Task as DBTask, WorkerDB
from core.database.repository import TaskRepository
from api.dto.models import TaskDTO, TaskStatus
from core.logging.logger import get_logger

logger = get_logger()

_sqlite_claim_lock = asyncio.Lock()

class TaskClaimingManager:
    @staticmethod
    async def claim_task(worker_id: str, session: AsyncSession, lease_duration_seconds: int = 60) -> Optional[TaskDTO]:
        """
        Attempts to atomically lease one pending, retryable-failed, or expired-lease task.
        Uses process-level lock for SQLite to simulate database row locks.
        """
        dialect = session.bind.dialect.name
        if dialect == "sqlite":
            async with _sqlite_claim_lock:
                return await TaskClaimingManager._claim_task_impl(worker_id, session, lease_duration_seconds)
        else:
            return await TaskClaimingManager._claim_task_impl(worker_id, session, lease_duration_seconds)

    @staticmethod
    async def _claim_task_impl(worker_id: str, session: AsyncSession, lease_duration_seconds: int = 60) -> Optional[TaskDTO]:
        dialect = session.bind.dialect.name
        
        # Select eligible tasks
        now = datetime.utcnow()
        query = select(DBTask).where(
            or_(
                DBTask.status == TaskStatus.PENDING.value,
                and_(
                    DBTask.status == TaskStatus.FAILED.value,
                    DBTask.retry_count < DBTask.max_retries
                ),
                and_(
                    DBTask.status == TaskStatus.PROCESSING.value,
                    DBTask.lease_expires_at < now
                )
            )
        ).order_by(DBTask.created_at.asc())

        # For PostgreSQL, use row locking to prevent concurrent workers from claiming the same task
        if dialect == "postgresql":
            query = query.with_for_update(skip_locked=True)
            
        result = await session.execute(query)
        db_task = result.scalars().first()
        
        if not db_task:
            return None
            
        # Deduplication / Idempotency check: if already running elsewhere within lease, skip
        # (Though query filters out started unless lease is expired)
        
        # If task was failed, increment retry count and capture retry lineage
        if db_task.status == TaskStatus.FAILED.value:
            db_task.retry_count += 1
            # Track retry lineage: create a cloned sub-task or just track on current
            logger.info(f"[TaskClaiming] Task {db_task.id} is being retried (attempt {db_task.retry_count}/{db_task.max_retries})")
            
        db_task.status = TaskStatus.PROCESSING.value
        db_task.worker_id = worker_id
        db_task.lease_expires_at = now + timedelta(seconds=lease_duration_seconds)
        db_task.updated_at = now
        
        await session.commit()
        await session.refresh(db_task)
        
        # Convert to DTO
        repo = TaskRepository(session)
        return repo._to_dto(db_task)

    @staticmethod
    async def release_task(task_id: str, session: AsyncSession) -> None:
        """Releases a leased task back to pending state."""
        result = await session.execute(select(DBTask).where(DBTask.id == task_id))
        db_task = result.scalars().first()
        if db_task and db_task.status == TaskStatus.PROCESSING.value:
            db_task.status = TaskStatus.PENDING.value
            db_task.worker_id = None
            db_task.lease_expires_at = None
            db_task.updated_at = datetime.utcnow()
            await session.commit()
            logger.info(f"[TaskClaiming] Released task {task_id}")

    @staticmethod
    async def heartbeat_worker(worker_id: str, session: AsyncSession, metadata: Optional[dict] = None) -> None:
        """Registers a worker or updates its heartbeat timestamp."""
        result = await session.execute(select(WorkerDB).where(WorkerDB.id == worker_id))
        db_worker = result.scalars().first()
        now = datetime.utcnow()
        if db_worker:
            db_worker.last_heartbeat = now
            db_worker.status = "active"
            if metadata:
                db_worker.metadata_json = metadata
        else:
            db_worker = WorkerDB(
                id=worker_id,
                status="active",
                last_heartbeat=now,
                metadata_json=metadata or {}
            )
            session.add(db_worker)
        await session.commit()

    @staticmethod
    async def detect_stale_workers(session: AsyncSession, stale_timeout_seconds: int = 30) -> List[str]:
        """
        Detects workers that haven't sent a heartbeat recently, marks them offline,
        and releases their currently leased tasks.
        """
        now = datetime.utcnow()
        cutoff = now - timedelta(seconds=stale_timeout_seconds)
        
        # Find active workers with expired heartbeat
        result = await session.execute(
            select(WorkerDB).where(WorkerDB.status == "active", WorkerDB.last_heartbeat < cutoff)
        )
        stale_workers = result.scalars().all()
        
        stale_ids = []
        for worker in stale_workers:
            worker.status = "offline"
            stale_ids.append(worker.id)
            logger.warning(f"[TaskClaiming] Detected stale worker: {worker.id}. Marking offline.")
            
            # Find and release all tasks currently leased by this worker
            tasks_result = await session.execute(
                select(DBTask).where(DBTask.worker_id == worker.id, DBTask.status == TaskStatus.PROCESSING.value)
            )
            for db_task in tasks_result.scalars().all():
                db_task.status = TaskStatus.PENDING.value
                db_task.worker_id = None
                db_task.lease_expires_at = None
                db_task.updated_at = now
                logger.warning(f"[TaskClaiming] Released task {db_task.id} from offline worker {worker.id}")
                
        if stale_ids:
            await session.commit()
            
        return stale_ids
