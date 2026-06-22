import pytest
import urllib.parse
from fastapi.testclient import TestClient
from main import app
from core.product_intelligence.manager import ProductIntelligenceService
from core.product_intelligence.catalog import MockCLIPProvider, MockAttributeExtractor
from core.database.repositories.product_repository import ProductRepository
from core.database.models import ProductRevenueStatisticsDB, EventTraceDB, AffiliateContractDB, AffiliateProductDB
from core.config.manager import ConfigManager
from sqlalchemy import select

@pytest.mark.asyncio
async def test_closed_loop_monetization_graph(db_session):
    service = ProductIntelligenceService.get_instance()
    service.clip = MockCLIPProvider()
    service.extractor = MockAttributeExtractor()
    service.is_loaded = True

    import uuid
    repo = ProductRepository(db_session)
    product_id = f"product_{uuid.uuid4().hex[:8]}"
    contract_id = f"contract_{uuid.uuid4().hex[:8]}"
    await repo.upsert_catalog_item({
        "product_id": product_id,
        "title": "Trace Test Sofa",
        "category": "sofa",
        "image": "images/sofa.png",
        "price": 20000,
        "attributes": {"color": "grey", "material": "fabric", "style": "minimalist"},
        "source": "ozon",
        "embedding": [0.1, 0.2, 0.3],
    })
    db_session.add(AffiliateContractDB(
        id=contract_id,
        source="ozon",
        marketplace="OZON",
        commission_model={"type": "percentage", "value": 5},
        status="active",
    ))
    db_session.add(AffiliateProductDB(
        id=product_id,
        contract_id=contract_id,
        source="ozon",
        title="Trace Test Sofa",
        price=20000,
        marketplace="OZON",
        tracking_link=f"https://ozon.ru/product/{product_id}",
        status="active",
    ))
    await db_session.commit()

    with TestClient(app) as client:
        trace_id = f"trace_{uuid.uuid4().hex}"
        user_id = f"user_{uuid.uuid4().hex[:8]}"
        session_id = f"session_{uuid.uuid4().hex[:8]}"
        task_id = f"task_{uuid.uuid4().hex[:8]}"

        impression_resp = client.post(
            "/api/v1/products/feedback",
            json={
                "product_id": product_id,
                "event_type": "impression",
                "task_id": task_id,
                "session_id": session_id,
                "trace_id": trace_id,
            },
        )
        if impression_resp.status_code != 200:
            raise AssertionError(f"impression failed: {impression_resp.status_code} {impression_resp.text}")

        click_resp = client.post(
            "/api/v1/products/feedback",
            json={
                "product_id": product_id,
                "event_type": "click",
                "task_id": task_id,
                "position": 1,
                "session_id": session_id,
                "trace_id": trace_id,
            },
        )
        if click_resp.status_code != 200:
            raise AssertionError(f"click failed: {click_resp.status_code} {click_resp.text}")

        affiliate_resp = client.get(
            f"/api/v1/affiliate/click/{product_id}",
            params={"user_id": user_id, "session_id": session_id},
            follow_redirects=False,
        )
        assert affiliate_resp.status_code == 302
        assert affiliate_resp.headers.get("location")
        redirected_url = affiliate_resp.headers["location"]
        parsed = urllib.parse.urlparse(redirected_url)
        qs = urllib.parse.parse_qs(parsed.query)
        subid_values = qs.get("subid", [])
        assert subid_values, f"No subid in redirect URL: {redirected_url}"
        subid = subid_values[0]

        subid = subid_values[0]
        print(f"DEBUG REDIRECT URL: {redirected_url}")
        print(f"DEBUG SUBID: {subid}")
        ConfigManager.get_instance().config.setdefault("affiliate", {})["postback_secret"] = "unit-test-secret"
        postback_payload = {
            "order_id": "order_closed_loop_1",
            "subid": subid,
            "status": "approved",
            "commission": 1200.0,
            "payment_amount": 15000.0,
        }
        print("APP ROUTES:")
        for r in app.routes:
            if hasattr(r, "path") and hasattr(r, "methods"):
                print(r.path, r.methods, getattr(r, "endpoint", None).__name__ if hasattr(r, "endpoint") else "")
            elif hasattr(r, "path"):
                print(r.path, "MOUNT", getattr(r, "name", None))
        
        postback_resp = client.post(
            "/api/v1/affiliate/postback",
            json=postback_payload,
            headers={"X-Postback-Token": "unit-test-secret"},
        )
        assert postback_resp.status_code == 200

    trace = (await db_session.execute(select(EventTraceDB).where(EventTraceDB.trace_id == trace_id))).scalar_one()
    assert trace.product_id == product_id
    assert trace.task_id == task_id

    stats = (await db_session.execute(select(ProductRevenueStatisticsDB).where(ProductRevenueStatisticsDB.product_id == product_id))).scalar_one()
    assert stats.total_impressions >= 1
    assert stats.total_clicks >= 1
    assert stats.total_conversions >= 1
    assert stats.total_commission >= 1200.0
    assert stats.ctr > 0
    assert stats.cvr > 0
    assert stats.epc > 0
