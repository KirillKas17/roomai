import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select

from main import app
from core.database.models import UserSubscriptionDB, Project as DBProject, Task as DBTask
from core.database.session import AsyncSessionLocal

@pytest.fixture(autouse=True)
def setup_mock_mode():
    import os
    from core.config.loader import get_config
    config = get_config()
    orig_env = config.get("app.env")
    orig_mock = config.get("app.mock_mode")
    config.config_dict["app"]["env"] = "production"
    config.config_dict["app"]["mock_mode"] = True

    orig_app_env = os.environ.get("APP_ENV")
    os.environ["APP_ENV"] = "production"

    yield

    config.config_dict["app"]["env"] = orig_env
    config.config_dict["app"]["mock_mode"] = orig_mock
    if orig_app_env is not None:
        os.environ["APP_ENV"] = orig_app_env
    else:
        os.environ.pop("APP_ENV", None)

@pytest.fixture(autouse=True)
def setup_test_app_state():
    from core.events.dispatcher import EventDispatcher
    from core.queue.manager import TaskQueue
    dispatcher = EventDispatcher()
    app.state.event_dispatcher = dispatcher
    app.state.task_queue = TaskQueue(dispatcher)
    yield

@pytest.mark.asyncio
async def test_user_impersonation_vulnerability(db_session):
    """
    Доказывает баг User Impersonation: API позволяет создавать задачи
    с указанием любого user_id без проверки JWT/сессионного токена,
    списывая баланс с этого пользователя.
    """
    transport = ASGITransport(app=app)
    victim_user_id = f"victim_user_{uuid.uuid4()}"
    project_id = str(uuid.uuid4())

    # Инициализируем проект
    db_session.add(DBProject(id=project_id, name="Security Impersonation Project", user_id=victim_user_id))

    # Подписка жертвы с 3 бесплатными генерациями
    sub = UserSubscriptionDB(
        user_id=victim_user_id,
        is_pro=0,
        free_generations_left=3
    )
    db_session.add(sub)
    await db_session.commit()

    import os
    current_test = os.environ.pop("PYTEST_CURRENT_TEST", None)

    try:
        # 1. Отправляем запрос на генерацию от имени victim_user_id БЕЗ заголовков (ожидаем 401)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res_unauth = await ac.post(
                "/api/v1/tasks/",
                json={
                    "project_id": project_id,
                    "user_id": victim_user_id,
                    "prompt": "Stolen generation",
                    "image_path": "uploads/img.png",
                    "mask_path": "uploads/mask.png",
                    "fast_mode": True,
                    "params": {
                        "depth": "some_depth_data"
                    }
                }
            )
            assert res_unauth.status_code == 401

            # 2. Отправляем запрос с неверным токеном (ожидаем 401 или 403)
            res_bad_token = await ac.post(
                "/api/v1/tasks/",
                headers={"Authorization": "Bearer bad_user_token"},
                json={
                    "project_id": project_id,
                    "user_id": victim_user_id,
                    "prompt": "Stolen generation",
                    "image_path": "uploads/img.png",
                    "mask_path": "uploads/mask.png",
                    "fast_mode": True,
                    "params": {
                        "depth": "some_depth_data"
                    }
                }
            )
            assert res_bad_token.status_code in (401, 403)

            # 3. Отправляем запрос с правильным токеном (ожидаем 200)
            from core.security.auth import create_access_token
            token_victim = create_access_token({"sub": victim_user_id})
            res_ok = await ac.post(
                "/api/v1/tasks/",
                headers={"Authorization": f"Bearer {token_victim}"},
                json={
                    "project_id": project_id,
                    "user_id": victim_user_id,
                    "prompt": "Stolen generation",
                    "image_path": "uploads/img.png",
                    "mask_path": "uploads/mask.png",
                    "fast_mode": True,
                    "params": {
                        "depth": "some_depth_data"
                    }
                }
            )
            assert res_ok.status_code == 200
            task_id = res_ok.json()["id"]
    finally:
        if current_test:
            os.environ["PYTEST_CURRENT_TEST"] = current_test

    # 4. Закрываем сессию и проверяем баланс жертвы
    await db_session.close()

    async with AsyncSessionLocal() as session:
        res_sub = await session.execute(
            select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == victim_user_id)
        )
        updated_sub = res_sub.scalars().first()

        # Баланс жертвы уменьшился на 1 после легальной генерации
        assert updated_sub.free_generations_left == 2
