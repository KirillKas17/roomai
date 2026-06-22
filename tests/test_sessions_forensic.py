import os
import asyncio
import pytest
import uuid
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch
from sqlalchemy import select

from main import app
from core.database.models import EditingSessionDB, Project as DBProject, Task as DBTask, OutboxEventDB
from core.generation.session_manager import EditingSession, EditingSessionManager
from core.database.repositories.session_repository import SessionRepository
from api.routes.sessions import get_session_helper
from core.scene_analysis.scene_graph import SceneRuntimeGraph

@pytest.mark.asyncio
async def test_session_concurrency_optimistic_locking(db_session):
    """
    Проверяет, что при конкурентном обновлении одной сессии из разных потоков
    благодаря Optimistic Locking (session_version) одно из обновлений упадет с ValueError,
    что предотвратит перезапись чужих изменений.
    """
    project_id = str(uuid.uuid4())
    db_session.add(DBProject(id=project_id, name="Concurrency Session Project"))
    await db_session.commit()

    manager = EditingSessionManager.get_instance()
    session = await manager.create_session(project_id)
    session_id = session.session_id

    # Получаем сессию в первом "потоке"
    repo1 = SessionRepository(db_session)
    s1 = await repo1.get(session_id)
    
    # Получаем сессию во втором "потоке"
    repo2 = SessionRepository(db_session)
    s2 = await repo2.get(session_id)

    assert s1.session_version == 1
    assert s2.session_version == 1

    # Первый поток делает изменение
    s1.selected_object_id = "object_abc"
    await repo1.update(s1)
    
    # Проверяем, что в БД версия инкрементировалась до 2
    s_check = await repo1.get(session_id)
    assert s_check.session_version == 2
    assert s_check.selected_object_id == "object_abc"

    # Второй поток пытается применить свои изменения на базе устаревшей версии 1
    s2.selected_object_id = "object_xyz"
    with pytest.raises(ValueError, match="Session update conflict"):
        await repo2.update(s2)
        
    # Проверяем, что в БД осталось изменение первого потока
    s_final = await repo1.get(session_id)
    assert s_final.selected_object_id == "object_abc"
    assert s_final.session_version == 2

@pytest.mark.asyncio
async def test_session_command_idempotency(db_session):
    """
    Проверяет идемпотентность выполнения команд: отправка команды с тем же
    command_id не должна плодить дубликаты в pending_operations.
    """
    from httpx import AsyncClient, ASGITransport
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        project_id = str(uuid.uuid4())
        
        # Создаем проект, чтобы прошел ForeignKey constraint
        db_session.add(DBProject(id=project_id, name="Idempotency command project"))
        await db_session.commit()

        # 1. Создаем сессию
        res = await ac.post("/api/v1/sessions/", json={"project_id": project_id})
        assert res.status_code == 200
        session_id = res.json()["session_id"]

        command_id = str(uuid.uuid4())
        command_payload = {
            "command_id": command_id,
            "command_type": "recolor_object",
            "payload": {
                "object_id": "item_1",
                "new_color": "crimson"
            }
        }

        # 2. Отправляем команду в первый раз
        res1 = await ac.post(f"/api/v1/sessions/{session_id}/command", json=command_payload)
        assert res1.status_code == 200
        assert len(res1.json()["pending_operations"]) == 1

        # 3. Отправляем ту же самую команду во второй раз
        res2 = await ac.post(f"/api/v1/sessions/{session_id}/command", json=command_payload)
        assert res2.status_code == 200
        # Количество операций должно остаться 1, дублирования быть не должно
        assert len(res2.json()["pending_operations"]) == 1

