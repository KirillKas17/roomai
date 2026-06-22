from typing import Optional, List
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from core.database.models import CheckpointDB

class CheckpointRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_checkpoint(self, task_id: str, stage: str, payload: dict, assets: List[str]) -> CheckpointDB:
        # Invalidate previous checkpoints for this task first
        await self.invalidate_checkpoints(task_id)
        
        checkpoint = CheckpointDB(
            task_id=task_id,
            stage=stage,
            payload=payload,
            assets=assets,
            status="active"
        )
        self.session.add(checkpoint)
        await self.session.commit()
        await self.session.refresh(checkpoint)
        return checkpoint

    async def get_latest_checkpoint(self, task_id: str) -> Optional[CheckpointDB]:
        result = await self.session.execute(
            select(CheckpointDB)
            .where(CheckpointDB.task_id == task_id, CheckpointDB.status == "active")
            .order_by(CheckpointDB.created_at.desc())
        )
        return result.scalars().first()

    async def invalidate_checkpoints(self, task_id: str) -> None:
        await self.session.execute(
            update(CheckpointDB)
            .where(CheckpointDB.task_id == task_id, CheckpointDB.status == "active")
            .values(status="stale")
        )
        await self.session.commit()

    async def get_all_active_checkpoints(self) -> List[CheckpointDB]:
        result = await self.session.execute(
            select(CheckpointDB).where(CheckpointDB.status == "active")
        )
        return list(result.scalars().all())
