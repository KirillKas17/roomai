# Test Product Discovery Layer
import asyncio
from core.product_discovery.service import ProductDiscoveryService
from core.product_discovery.connectors import OzonConnector, WildberriesConnector, YandexMarketConnector

async def test_product_discovery():
    connectors = [
        OzonConnector(),
        WildberriesConnector(),
        YandexMarketConnector()
    ]
    
    service = ProductDiscoveryService(connectors)
    
    # Test with mock data
    recommendation = await service.discover_products(
        object_id="test_obj_001",
        category="sofa",
        source_image="test_image.jpg",
        bbox=[100, 100, 500, 500],
        mode="single_object"
    )
    
    print(f"Object ID: {recommendation.object_id}")
    print(f"Category: {recommendation.category}")
    print(f"Actions: {recommendation.actions}")
    print(f"Products found: {len(recommendation.products)}")

if __name__ == "__main__":
    asyncio.run(test_product_discovery())