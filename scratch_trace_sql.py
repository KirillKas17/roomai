import asyncio
import uuid
import logging
from httpx import AsyncClient, ASGITransport
from main import app
from core.database.models import UserSubscriptionDB
from core.database.session import AsyncSessionLocal

# Enable SQL logging to stdout
logging.basicConfig()
logging.getLogger('sqlalchemy.engine').setLevel(logging.INFO)

async def main():
    transport = ASGITransport(app=app)
    user_id = f"user_sql_{uuid.uuid4()}"
    purchase_id = f"p_sql_{uuid.uuid4()}"
    verify_payload = {
        "user_id": user_id,
        "purchase_id": purchase_id,
        "product_id": "roomai_pro_monthly",
        "purchase_token": "token_123"
    }

    # Initialize user subscription
    async with AsyncSessionLocal() as session:
        sub = UserSubscriptionDB(user_id=user_id, is_pro=0, free_generations_left=3)
        session.add(sub)
        await session.commit()

    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        tasks = [
            ac.post("/api/v1/mobile/billing/verify", json=verify_payload)
            for _ in range(3)
        ]
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        for i, r in enumerate(responses):
            if isinstance(r, Exception):
                print(f"Call {i} failed with exception: {r}")
            else:
                print(f"Call {i} response: {r.status_code} - {r.text}")

if __name__ == "__main__":
    asyncio.run(main())
