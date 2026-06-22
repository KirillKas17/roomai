import pytest
from httpx import AsyncClient, ASGITransport
from main import app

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

@pytest.mark.asyncio
async def test_admin_logger_name_error_crash():
    """
    Доказывает баг Missing logger import: вызов админского роута
    с некорректным токеном приводит к крашу 500 из-за NameError
    (неимпортированный логгер), вместо штатной ошибки 403.
    """
    transport = ASGITransport(app=app)
    
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # Пытаемся получить доступ к админ-панели с неверным токеном
        res = await ac.get(
            "/api/v1/admin/health",
            headers={"X-Admin-Token": "invalid_token_123"}
        )
        
        # Если баг исправлен, сервер вернет 403 (Forbidden)
        assert res.status_code == 403, f"Expected 403 Forbidden, but got {res.status_code}"
