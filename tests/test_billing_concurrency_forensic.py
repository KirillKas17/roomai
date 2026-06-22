import asyncio
import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from datetime import datetime, timedelta
from sqlalchemy import select

from main import app
from core.database.models import UserSubscriptionDB, RuStorePurchaseDB, Task as DBTask, Project as DBProject
from core.cache.service import MemoryCache
from core.pipeline.executor import PipelineExecutor
from core.events.dispatcher import EventDispatcher
from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest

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
    from core.events.dispatcher import EventDispatcher
    from core.queue.manager import TaskQueue
    dispatcher = EventDispatcher()
    app.state.event_dispatcher = dispatcher
    app.state.task_queue = TaskQueue(dispatcher)
    yield

@pytest.mark.asyncio
async def test_concurrent_purchase_verification(db_session):
    """
    Проверяет защиту от гонки при одновременной верификации покупки в RuStore.
    Гарантирует, что только один запрос начисляет баланс, а остальные
    либо отклоняются с 400 (sequential/concurrency), либо откатываются с ошибкой,
    не допуская двойного начисления кредитов.
    """
    transport = ASGITransport(app=app)
    user_id = f"user_pb_concurrent_{uuid.uuid4()}"
    purchase_id = f"purchase_{uuid.uuid4()}"
    verify_payload = {
        "user_id": user_id,
        "purchase_id": purchase_id,
        "product_id": "roomai_pro_monthly",
        "purchase_token": "token_123"
    }

    # Инициализируем подписку в БД
    sub = UserSubscriptionDB(user_id=user_id, is_pro=0, free_generations_left=3)
    db_session.add(sub)
    await db_session.commit()

    # Запускаем 5 параллельных запросов
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        tasks = [
            ac.post("/api/v1/mobile/billing/verify", json=verify_payload)
            for _ in range(5)
        ]
        responses = await asyncio.gather(*tasks, return_exceptions=True)

    # Проверяем, что хотя бы один запрос завершился успешно (200)
    success_count = sum(1 for r in responses if not isinstance(r, Exception) and r.status_code == 200)
    error_400_count = sum(1 for r in responses if not isinstance(r, Exception) and r.status_code == 400)
    error_500_count = sum(1 for r in responses if not isinstance(r, Exception) and r.status_code == 500)
    integrity_error_count = sum(1 for r in responses if isinstance(r, Exception) and "UNIQUE constraint failed" in str(r))
    exceptions = [r for r in responses if isinstance(r, Exception)]
    other_statuses = [r.status_code for r in responses if not isinstance(r, Exception) and r.status_code not in (200, 400, 500)]

    assert success_count >= 1, f"Expected at least 1 success, got {success_count}. Responses: {[r.status_code if not isinstance(r, Exception) else type(r) for r in responses]}"
    # Остальные 4 должны быть либо 400, либо 500, либо IntegrityError (UNIQUE constraint failed на insert), либо 200 (идемпотентный возврат)
    assert success_count + error_400_count + error_500_count + integrity_error_count == 5, f"Exceptions: {exceptions}, Other statuses: {other_statuses}"

    # Проверяем баланс в базе данных (должно увеличиться ровно на 1000 один раз, итого 1003)
    await db_session.close() # Close session to bypass SQLAlchemy caching
    
    from core.database.session import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        res = await session.execute(
            select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == user_id)
        )
        updated_sub = res.scalars().first()
        assert updated_sub.free_generations_left == 1003
        assert updated_sub.is_pro == 1

        # Проверяем, что в таблице покупок ровно 1 запись
        purchases_res = await session.execute(
            select(RuStorePurchaseDB).where(RuStorePurchaseDB.purchase_id == purchase_id)
        )
        purchases = purchases_res.scalars().all()
        assert len(purchases) == 1

@pytest.mark.asyncio
async def test_concurrent_refund_protection(db_session):
    """
    Проверяет защиту от двойного возврата кредитов (double-refund protection)
    при одновременном сбое/отмене одной и той же задачи воркерами.
    """
    user_id = f"user_ref_concurrent_{uuid.uuid4()}"
    project_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())

    # Инициализируем проект и подписку
    db_session.add(DBProject(id=project_id, name="Test Project"))
    sub = UserSubscriptionDB(user_id=user_id, is_pro=0, free_generations_left=3)
    db_session.add(sub)

    # Инициализируем задачу
    task_payload = GenerationRequest(
        project_id=project_id,
        user_id=user_id,
        prompt="Test",
        image_path="test.jpg"
    )
    db_task = DBTask(
        id=task_id,
        project_id=project_id,
        status="processing",
        payload=task_payload.model_dump(mode='json'),
        result={"metadata": {"charged": True}},
        trace_id="test-trace-refund",
        is_refunded=0
    )
    db_session.add(db_task)
    await db_session.commit()

    dispatcher = EventDispatcher()
    
    # Создадим 5 отдельных инстансов исполнителя, использующих свои сессии
    from core.database.session import AsyncSessionLocal
    executors = [PipelineExecutor(dispatcher, session_factory=AsyncSessionLocal) for _ in range(5)]

    # Создаем DTO для выполнения возврата
    task_dto = TaskDTO(
        id=task_id,
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.PROCESSING,
        payload=task_payload,
        result={"metadata": {"charged": True}},
        trace_id="trace_ref"
    )

    # Запускаем concurrent _refund_credit_if_needed
    tasks = [
        executor._refund_credit_if_needed(task_dto)
        for executor in executors
    ]
    await asyncio.gather(*tasks)

    # Проверяем баланс в базе данных (должен увеличиться ровно на 1, итого 4)
    async with AsyncSessionLocal() as session:
        res_sub = await session.execute(
            select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == user_id)
        )
        updated_sub = res_sub.scalars().first()
        assert updated_sub.free_generations_left == 4

        res_task = await session.execute(
            select(DBTask).where(DBTask.id == task_id)
        )
        updated_task = res_task.scalars().first()
        assert updated_task.is_refunded == 1

@pytest.mark.asyncio
async def test_concurrent_cancellation_refund(db_session):
    """
    Проверяет защиту от гонки при одновременном вызове `/tasks/{task_id}/cancel`.
    """
    transport = ASGITransport(app=app)
    user_id = f"user_cancel_concurrent_{uuid.uuid4()}"
    project_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())

    db_session.add(DBProject(id=project_id, name="Test Project"))
    sub = UserSubscriptionDB(user_id=user_id, is_pro=0, free_generations_left=3)
    db_session.add(sub)

    task_payload = GenerationRequest(
        project_id=project_id,
        user_id=user_id,
        prompt="Test",
        image_path="test.jpg"
    )
    db_task = DBTask(
        id=task_id,
        project_id=project_id,
        status="processing",
        payload=task_payload.model_dump(mode='json'),
        result={"metadata": {"charged": True}},
        trace_id="test-trace-cancel",
        is_refunded=0
    )
    db_session.add(db_task)
    await db_session.commit()

    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        tasks = [
            ac.post(f"/api/v1/mobile/tasks/{task_id}/cancel")
            for _ in range(5)
        ]
        responses = await asyncio.gather(*tasks)

    # Должен быть только 1 успешный рефанд, баланс увеличился на 1, итого 4
    await db_session.close()
    
    from core.database.session import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        res_sub = await session.execute(
            select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == user_id)
        )
        updated_sub = res_sub.scalars().first()
        assert updated_sub.free_generations_left == 4

        res_task = await session.execute(
            select(DBTask).where(DBTask.id == task_id)
        )
        updated_task = res_task.scalars().first()
        assert updated_task.is_refunded == 1
        assert updated_task.status == "cancelled"
