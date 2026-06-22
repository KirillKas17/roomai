import asyncio
import uuid
import pytest
from datetime import datetime, timedelta
from sqlalchemy import select

from main import app
from core.database.models import OutboxEventDB, Task as DBTask, UserSubscriptionDB
from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest
from core.queue.outbox_processor import OutboxProcessor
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
async def test_outbox_processor_success(db_session):
    """
    Проверяет успешный цикл обработки события в Outbox.
    Событие должно быть отправлено в очередь, а его статус в БД измениться на 'sent'.
    """
    dispatcher = EventDispatcher()
    queue = TaskQueue(dispatcher)
    processor = OutboxProcessor(queue)

    project_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())

    task_payload = GenerationRequest(
        project_id=project_id,
        user_id="user_outbox",
        prompt="Test Outbox Success",
        image_path="test.jpg"
    )

    db_task = DBTask(
        id=task_id,
        project_id=project_id,
        status=TaskStatus.PENDING.value,
        payload=task_payload.model_dump(mode='json'),
        result={"variants": [], "image_url": None, "metadata": {}},
        trace_id="trace-outbox-success"
    )
    db_session.add(db_task)

    outbox_event = OutboxEventDB(
        event_type="TASK_ENQUEUE",
        payload={"task_id": task_id},
        status="pending"
    )
    db_session.add(outbox_event)
    await db_session.commit()

    # Запускаем обработку событий один раз
    await processor.process_events()

    # Проверяем статус в очереди и в базе
    assert queue._queue.qsize() == 1
    enqueued_task = await queue._queue.get()
    assert str(enqueued_task.id) == task_id

    # Проверяем, что событие в БД теперь имеет статус 'sent'
    from core.database.session import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(OutboxEventDB).where(OutboxEventDB.id == outbox_event.id))
        db_ev = res.scalars().first()
        assert db_ev.status == "sent"
        assert db_ev.processed_at is not None

@pytest.mark.asyncio
async def test_outbox_processor_backoff_and_refund(db_session):
    """
    Проверяет логику экспоненциального бэкаффа при падении очереди (брокера).
    Если очередь бросает ошибку при вставке, событие должно остаться в статусе 'pending',
    инкрементировать попытки и рассчитать время следующей попытки.
    При превышении 10 попыток, событие должно пометиться как 'failed',
    задача отмениться, а баланс вернуться пользователю.
    """
    dispatcher = EventDispatcher()
    queue = TaskQueue(dispatcher)
    processor = OutboxProcessor(queue)

    project_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())
    user_id = f"user_backoff_{uuid.uuid4()}"

    # Создаем баланс
    sub = UserSubscriptionDB(user_id=user_id, is_pro=0, free_generations_left=3)
    db_session.add(sub)

    task_payload = GenerationRequest(
        project_id=project_id,
        user_id=user_id,
        prompt="Test Outbox Backoff",
        image_path="test.jpg"
    )

    db_task = DBTask(
        id=task_id,
        project_id=project_id,
        status="pending",
        payload=task_payload.model_dump(mode='json'),
        result={"metadata": {"charged": True}},
        trace_id="trace-outbox-fail",
        is_refunded=0
    )
    db_session.add(db_task)

    # 1. Тестируем первую неудачную попытку (с бэкаффом)
    outbox_event = OutboxEventDB(
        event_type="TASK_ENQUEUE",
        payload={"task_id": task_id},
        status="pending",
        retry_count=0
    )
    db_session.add(outbox_event)
    await db_session.commit()

    # Задаем ломаную очередь, бросающую исключение при enqueue
    from unittest import mock
    with mock.patch.object(queue, "enqueue", side_effect=ValueError("Queue is down")):
        await processor.process_events()

    # Проверяем, что статус события остался 'pending', но увеличился retry_count и задан next_retry_at
    from core.database.session import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(OutboxEventDB).where(OutboxEventDB.id == outbox_event.id))
        db_ev = res.scalars().first()
        assert db_ev.status == "pending"
        assert db_ev.retry_count == 1
        assert db_ev.next_retry_at is not None

        # Баланс пользователя не изменился (все еще 3)
        res_sub = await session.execute(select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == user_id))
        sub_db = res_sub.scalars().first()
        assert sub_db.free_generations_left == 3

    # 2. Тестируем лимит попыток (retry_count > 10)
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(OutboxEventDB).where(OutboxEventDB.id == outbox_event.id))
        db_ev = res.scalars().first()
        db_ev.retry_count = 10  # Установим 10 перед сбойной попыткой
        db_ev.next_retry_at = None  # Сбросим задержку
        await session.commit()

    with mock.patch.object(queue, "enqueue", side_effect=ValueError("Queue is down permanently")):
        await processor.process_events()

    # Проверяем, что событие в статусе 'failed', задача отменена (failed), баланс вернулся (+1)
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(OutboxEventDB).where(OutboxEventDB.id == outbox_event.id))
        db_ev = res.scalars().first()
        assert db_ev.status == "failed"

        res_task = await session.execute(select(DBTask).where(DBTask.id == task_id))
        db_tk = res_task.scalars().first()
        assert db_tk.status == "failed"
        assert db_tk.is_refunded == 1

        res_sub = await session.execute(select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == user_id))
        sub_db = res_sub.scalars().first()
        assert sub_db.free_generations_left == 4  # Баланс увеличился
