import asyncio
import uuid
import os
from httpx import AsyncClient, ASGITransport
from main import app
from core.database.models import RuStorePurchaseDB
from sqlalchemy import select
from core.database.session import AsyncSessionLocal

async def main():
    transport = ASGITransport(app=app)
    user_id = f"user_diag_{uuid.uuid4()}"
    purchase_id = f"p_diag_{uuid.uuid4()}"
    verify_payload = {
        "user_id": user_id,
        "purchase_id": purchase_id,
        "product_id": "roomai_pro_monthly",
        "purchase_token": "token_123"
    }

    # Run verify once
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        r1 = await ac.post("/api/v1/mobile/billing/verify", json=verify_payload)
        print("First call response:", r1.status_code, r1.json())

        # Run concurrent calls
        tasks = [
            ac.post("/api/v1/mobile/billing/verify", json=verify_payload)
            for _ in range(3)
        ]
        responses = await asyncio.gather(*tasks)
        for i, r in enumerate(responses):
            print(f"Concurrent call {i} response:", r.status_code, r.json())

    # Check database rows
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(RuStorePurchaseDB).where(RuStorePurchaseDB.purchase_id == purchase_id))
        rows = res.scalars().all()
        print(f"Total purchases in DB: {len(rows)}")

if __name__ == "__main__":
    asyncio.run(main())
