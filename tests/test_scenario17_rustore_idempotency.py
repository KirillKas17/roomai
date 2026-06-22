import pytest
import uuid
from decimal import Decimal
from fastapi.testclient import TestClient
from main import app
from core.database.models import UserSubscriptionDB, RuStorePurchaseDB, Project as DBProject
from core.config.manager import ConfigManager
from sqlalchemy import select
from core.security.auth import create_access_token


@pytest.mark.asyncio
async def test_rustore_verify_idempotency(db_session, monkeypatch):
    """
    SCENARIO 17: Идемпотентность /billing/verify.
    При повторном запросе верификации с тем же purchase_id от того же пользователя
    должен возвращаться статус 200 OK с подпиской, а не 400 ошибка.
    """
    user_id = f"user_{uuid.uuid4().hex[:8]}"
    purchase_id = f"pur_{uuid.uuid4().hex[:8]}"
    
    # 1. Предварительно создаем подписку
    sub = UserSubscriptionDB(user_id=user_id, is_pro=1, free_generations_left=1000)
    db_session.add(sub)
    
    # Создаем уже верифицированную покупку
    purchase = RuStorePurchaseDB(
        purchase_id=purchase_id,
        user_id=user_id,
        product_id="pro_month",
        purchase_token="valid_token_123",
        status="active"
    )
    db_session.add(purchase)
    await db_session.commit()

    token = create_access_token({"sub": user_id})
    headers = {"Authorization": f"Bearer {token}"}

    with TestClient(app) as client:
        # Вызываем verify повторно
        resp = client.post(
            "/api/v1/mobile/billing/verify",
            json={
                "user_id": user_id,
                "purchase_id": purchase_id,
                "product_id": "pro_month",
                "purchase_token": "valid_token_123"
            },
            headers=headers
        )
        assert resp.status_code == 200, "Should return 200 OK for idempotent repeat request"
        assert resp.json()["is_pro"] is True


@pytest.mark.asyncio
async def test_rustore_prod_name_error(db_session, monkeypatch):
    """
    SCENARIO 18: Проверка OAuth2 RuStore интеграции на NameError в продакшене.
    Имитирует выполнение верификации на продакшене, перехватывая вызов oauth и purchases.
    """
    user_id = f"user_{uuid.uuid4().hex[:8]}"
    purchase_id = f"pur_{uuid.uuid4().hex[:8]}"

    # Настраиваем конфигурацию для RuStore
    config = ConfigManager.get_instance()
    monkeypatch.setitem(config.config_dict, "app", {"env": "production"})
    monkeypatch.setitem(config.config_dict, "rustore", {
        "company_id": "comp_123",
        "private_key": "key_123"
    })

    # Отключаем bypass режима тестирования для verify_with_rustore
    import os
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    # Мокаем httpx.AsyncClient.post и get
    import httpx

    class MockResponse:
        def __init__(self, json_data, status_code=200):
            self._json_data = json_data
            self.status_code = status_code
        def json(self):
            return self._json_data

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass
        async def post(self, url, json=None, **kwargs):
            if "oauth" in url:
                return MockResponse({"jwe": "jwe_token_abc"})
            return MockResponse({}, 404)
        async def get(self, url, headers=None, **kwargs):
            if f"purchases/{purchase_id}" in url:
                return MockResponse({"paymentStatus": "CONFIRMED"})
            return MockResponse({}, 404)

    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)

    from core.security.auth import create_access_token
    token = create_access_token({"sub": user_id})
    headers = {"Authorization": f"Bearer {token}"}

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/mobile/billing/verify",
            json={
                "user_id": user_id,
                "purchase_id": purchase_id,
                "product_id": "pro_month",
                "purchase_token": "prod_token_123"
            },
            headers=headers
        )
        # Если в коде есть NameError, запрос упадет с 500 ошибкой.
        # Если NameError исправлен, вернется 200 OK (покупка успешна).
        assert resp.status_code == 200, "OAuth2 flow should succeed without NameError"
        assert resp.json()["is_pro"] is True
