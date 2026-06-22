import asyncio
from core.database.session import AsyncSessionLocal
from sqlalchemy import text

async def main():
    async with AsyncSessionLocal() as session:
        # Query constraints for table rustore_purchases
        q = """
        SELECT conname, contype, pg_get_constraintdef(c.oid)
        FROM pg_constraint c
        JOIN pg_namespace n ON n.oid = c.connamespace
        WHERE conrelid = 'rustore_purchases'::regclass;
        """
        res = await session.execute(text(q))
        print("Constraints on rustore_purchases:")
        for row in res.all():
            print(row)
            
        # Check total rows and duplicates in rustore_purchases
        res_rows = await session.execute(text("SELECT purchase_id, COUNT(*) FROM rustore_purchases GROUP BY purchase_id HAVING COUNT(*) > 1;"))
        dups = res_rows.all()
        print("\nDuplicates in rustore_purchases:")
        print(dups)

        # Count total rows
        res_count = await session.execute(text("SELECT COUNT(*) FROM rustore_purchases;"))
        print("\nTotal rows in rustore_purchases:", res_count.scalar())

if __name__ == "__main__":
    asyncio.run(main())
