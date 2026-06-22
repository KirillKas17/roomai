import asyncio
import uuid
import pytest
from datetime import datetime, timedelta
from sqlalchemy import select, delete

from main import app
from core.database.models import Task as DBTask, Project as DBProject, UserSubscriptionDB
from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest, PipelineStage
from core.queue.manager import TaskQueue
from core.events.dispatcher import EventDispatcher

@pytest.fixture(autouse=True)
def setup_mock_mode():
    from core.config.loader import get_config
    config = get_config()
    orig_env = config.get("app.env")
    orig_mock = config.get("app.mock_mode")
    config.config_dict["app"]["env"] = "production"
    config.config_dict["app"]["mock_mode"] = True

    yield

    config.config_dict["app"]["env"] = orig_env
    config.config_dict["app"]["mock_mode"] = orig_mock

@pytest.fixture(autouse=True)
def setup_test_app_state():
    dispatcher = EventDispatcher()
    app.state.event_dispatcher = dispatcher
    app.state.task_queue = TaskQueue(dispatcher)
    yield

@pytest.mark.asyncio
async def test_task_max_attempts_dlq(db_session):
    """
    Проверяет, что при многократных сбоях задача отправляется в DLQ (Dead Letter Queue)
    после достижения максимального числа попыток (3).
    """
    dispatcher = EventDispatcher()
    queue = TaskQueue(dispatcher)
    project_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())

    db_session.add(DBProject(id=project_id, name="DLQ Project"))
    await db_session.commit()

    task_payload = GenerationRequest(
        project_id=project_id,
        user_id="user_123",
        prompt="Test DLQ",
        image_path="test.jpg"
    )

    task_dto = TaskDTO(
        id=task_id,
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=task_payload,
        result={"variants": [], "image_url": None, "metadata": {}},
        trace_id="trace-dlq"
    )

    db_task = DBTask(
        id=task_id,
        project_id=project_id,
        status=TaskStatus.PENDING.value,
        payload=task_payload.model_dump(mode='json'),
        result={"variants": [], "image_url": None, "metadata": {}},
        trace_id="trace-dlq"
    )
    db_session.add(db_task)
    await db_session.commit()

    # Задаем фейковый исполнитель, который всегда падает с ошибкой
    async def failing_executor(task):
        raise ValueError("Simulated crash")

    # Симулируем 4 попытки прогона через очередь
    # (после 3 попыток задача должна быть помечена как FAILED с ошибкой о DLQ)
    queue._task_attempts[task_id] = 3  # Установим 3 предыдущие попытки

    worker_task = asyncio.create_task(queue.start(failing_executor))
    await queue.enqueue(task_dto)

    # Даем поработать воркеру
    await asyncio.sleep(0.2)

    queue.stop()
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass

    # Проверяем финальный статус в базе
    from core.database.session import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(DBTask).where(DBTask.id == task_id))
        updated_task = res.scalars().first()
        assert updated_task.status == "failed"
        assert "exceeded limit of 3 attempts" in updated_task.error

@pytest.mark.asyncio
async def test_task_execution_timeout(db_session):
    """
    Проверяет прерывание задачи по таймауту, если выполнение затянулось.
    """
    dispatcher = EventDispatcher()
    queue = TaskQueue(dispatcher)
    project_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())

    db_session.add(DBProject(id=project_id, name="Timeout Project"))
    await db_session.commit()

    task_payload = GenerationRequest(
        project_id=project_id,
        user_id="user_123",
        prompt="Test Timeout",
        image_path="test.jpg"
    )

    task_dto = TaskDTO(
        id=task_id,
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=task_payload,
        result={"variants": [], "image_url": None, "metadata": {}},
        trace_id="trace-timeout"
    )

    db_task = DBTask(
        id=task_id,
        project_id=project_id,
        status=TaskStatus.PENDING.value,
        payload=task_payload.model_dump(mode='json'),
        result={"variants": [], "image_url": None, "metadata": {}},
        trace_id="trace-timeout"
    )
    db_session.add(db_task)
    await db_session.commit()

    # Исполнитель, который засыпает надолго
    async def slow_executor(task):
        await asyncio.sleep(10.0)

    # Переопределим таймаут в очереди для быстрого тестирования
    # Обычный таймаут равен 300, поставим 0.05
    from unittest import mock
    with mock.patch("core.queue.manager.time.time", return_value=0.0):
        worker_task = asyncio.create_task(queue.start(slow_executor))
        # Хак: подменяем константу таймаута внутри запущенной корутины через временный патч
        with mock.patch("core.queue.manager.asyncio.wait_for", side_effect=asyncio.TimeoutError):
            await queue.enqueue(task_dto)
            await asyncio.sleep(0.2)

    queue.stop()
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass

    # Убеждаемся, что статус переведен в failed с TimeoutError
    from core.database.session import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(DBTask).where(DBTask.id == task_id))
        updated_task = res.scalars().first()
        assert updated_task.status == "failed"
        assert "timed out" in updated_task.error

