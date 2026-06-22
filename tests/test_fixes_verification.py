import uuid
import pytest
import secrets
from httpx import AsyncClient, ASGITransport
from main import app
from core.database.models import Project, UserSubscriptionDB, PricingPlanDB, RuStorePurchaseDB
from core.config.manager import ConfigManager

@pytest.mark.asyncio
async def test_export_idor_fix(db_session):
    """ПРОВЕРКА ИСПРАВЛЕНИЯ IDOR: Попытка скачать чужой проект."""
    transport = ASGITransport(app=app)
    victim_id = "victim_user"
    hacker_id = "hacker_user"
    project_id = str(uuid.uuid4())

    # Создаем проект жертвы
    db_session.add(Project(id=project_id, user_id=victim_id, name="Victim Project"))
    await db_session.commit()

    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # Хакер пытается экспортировать проект жертвы
        res = await ac.post(
            f"/api/v1/tasks/export/{project_id}",
            headers={"Authorization": f"Bearer {hacker_id}"}
        )
        # Ожидаем 403 Forbidden
        assert res.status_code == 403
        assert "do not own this project" in res.json()["detail"]

@pytest.mark.asyncio
async def test_admin_timing_attack_fix():
    """ПРОВЕРКА ИСПРАВЛЕНИЯ ADMIN AUTH: Использование правильного и неверного токена."""
    transport = ASGITransport(app=app)
    config = ConfigManager.get_instance()
    admin_token = config.get("security.admin_token", "ROOMAI_PROD_ADMIN_2026")

    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # 1. Неверный токен
        res_fail = await ac.get(
            "/api/v1/admin/pricing/",
            headers={"X-Admin-Token": "wrong_token"}
        )
        assert res_fail.status_code == 403

        # 2. Верный токен
        res_ok = await ac.get(
            "/api/v1/admin/pricing/",
            headers={"X-Admin-Token": admin_token}
        )
        assert res_ok.status_code == 200

@pytest.mark.asyncio
async def test_analytics_fix(db_session):
    """ПРОВЕРКА АНАЛИТИКИ: Учет прямых покупок и подписок."""
    transport = ASGITransport(app=app)
    config = ConfigManager.get_instance()
    admin_token = config.get("security.admin_token", "ROOMAI_PROD_ADMIN_2026")

    # Добавляем план и покупку
    plan_id = "test_pro_plan"
    db_session.add(PricingPlanDB(id=plan_id, name="Test Plan", price_rub=1000, credits_amount=100))
    db_session.add(RuStorePurchaseDB(purchase_id="pur_123", user_id="user_1", product_id=plan_id, purchase_token="tok", status="active"))
    await db_session.commit()

    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get(
            "/api/v1/admin/pricing/analytics",
            headers={"X-Admin-Token": admin_token}
        )
        data = res.json()
        # Проверяем, что direct_revenue_rub >= 1000
        assert data["direct_revenue_rub"] >= 1000
        assert data["total_revenue_rub"] >= 1000
