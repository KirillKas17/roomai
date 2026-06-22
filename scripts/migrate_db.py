"""Создаёт недостающие таблицы (в т.ч. versions) без удаления данных."""

import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.database.models import Base
from core.database.session import engine


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Migration complete: all tables ensured.")


if __name__ == "__main__":
    asyncio.run(main())
