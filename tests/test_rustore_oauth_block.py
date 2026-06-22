import uuid
import os
import pytest
from httpx import AsyncClient, ASGITransport
from main import app

@pytest.fixture(autouse=True)
def setup_prod_env():
    from core.config.loader import get_config
    config = get_config()
    orig_env = config.get("app.env")
    orig_mock = config.get("app.mock_mode")
    # Переводим в прод для проверки реального поведения биллинга
    config.config_dict["app"]["env"] = "production"
    config.config_dict["app"]["mock_mode"] = False

    yield

    config.config_dict["app"]["env"] = orig_env
    config.config_dict["app"]["mock_mode"] = orig_mock

@pytest.mark.asyncio
async def test_rustore_billing_prod_rejection():
    """
    Доказывает баг RuStore OAuth integration: в продакшене
    любая попытка верификации чека RuStore отклоняется с кодом 403,
    так как OAuth2 интеграция отсутствует.
    """
    transport = ASGITransport(app=app)
    user_id = f"user_rustore_{uuid.uuid4()}"
    purchase_id = f"purchase_{uuid.uuid4()}"

    # Временно убираем PYTEST_CURRENT_TEST из os.environ, чтобы обойти тестовую заглушку
    current_test = os.environ.pop("PYTEST_CURRENT_TEST", None)

    try:
        from core.security.auth import create_access_token
        token = create_access_token({"sub": user_id})
        headers = {"Authorization": f"Bearer {token}"}
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/mobile/billing/verify",
                headers=headers,
                json={
                    "user_id": user_id,
                    "purchase_id": purchase_id,
                    "product_id": "roomai_pro_monthly",
                    "purchase_token": "prod_real_token_xyz"
                }
            )
            
            # В продакшене без OAuth2 верификация всегда падает с 403 Forbidden
            assert res.status_code == 403
            assert "Purchase verification failed" in res.json()["detail"]
    finally:
        if current_test:
            os.environ["PYTEST_CURRENT_TEST"] = current_test
