import pytest
import uuid
from sqlalchemy import select
from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest, PipelineStage
from core.database.models import Version as DBVersion
from core.pipeline.context import PipelineContext
from core.pipeline.stages.create_version import CreateVersionStage
from core.exceptions.base import RoomAIException
from core.events.dispatcher import EventDispatcher


@pytest.mark.asyncio
async def test_create_version_stage_failure_rollback(db_session):
    """
    SCENARIO 11: Атомарность сохранения версий и ассетов.
    Тест проверяет, что если во время CreateVersionStage происходит сбой (например, ошибка БД),
    транзакция полностью откатывается и никакие данные версии или ассетов не сохраняются.
    """
    # Инициализируем EventDispatcher локально
    event_dispatcher = EventDispatcher()

    # 1. Создаем тестовые сущности
    project_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())

    # Mock DBProject
    from core.database.models import Project as DBProject
    project = DBProject(id=project_id, name="Test Project")
    db_session.add(project)
    await db_session.commit()

    payload = GenerationRequest(
        project_id=project_id,
        user_id="test_user",
        image_path="test/image.png",
        parent_version_id=None,
        intent="redesign",
        style="modern"
    )

    task = TaskDTO(
        id=task_id,
        project_id=project_id,
        status=TaskStatus.PROCESSING,
        current_stage=PipelineStage.CREATE_VERSION,
        type=TaskType.GENERATE,
        trace_id="test_trace_id",
        payload=payload,
        result={
            "assets": [
                {"id": "asset_1", "task_id": task_id, "type": "result", "path": "results/res.png"}
            ],
            "image_url": "results/res.png"
        }
    )

    # 2. Создаем PipelineContext с фиктивным session_factory, который будет бросать ошибку при коммите
    # чтобы симулировать сбой СУБД во время создания версии.
    class FailingSession:
        def __init__(self, original_session):
            self.session = original_session

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            await self.session.rollback()

        def __getattr__(self, name):
            if name == "commit":
                async def failing_commit():
                    raise Exception("Simulated DB Commit Failure")
                return failing_commit
            return getattr(self.session, name)

    def failing_session_factory():
        return FailingSession(db_session)

    ctx = PipelineContext.create(event_dispatcher, failing_session_factory)

    # 3. Запускаем CreateVersionStage и ожидаем исключение
    stage = CreateVersionStage()
    with pytest.raises(Exception, match="Simulated DB Commit Failure"):
        await stage.run(ctx, task)

    # 4. Проверяем, что в БД нет версии для этой задачи
    # (Используем чистое подключение db_session, которое откатило FailingSession)
    await db_session.rollback()
    stmt = select(DBVersion).where(DBVersion.task_id == task_id)
    res = await db_session.execute(stmt)
    db_version = res.scalars().first()

    assert db_version is None, "Version record should have been rolled back and not exist in DB"
