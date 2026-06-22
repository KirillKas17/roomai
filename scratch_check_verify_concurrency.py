import asyncio
import uuid
from httpx import AsyncClient, ASGITransport
from main import app
from core.database.models import RuStorePurchaseDB, UserSubscriptionDB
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

    # Initialize user subscription
    async with AsyncSessionLocal() as session:
        sub = UserSubscriptionDB(user_id=user_id, is_pro=0, free_generations_left=3)
        session.add(sub)
        await session.commit()

    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        tasks = [
            ac.post("/api/v1/mobile/billing/verify", json=verify_payload)
            for _ in range(5)
        ]
        responses = await asyncio.gather(*tasks)
        for i, r in enumerate(responses):
            print(f"Concurrent call {i} response: {r.status_code} - {r.json()}")

    # Check database rows
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(RuStorePurchaseDB).where(RuStorePurchaseDB.purchase_id == purchase_id))
        rows = res.scalars().all()
        print(f"Total purchases in DB: {len(rows)}")
        for r in rows:
            print(f"Row: purchase_id={r.purchase_id}, user_id={r.user_id}")

        res_sub = await session.execute(select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == user_id))
        sub = res_sub.scalars().first()
        print(f"User balance: {sub.free_generations_left}, is_pro: {sub.is_pro}")

if __name__ == "__main__":
    asyncio.run(main())
