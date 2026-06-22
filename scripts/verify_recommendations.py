import asyncio
import uuid
from sqlalchemy import select
from core.database.session import AsyncSessionLocal
from core.database.models import CatalogItemDB, SponsorCampaignDB, SponsorProductDB, AnalyticsEventDB
from core.product_intelligence.manager import ProductIntelligenceService
from core.product_intelligence.composition import build_room_shopping_list
from core.logging.logger import get_logger

logger = get_logger()

async def verify():
    print("--- Verifying Recommendation & Partner System ---")
    service = ProductIntelligenceService.get_instance()

    # Use Mock CLIP for testing
    from core.product_intelligence.catalog import MockCLIPProvider, MockAttributeExtractor
    service.clip = MockCLIPProvider()
    service.extractor = MockAttributeExtractor()
    service.is_loaded = True

    async with AsyncSessionLocal() as session:
        # 1. Check if products exist, ingest if not
        stmt = select(CatalogItemDB).limit(1)
        res = await session.execute(stmt)
        if not res.scalars().first():
            print("Populating test products...")
            test_products = [
                {"product_id": "test_sofa_1", "title": "Premium Silk Sofa", "category": "sofa", "price": 50000, "source": "ozon", "attributes": {"color": "white", "style": "luxury"}},
                {"product_id": "test_sofa_2", "title": "Basic Cotton Sofa", "category": "sofa", "price": 15000, "source": "wb", "attributes": {"color": "grey", "style": "minimalist"}},
                {"product_id": "test_lamp_1", "title": "Designer Floor Lamp", "category": "lamp", "price": 8000, "source": "ym", "attributes": {"color": "black", "style": "modern"}},
            ]
            for p in test_products:
                await service.ingest_item(p, session)
            await session.commit()

        # 2. Create a Partner Campaign
        partner_name = "LuxuryFurnitureCo"
        campaign_id = f"camp_{partner_name}_{uuid.uuid4().hex[:4]}"

        # Check if campaign exists
        stmt = select(SponsorCampaignDB).where(SponsorCampaignDB.partner_name == partner_name)
        res = await session.execute(stmt)
        campaign = res.scalars().first()

        if not campaign:
            print(f"Creating partner campaign for {partner_name}...")
            campaign = SponsorCampaignDB(
                campaign_id=campaign_id,
                partner_name=partner_name,
                category_target="sofa",
                bid_per_click=50,
                status="active",
                priority_weight=2
            )
            session.add(campaign)
            await session.flush() # get id

            # Add a product to the campaign
            sponsor_prod = SponsorProductDB(
                campaign_id=campaign.campaign_id,
                product_id="test_sofa_1"
            )
            session.add(sponsor_prod)
            await session.commit()
            print(f"Campaign {campaign.campaign_id} created with product test_sofa_1")
        else:
            print(f"Partner campaign already exists: {campaign.campaign_id}")

        # 3. Test Room Composition
        print("\nTesting Room Composition (Recommendation System)...")
        scene_graph = {
            "objects": [
                {"object_id": "obj_1", "label": "sofa", "bbox": [100, 100, 400, 400], "confidence": 0.95},
                {"object_id": "obj_2", "label": "lamp", "bbox": [500, 100, 600, 500], "confidence": 0.90}
            ]
        }

        result = await build_room_shopping_list(
            scene_graph=scene_graph,
            session=session,
            clip_provider=service.clip,
            budget_preset="balanced",
            session_id="test_session_123"
        )

        print(f"Room Total Price: {result['room_total_price']}")
        print(f"Items found: {len(result['items'])}")

        sponsored_found = False
        for item in result['items']:
            print(f" - {item['object']}: {item['title']} ({item['source']}) | Match Score: {item['match_score']}")
            if item.get("is_sponsored"):
                print(f"   [!] SPONSORED: Partner {item['partner_name']}, Score: {item.get('sponsored_score')}")
                sponsored_found = True

        if sponsored_found:
            print("\nSUCCESS: Sponsored item injection is working!")
        else:
            print("\nWARNING: No sponsored item injected. Check thresholds in sponsored.py (visual_score >= 0.55, style_match >= 0.60)")
            print("Note: In Mock mode, match scores are usually high enough.")

        # 4. Verify Admin Metrics
        print("\nVerifying Admin Metrics collection...")
        # Simulate a click
        from api.analytics.tracker import track
        await track("product_clicked", "products", session_id="test_session_123", db=session, payload={"product_id": "test_sofa_1"})
        await session.commit()

        from api.routes.admin import admin_metrics
        metrics = await admin_metrics(session)
        print(f"Admin Metrics - Estimated Clicks: {metrics['revenue']['estimated_clicks']}")

        if metrics['revenue']['estimated_clicks'] > 0:
            print("SUCCESS: Analytics tracking is working!")
        else:
            print("FAILED: Analytics tracking not showing results.")

if __name__ == "__main__":
    asyncio.run(verify())
