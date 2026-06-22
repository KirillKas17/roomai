import pytest
import uuid
from decimal import Decimal
from core.database.models import AffiliateContractDB, AffiliateProductDB, AnalyticsEventDB, ProductRevenueStatisticsDB
from core.config.manager import ConfigManager
from api.routes.affiliate import admitad_postback_receiver
from sqlalchemy import select


@pytest.mark.asyncio
async def test_postback_conversions_metric_flow(db_session):
    """
    SCENARIO 13: Проверка Admitad postback-приемника на корректность начисления total_conversions.
    - pending конверсия не должна увеличивать total_conversions.
    - переход pending -> approved должен увеличивать total_conversions на 1.
    - переход approved -> rejected должен уменьшать total_conversions на 1.
    """
    ConfigManager.get_instance().config.setdefault("affiliate", {})["postback_secret"] = "valid-secret"

    subid = f"trace_{uuid.uuid4().hex}"
    product_id = f"prod_{uuid.uuid4().hex[:8]}"
    contract_id = f"contract_{uuid.uuid4().hex[:8]}"
    order_id = f"order_{uuid.uuid4().hex[:8]}"

    # Создаем клик и продукт
    db_session.add(AffiliateContractDB(id=contract_id, source="admitad", marketplace="ADMITAD", commission_model={"type": "percentage", "value": 5}, status="active"))
    db_session.add(AffiliateProductDB(id=product_id, contract_id=contract_id, source="admitad", title="Sofa", price=20000, commission=1000.0, marketplace="ADMITAD", tracking_link="http://link", status="active"))
    db_session.add(AnalyticsEventDB(user_hash="user_test", event_type="affiliate_click", event_category="monetization", trace_id=subid, payload_json={"product_id": product_id}))
    await db_session.commit()

    # 1. Присылаем новую конверсию в статусе PENDING
    payload_pending = {"order_id": order_id, "subid": subid, "status": "pending", "commission": 1000.0, "payment_amount": 20000.0}
    res1 = await admitad_postback_receiver(payload=payload_pending, x_token="valid-secret", db=db_session)
    assert res1["status"] == "success"

    # Проверяем, что total_conversions в статистике равен 0, так как статус pending
    stats_pending = (await db_session.execute(
        select(ProductRevenueStatisticsDB).where(ProductRevenueStatisticsDB.product_id == product_id)
    )).scalar_one_or_none()
    
    assert stats_pending is not None
    assert stats_pending.total_conversions == 0, "Pending conversions should not increment total_conversions"

    # 2. Переводим конверсию PENDING -> APPROVED
    payload_approved = {"order_id": order_id, "subid": subid, "status": "approved", "commission": 1000.0, "payment_amount": 20000.0}
    res2 = await admitad_postback_receiver(payload=payload_approved, x_token="valid-secret", db=db_session)
    assert res2["status"] == "success"

    db_session.expire_all()
    stats_approved = (await db_session.execute(
        select(ProductRevenueStatisticsDB).where(ProductRevenueStatisticsDB.product_id == product_id)
    )).scalar_one()
    assert stats_approved.total_conversions == 1, "Approved conversion should increment total_conversions by 1"

    # 3. Переводим конверсию APPROVED -> REJECTED
    payload_rejected = {"order_id": order_id, "subid": subid, "status": "rejected", "commission": 0.0, "payment_amount": 0.0}
    res3 = await admitad_postback_receiver(payload=payload_rejected, x_token="valid-secret", db=db_session)
    assert res3["status"] == "success"

    db_session.expire_all()
    stats_rejected = (await db_session.execute(
        select(ProductRevenueStatisticsDB).where(ProductRevenueStatisticsDB.product_id == product_id)
    )).scalar_one()
    assert stats_rejected.total_conversions == 0, "Rejected conversion should decrement total_conversions back to 0"
