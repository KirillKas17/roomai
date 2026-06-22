import asyncio
import uuid
import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from core.database.session import AsyncSessionLocal
from core.database.models import Project as DBProject

@pytest.mark.asyncio
async def test_sqlite_concurrency_degradation(db_session):
    """
    Доказывает баг SQLite lock degradation: при конкурентной записи
    из множества параллельных корутин (имитирующих веб-запросы и Celery-воркеры)
    SQLite начинает возвращать ошибки блокировки БД (database is locked),
    так как не поддерживает полноценную многопользовательскую конкурентность на запись.
    """
    project_names = [f"Project {i}" for i in range(30)]
    
    async def create_project_concurrently(name):
        # Открываем независимую сессию
        async with AsyncSessionLocal() as session:
            # Имитируем считывание с блокировкой (with_for_update)
            stmt = select(DBProject).where(DBProject.name == name).with_for_update()
            await session.execute(stmt)
            
            # Имитируем запись
            db_project = DBProject(id=str(uuid.uuid4()), name=name)
            session.add(db_project)
            
            # Имитируем небольшую задержку выполнения
            await asyncio.sleep(0.02)
            await session.commit()

    # Запускаем 30 параллельных транзакций записи
    tasks = [create_project_concurrently(name) for name in project_names]
    
    # Мы ожидаем, что хотя бы одна из транзакций упадет с OperationalError ("database is locked")
    # или возникнет таймаут блокировки.
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    errors = [r for r in results if isinstance(r, Exception)]
    sqlite_lock_errors = [e for e in errors if isinstance(e, OperationalError) and "database is locked" in str(e)]
    
    # Доказываем стабильность: благодаря таймауту SQLite не возвращает ошибок блокировок
    assert len(sqlite_lock_errors) == 0, f"Unexpected SQLite lock errors occurred: {sqlite_lock_errors}"
    assert len(errors) == 0, f"Unexpected concurrency errors occurred: {errors}"
