import pytest
from fastapi.testclient import TestClient
from main import app
from core.product_intelligence.manager import ProductIntelligenceService
from core.product_intelligence.catalog import MockCLIPProvider, MockAttributeExtractor
from core.database.repositories.product_repository import ProductRepository
from PIL import Image
import io

@pytest.mark.asyncio
async def test_commercial_end_to_end_loop(db_session):
    # Setup Mock CLIP for deterministic matching inside the test
    service = ProductIntelligenceService.get_instance()
    original_clip = service.clip
    original_extractor = service.extractor
    
    service.clip = MockCLIPProvider()
    service.extractor = MockAttributeExtractor()
    service.is_loaded = True

    try:
        # Step 1: Ingest test items into the catalog database
        repo = ProductRepository(db_session)
        
        sofa_item = {
            "product_id": "test_sofa_alpha",
            "title": "Удобный тканевый диван Альфа",
            "category": "sofa",
            "image": "images/sofa.png",
            "price": 25000,
            "attributes": {"color": "grey", "material": "fabric", "style": "minimalist"},
            "source": "ozon"
        }
        
        chair_item = {
            "product_id": "test_chair_nordic",
            "title": "Деревянный стул Нордик",
            "category": "chair",
            "image": "images/chair.png",
            "price": 5000,
            "attributes": {"color": "white", "material": "wood", "style": "scandinavian"},
            "source": "wildberries"
        }
        
        # Ingest using the intelligence service
        await service.ingest_item(sofa_item, db_session)
        await service.ingest_item(chair_item, db_session)
        await db_session.commit()

        # Step 2: Simulate client making requests through API
        # Using TestClient with Lifespan
        with TestClient(app) as client:
            # 2.1. Upload Room Mock (stateless file upload simulation)
            img = Image.new("RGB", (32, 32), color="red")
            img_byte_arr = io.BytesIO()
            img.save(img_byte_arr, format="PNG")
            img_bytes = img_byte_arr.getvalue()
            
            file_data = {"file": ("test_room.png", img_bytes, "image/png")}
            upload_resp = client.post("/api/v1/upload/", files=file_data)
            assert upload_resp.status_code == 200
            uploaded_path = upload_resp.json()["path"]
            assert uploaded_path is not None

            # 2.2. Scene Analysis Mock
            # We mock the semantic map return values to simulate detecting a sofa and a chair
            # In the real loop, YOLO detects this, but here we invoke it directly via payload simulation.
            scene_graph_payload = {
                "scene_graph": {
                    "objects": [
                        {
                            "object_id": "obj_1",
                            "type": "sofa",
                            "bbox": [10.0, 20.0, 100.0, 200.0],
                            "color": "grey",
                            "material": "fabric",
                            "style_hint": "minimalist"
                        },
                        {
                            "object_id": "obj_2",
                            "type": "chair",
                            "bbox": [110.0, 20.0, 150.0, 200.0],
                            "color": "white",
                            "material": "wood",
                            "style_hint": "scandinavian"
                        }
                    ]
                },
                "budget_preset": "balanced",
                "ranking_mode": "ux",
                "session_id": "test_session_id_123",
                "lambda_diversity: ": 0.0
            }

            # 2.3. Compose shopping list (Product Mapping & Discovery)
            compose_resp = client.post("/api/v1/products/compose", json=scene_graph_payload)
            assert compose_resp.status_code == 200
            compose_data = compose_resp.json()
            
            assert "items" in compose_data
            assert len(compose_data["items"]) == 2
            
            # Verify details of matched products
            sofa_match = next(item for item in compose_data["items"] if item["object"] == "sofa")
            assert sofa_match["product_id"] == "test_sofa_alpha"
            assert "affiliate_url" in sofa_match
            assert "ozon.ru" in sofa_match["affiliate_url"]  # Affiliate link verification
            
            chair_match = next(item for item in compose_data["items"] if item["object"] == "chair")
            assert chair_match["product_id"] == "test_chair_nordic"
            assert "wildberries.ru" in chair_match["affiliate_url"] # Affiliate link verification
            
            # Verify total price
            assert compose_data["room_total_price"] == 30000 # 25000 + 5000

            # 2.4. Record User Feedback (CTR boost tracking)
            feedback_payload = {
                "product_id": "test_sofa_alpha",
                "event_type": "click",
                "task_id": "test_task_id",
                "object_id": "obj_1",
                "position": 1,
                "session_id": "test_session_id_123"
            }
            feedback_resp = client.post("/api/v1/products/feedback", json=feedback_payload)
            assert feedback_resp.status_code == 200
            assert feedback_resp.json()["status"] == "success"
            
            # Verify that feedback was saved
            feedback_db = await repo.get_product_feedback_counts("test_sofa_alpha")
            assert feedback_db["click"] == 1
            assert feedback_db["purchase"] == 0

    finally:
        # Restore original providers
        service.clip = original_clip
        service.extractor = original_extractor
