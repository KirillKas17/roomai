import asyncio
import sys
from sqlalchemy import text
from core.database.session import engine
from core.database.models import Base
from core.logging.logger import get_logger

logger = get_logger()

class MigrationManager:
    @staticmethod
    async def initialize_database():
        logger.info("Initializing database schema...")
        try:
            async with engine.begin() as conn:
                # В PostgreSQL/SQLite создаем таблицы, если они еще не существуют
                await conn.run_sync(Base.metadata.create_all)
                # Добавляем колонку next_retry_at в outbox_events, если её ещё нет
                try:
                    await conn.execute(text("ALTER TABLE outbox_events ADD COLUMN next_retry_at TIMESTAMP"))
                    logger.info("Database: Added next_retry_at column to outbox_events.")
                except Exception:
                    pass
            logger.info("Database schema initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize database schema: {e}")
            raise

if __name__ == "__main__":
    # Позволяет запускать менеджер напрямую
    asyncio.run(MigrationManager.initialize_database())
