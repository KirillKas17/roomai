import uuid
import pytest
from datetime import datetime, timedelta
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select

from main import app
from core.database.models import UserSubscriptionDB, Project as DBProject, Task as DBTask
from core.database.session import AsyncSessionLocal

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
async def test_session_commit_billing_dirty_flush_bypass(db_session):
    """
    Доказывает баг Billing dirty-flush bypass: при коммите сессии
    списание кредитов bulk-апдейтом перезаписывается старым значением
    из грязного объекта подписки, находящегося в памяти SQLAlchemy.
    """
    transport = ASGITransport(app=app)
    user_id = f"user_dirty_flush_{uuid.uuid4()}"
    project_id = str(uuid.uuid4())

    # Инициализируем проект
    db_session.add(DBProject(id=project_id, name="Dirty Flush Project", user_id=user_id))
    
    # Подписка PRO, срок которой истек (чтобы сработал if sub.is_pro == 1 and sub.expires_at < utcnow())
    sub = UserSubscriptionDB(
        user_id=user_id,
        is_pro=1,
        free_generations_left=3,
        expires_at=datetime.utcnow() - timedelta(hours=1)
    )
    db_session.add(sub)
    await db_session.commit()

    # 1. Создаем сессию через API
    from core.security.auth import create_access_token
    token = create_access_token({"sub": user_id})
    headers = {"Authorization": f"Bearer {token}"}
    
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res_create = await ac.post("/api/v1/sessions/", json={"project_id": project_id}, headers=headers)
        assert res_create.status_code == 200
        session_id = res_create.json()["session_id"]

        # Добавляем команду
        await ac.post(
            f"/api/v1/sessions/{session_id}/command",
            headers=headers,
            json={
                "command_type": "remove_object",
                "payload": {"object_id": "obj_to_remove"}
            }
        )

        # 2. Вызываем коммит сессии, что запускает логику списания в sessions.py
        res_commit = await ac.post(
            f"/api/v1/sessions/{session_id}/commit",
            headers=headers,
            json={
                "image_path": "uploads/img.png",
                "user_id": user_id
            }
        )
        assert res_commit.status_code == 200

    # 3. Закрываем текущую сессию БД и открываем новую, чтобы прочитать реальное состояние базы
    await db_session.close()

    async with AsyncSessionLocal() as session:
        res_sub = await session.execute(
            select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == user_id)
        )
        updated_sub = res_sub.scalars().first()
        
        # Если баг присутствует, баланс останется 3, несмотря на успешный коммит и списание.
        # Если баг исправлен, баланс должен стать 2.
        # Для доказательства бага проверим, равен ли он 3 (баг подтвержден).
        assert updated_sub.free_generations_left == 2, f"Expected balance to be decremented to 2, but got {updated_sub.free_generations_left}"
        assert updated_sub.is_pro == 0
