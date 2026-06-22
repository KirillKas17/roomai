import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from core.database.models import Base, RuStorePurchaseDB
from sqlalchemy import select

async def main():
    db_url = "sqlite+aiosqlite:///./test_check.db"
    engine = create_async_engine(db_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    # Try inserting duplicate purchase_id in separate sessions
    async with Session() as s1:
        p1 = RuStorePurchaseDB(purchase_id="p1", user_id="u1", product_id="prod", purchase_token="t1")
        s1.add(p1)
        await s1.commit()
        print("Inserted p1 in s1")
        
    try:
        async with Session() as s2:
            p2 = RuStorePurchaseDB(purchase_id="p1", user_id="u2", product_id="prod", purchase_token="t2")
            s2.add(p2)
            await s2.commit()
            print("Inserted p2 in s2 (unexpected!)")
    except Exception as e:
        print(f"Failed to insert p2 in s2 as expected: {type(e).__name__}: {e}")

if __name__ == "__main__":
    asyncio.run(main())
