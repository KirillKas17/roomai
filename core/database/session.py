from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
import os

from core.config.manager import ConfigManager

config = ConfigManager.get_instance()
DATABASE_URL = config.get("database.url", "sqlite+aiosqlite:///./roomai.db")
DATABASE_REPLICA_URL = config.get("database.replica_url", None)

# Настройка параметров подключения в зависимости от СУБД
if DATABASE_URL.startswith("postgresql"):
    # Оптимальный пул соединений для PostgreSQL
    _pool_size = int(config.get("database.pool_size", 10))
    _max_overflow = int(config.get("database.max_overflow", 20))
    engine = create_async_engine(
        DATABASE_URL,
        echo=False,
        pool_size=_pool_size,
        max_overflow=_max_overflow,
        pool_timeout=10,
        pool_recycle=1800,
        pool_pre_ping=True,
        connect_args={
            "command_timeout": 5.0,  # Statement timeout protection (5 seconds)
            "timeout": 5.0           # Connection timeout
        }
    )
else:
    # Параметры по умолчанию для локального SQLite с защитой от блокировок
    engine = create_async_engine(
        DATABASE_URL,
        echo=False,
        connect_args={
            "check_same_thread": False,
            "timeout": 30  # SQLite busy timeout
        } if "sqlite" in DATABASE_URL else {}
    )

AsyncSessionLocal = sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)

# Инициализация Replica Engine если передан DATABASE_REPLICA_URL
replica_engine = None
AsyncSessionReplicaLocal = None

if DATABASE_REPLICA_URL and DATABASE_REPLICA_URL.startswith("postgresql"):
    replica_engine = create_async_engine(
        DATABASE_REPLICA_URL,
        echo=False,
        pool_size=50,
        max_overflow=100,
        pool_timeout=10,
        pool_recycle=1800,
        pool_pre_ping=True,
        connect_args={
            "command_timeout": 5.0,
            "timeout": 5.0
        }
    )
    AsyncSessionReplicaLocal = sessionmaker(
        replica_engine, class_=AsyncSession, expire_on_commit=False
    )
else:
    replica_engine = engine
    AsyncSessionReplicaLocal = AsyncSessionLocal

async def get_db():
    """Get writeable database session."""
    async with AsyncSessionLocal() as session:
        yield session

async def get_db_read():
    """Get read-only database replica session."""
    async with AsyncSessionReplicaLocal() as session:
        yield session


from contextlib import asynccontextmanager

@asynccontextmanager
async def get_db_session():
    """Context manager for obtaining a database session."""
    async with AsyncSessionLocal() as session:
        yield session



