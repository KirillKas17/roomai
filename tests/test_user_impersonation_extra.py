import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from main import app
from core.database.models import UserSubscriptionDB, Project as DBProject, EditingSessionDB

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
async def test_smart_generate_and_commit_impersonation_protection(db_session):
    transport = ASGITransport(app=app)
    victim_user_id = f"victim_user_{uuid.uuid4()}"
    project_id = str(uuid.uuid4())
    session_id = str(uuid.uuid4())

    db_session.add(DBProject(id=project_id, name="Security Impersonation Extra", user_id=victim_user_id))
    sub = UserSubscriptionDB(user_id=victim_user_id, is_pro=0, free_generations_left=3)
    db_session.add(sub)
    
    # Create editing session for commit test
    session_db = EditingSessionDB(id=session_id, project_id=project_id, pending_operations=[{"type": "add", "command_type": "add"}])
    db_session.add(session_db)
    await db_session.commit()

    import os
    current_test = os.environ.pop("PYTEST_CURRENT_TEST", None)

    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # 1. POST /api/v1/mobile/smart-generate WITHOUT Authorization header
            res1 = await ac.post(
                "/api/v1/mobile/smart-generate",
                json={
                    "project_id": project_id,
                    "user_id": victim_user_id,
                    "imageId": "http://dummy/img.png",
                    "objects": [],
                    "changes": []
                }
            )
            assert res1.status_code == 401

            # 2. POST /api/v1/mobile/smart-generate with bad token
            from core.security.auth import create_access_token
            token_attacker = create_access_token({"sub": "attacker_user"})
            token_victim = create_access_token({"sub": victim_user_id})

            res2 = await ac.post(
                "/api/v1/mobile/smart-generate",
                headers={"Authorization": f"Bearer {token_attacker}"},
                json={
                    "project_id": project_id,
                    "user_id": victim_user_id,
                    "imageId": "http://dummy/img.png",
                    "objects": [],
                    "changes": []
                }
            )
            assert res2.status_code == 403

            # 3. POST /api/v1/mobile/smart-generate with correct token
            res3 = await ac.post(
                "/api/v1/mobile/smart-generate",
                headers={"Authorization": f"Bearer {token_victim}"},
                json={
                    "project_id": project_id,
                    "user_id": victim_user_id,
                    "imageId": "http://dummy/img.png",
                    "objects": [],
                    "changes": []
                }
            )
            # Should proceed to billing checks/mock mode, expected 200
            assert res3.status_code == 200

            # 4. POST /api/v1/sessions/{session_id}/commit WITHOUT Authorization header
            res4 = await ac.post(
                f"/api/v1/sessions/{session_id}/commit",
                json={
                    "image_path": "uploads/session_img.png",
                    "user_id": victim_user_id
                }
            )
            assert res4.status_code == 401

            # 5. POST /api/v1/sessions/{session_id}/commit with bad token
            res5 = await ac.post(
                f"/api/v1/sessions/{session_id}/commit",
                headers={"Authorization": f"Bearer {token_attacker}"},
                json={
                    "image_path": "uploads/session_img.png",
                    "user_id": victim_user_id
                }
            )
            assert res5.status_code == 403

            # 6. POST /api/v1/sessions/{session_id}/commit with correct token
            res6 = await ac.post(
                f"/api/v1/sessions/{session_id}/commit",
                headers={"Authorization": f"Bearer {token_victim}"},
                json={
                    "image_path": "uploads/session_img.png",
                    "user_id": victim_user_id
                }
            )
            # Should proceed, expected 200
            assert res6.status_code == 200
    finally:
        if current_test:
            os.environ["PYTEST_CURRENT_TEST"] = current_test