@pytest.mark.asyncio
async def test_coalesce_stale_previews(db_session):
    """
    Проверяет, что при добавлении новой превью-задачи в очередь
    старые необработанные превью-задачи для этого же проекта отменяются (coalesced).
    """
    dispatcher = EventDispatcher()
    queue = TaskQueue(dispatcher)
    project_id = str(uuid.uuid4())

    db_session.add(DBProject(id=project_id, name="Coalesce Project"))
    await db_session.commit()

    task_payload_old = GenerationRequest(
        project_id=project_id,
        user_id="user_123",
        prompt="Old Preview",
        image_path="test.jpg",
        fast_mode=True,
        preview_generation_epoch=1
    )
    task_payload_new = GenerationRequest(
        project_id=project_id,
        user_id="user_123",
        prompt="New Preview",
        image_path="test.jpg",
        fast_mode=True,
        preview_generation_epoch=2
    )

    t_old_id = str(uuid.uuid4())
    t_new_id = str(uuid.uuid4())

    task_old = TaskDTO(
        id=t_old_id, project_id=project_id, type=TaskType.GENERATE, status=TaskStatus.PENDING,
        payload=task_payload_old, result={"variants": [], "image_url": None, "metadata": {}}, trace_id="trace-old"
    )
    task_new = TaskDTO(
        id=t_new_id, project_id=project_id, type=TaskType.GENERATE, status=TaskStatus.PENDING,
        payload=task_payload_new, result={"variants": [], "image_url": None, "metadata": {}}, trace_id="trace-new"
    )

    db_session.add(DBTask(
        id=t_old_id, project_id=project_id, status=TaskStatus.PENDING.value,
        payload=task_payload_old.model_dump(mode='json'), trace_id="trace-old"
    ))
    db_session.add(DBTask(
        id=t_new_id, project_id=project_id, status=TaskStatus.PENDING.value,
        payload=task_payload_new.model_dump(mode='json'), trace_id="trace-new"
    ))
    await db_session.commit()

    # Ставим первую в очередь
    await queue.enqueue(task_old)
    # Ставим вторую (она должна отменить первую в очереди)
    await queue.enqueue(task_new)

    # Проверяем статусы в базе
    from core.database.session import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        res_old = await session.execute(select(DBTask).where(DBTask.id == t_old_id))
        db_old = res_old.scalars().first()
        assert db_old.status == "cancelled"
        assert "Superseeded" in db_old.error

        res_new = await session.execute(select(DBTask).where(DBTask.id == t_new_id))
        db_new = res_new.scalars().first()
        assert db_new.status == "pending"

@pytest.mark.asyncio
async def test_recover_orphaned_tasks_atomic(db_session):
    """
    Проверяет, что `_recover_orphaned_tasks` находит зависшие задачи
    и переводит их в `failed`, возвращая баланс пользователю.
    """
    dispatcher = EventDispatcher()
    queue = TaskQueue(dispatcher)
    project_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())
    user_id = f"user_rec_{uuid.uuid4()}"

    db_session.add(DBProject(id=project_id, name="Recovery Project"))
    sub = UserSubscriptionDB(user_id=user_id, is_pro=0, free_generations_left=3)
    db_session.add(sub)

    task_payload = GenerationRequest(
        project_id=project_id,
        user_id=user_id,
        prompt="Recovery test",
        image_path="test.jpg"
    )

    # Создаем зависшую задачу (статус processing, срок аренды в прошлом)
    db_task = DBTask(
        id=task_id,
        project_id=project_id,
        status="processing",
        payload=task_payload.model_dump(mode='json'),
        result={"metadata": {"charged": True}},
        trace_id="trace-recovery",
        is_refunded=0,
        lease_expires_at=datetime.utcnow() - timedelta(seconds=10)
    )
    db_session.add(db_task)
    await db_session.commit()

    # Запускаем восстановление
    await queue._recover_orphaned_tasks()

    # Проверяем статус задачи в БД (должен быть failed, is_refunded=1)
    from core.database.session import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        res_task = await session.execute(select(DBTask).where(DBTask.id == task_id))
        recovered_task = res_task.scalars().first()
        assert recovered_task.status == "failed"
        assert recovered_task.is_refunded == 1

        # Баланс пользователя должен увеличиться на 1, итого 4
        res_sub = await session.execute(select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == user_id))
        updated_sub = res_sub.scalars().first()
        assert updated_sub.free_generations_left == 4