@pytest.mark.asyncio
async def test_stale_session_cleanup_worker(db_session, tmp_path):
    """
    Проверяет, что фоновый воркер очистки сессий правильно удаляет просроченные
    сессии и физически зачищает связанные с ними файлы на диске.
    """
    # Создаем тестовые файлы масок и превью
    mask_file = tmp_path / "temp_mask.png"
    preview_file = tmp_path / "temp_preview.jpg"
    mask_file.write_bytes(b"mask")
    preview_file.write_bytes(b"preview")

    project_id = str(uuid.uuid4())
    db_session.add(DBProject(id=project_id, name="Cleanup Project"))
    await db_session.commit()

    manager = EditingSessionManager.get_instance()
    session = await manager.create_session(project_id)
    session_id = session.session_id

    # Принудительно устанавливаем старый updated_at и прописываем пути к файлам
    repo = SessionRepository(db_session)
    s = await repo.get(session_id)
    s.temporary_masks = [str(mask_file)]
    s.preview_assets = [str(preview_file)]
    await repo.update(s)

    # Принудительно "старим" сессию в обход репозитория, который принудительно ставит utcnow()
    from sqlalchemy import update as sqla_update
    await db_session.execute(
        sqla_update(EditingSessionDB)
        .where(EditingSessionDB.id == str(session_id))
        .values(updated_at=datetime.utcnow() - timedelta(seconds=2000))
    )
    await db_session.commit()

    # Запускаем очистку (интервал 0.05 сек, TTL 10 секунд для быстрого теста)
    manager.stop_cleanup_worker()
    
    # Запускаем фоновый цикл как задачу напрямую (поскольку AsyncSessionLocal смотрит на тестовую БД)
    cleanup_task = asyncio.create_task(
        manager._cleanup_stale_sessions_loop(interval=0.05, ttl_seconds=10.0)
    )
    # Даем отработать одной-двум итерациям
    await asyncio.sleep(0.15)
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass

    # Сбрасываем кэш SQLAlchemy, чтобы избежать чтения из identity map
    db_session.expire_all()

    # Проверяем, что сессия удалена из БД
    s_deleted = await repo.get(session_id)
    assert s_deleted is None

    # Проверяем, что файлы физически удалены с диска
    assert not mask_file.exists()
    assert not preview_file.exists()

@pytest.mark.asyncio
async def test_session_commit_db_disconnect_rollback(db_session, tmp_path):
    """
    Проверяет, что при сбое БД (например, дисконнект во время фиксации)
    метод commit_session полностью откатывает транзакцию и не оставляет
    частичных записей в таблицах Task или OutboxEvent.
    """
    # Инициализируем task_queue в состоянии приложения для теста
    app.state.task_queue = MagicMock()

    from httpx import AsyncClient, ASGITransport
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        project_id = str(uuid.uuid4())
        db_session.add(DBProject(id=project_id, name="Disconnect rollback project"))
        await db_session.commit()

        # Создаем сессию с операцией
        res = await ac.post("/api/v1/sessions/", json={"project_id": project_id})
        session_id = res.json()["session_id"]

        # Добавляем команду
        await ac.post(
            f"/api/v1/sessions/{session_id}/command",
            json={
                "command_type": "remove_object",
                "payload": {"object_id": "obj_to_remove"}
            }
        )

        # Мокаем класс AsyncSession.commit, чтобы вызовы коммита в эндпоинтах тоже выбрасывали исключение
        with patch("sqlalchemy.ext.asyncio.AsyncSession.commit", side_effect=Exception("Database connection lost")):
            res_commit = await ac.post(
                f"/api/v1/sessions/{session_id}/commit",
                json={
                    "image_path": "uploads/img.png",
                    "user_id": "test_user_id"
                }
            )
            # Должно вернуть 500 ошибку
            assert res_commit.status_code == 500
            assert "Failed to commit session" in res_commit.json()["detail"]

        # Убедимся, что транзакция была откачена:
        # 1. Задача не создана в БД
        res_tasks = await db_session.execute(
            select(DBTask).where(DBTask.project_id == project_id)
        )
        assert len(res_tasks.scalars().all()) == 0

        # 2. Outbox событие не записано в БД
        res_events = await db_session.execute(
            select(OutboxEventDB).where(OutboxEventDB.event_type == "TASK_ENQUEUE")
        )
        assert len(res_events.scalars().all()) == 0
