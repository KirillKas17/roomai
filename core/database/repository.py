from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.dto.models import GenerationRequest, PipelineStage, TaskDTO, TaskStatus, TaskType
from core.database.models import Task as DBTask


class TaskRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def _to_dto(self, db_task: DBTask) -> TaskDTO:
        # Reconstruct TaskDTO from DB model
        return TaskDTO(
            id=db_task.id,
            project_id=db_task.project_id,
            type=TaskType.GENERATE,  # Assuming generate for now
            status=TaskStatus(db_task.status),
            current_stage=PipelineStage(db_task.current_stage),
            payload=GenerationRequest(**db_task.payload) if db_task.payload else None,
            result=db_task.result,
            error=db_task.error,
            trace_id=db_task.trace_id,
            created_at=db_task.created_at,
            updated_at=db_task.updated_at
        )

    async def create(self, task_dto: TaskDTO) -> DBTask:
        db_task = DBTask(
            id=str(task_dto.id),
            project_id=str(task_dto.project_id),
            status=task_dto.status.value,
            current_stage=task_dto.current_stage.value,
            trace_id=task_dto.trace_id,
            payload=task_dto.payload.model_dump(mode='json') if task_dto.payload else {},
            result=task_dto.result,
            error=task_dto.error,
            created_at=task_dto.created_at,
            updated_at=task_dto.updated_at
        )
        self.session.add(db_task)
        await self.session.flush() # Ensure ID is generated/validated but don't commit
        return db_task

    async def get(self, task_id: str) -> TaskDTO | None:
        result = await self.session.execute(select(DBTask).where(DBTask.id == str(task_id)))
        db_task = result.scalars().first()
        if db_task:
            return self._to_dto(db_task)
        return None

    async def get_for_update(self, task_id: str) -> DBTask | None:
        """Fetch task with row-level lock (FOR UPDATE)."""
        result = await self.session.execute(
            select(DBTask)
            .where(DBTask.id == str(task_id))
            .with_for_update()
        )
        return result.scalars().first()

    async def update(self, task_dto: TaskDTO, auto_commit: bool = True) -> DBTask | None:
        result = await self.session.execute(select(DBTask).where(DBTask.id == str(task_dto.id)))
        db_task = result.scalars().first()
        if db_task:
            db_task.status = task_dto.status.value
            db_task.current_stage = task_dto.current_stage.value
            db_task.result = task_dto.result
            db_task.error = task_dto.error
            db_task.updated_at = datetime.utcnow()

            if db_task.status == "processing":
                from datetime import timedelta
                db_task.lease_expires_at = datetime.utcnow() + timedelta(seconds=300)
            elif db_task.status in ("completed", "failed", "cancelled"):
                db_task.lease_expires_at = None

            if auto_commit:
                await self.session.commit()
            return db_task
        return None

    async def get_pending_tasks(self) -> list[TaskDTO]:
        result = await self.session.execute(select(DBTask).where(DBTask.status == TaskStatus.PENDING.value))
        db_tasks = result.scalars().all()
        return [self._to_dto(task) for task in db_tasks]
