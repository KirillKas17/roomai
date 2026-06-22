import io
import pytest
from PIL import Image
from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest
from core.exceptions.base import ValidationException
from core.security.validator import SecurityValidator
from api.routes.vision import get_image_path
from core.queue.manager import TaskQueue
from core.database.repository import TaskRepository
from core.database.models import Task as DBTask
from sqlalchemy import select


def test_decompression_bomb_detection():
    # 1. Создаем огромное изображение в памяти
    img = Image.new("RGB", (5000, 5000), color=(255, 0, 0))
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    content = buffer.getvalue()
    file_size = len(content)

    # 2. Вызываем валидатор и ожидаем ошибку Decompression Bomb
    validator = SecurityValidator()
    with pytest.raises(ValidationException) as exc_info:
        validator.validate_upload(
            file_size=file_size,
            content_type="image/png",
            filename="bomb.png",
            content=content
        )
    assert exc_info.value.details.get("field") == "content"


def test_path_traversal_blocking():
    # Проверка get_image_path на различные попытки Path Traversal
    traversal_paths = [
        "../../etc/passwd",
        "..\\..\\windows\\win.ini",
        "/etc/passwd",
        "C:\\windows\\win.ini",
        "uploads/../../../etc/passwd"
    ]
    for path in traversal_paths:
        result = get_image_path(path)
        assert result is None, f"Path traversal should be blocked: {path}"


@pytest.mark.asyncio
async def test_queue_crash_recovery(db_session, event_loop):
    from core.events.dispatcher import EventDispatcher
    dispatcher = EventDispatcher()
    queue = TaskQueue(dispatcher)

    # 1. Создаем и сохраняем задачу в статусе PROCESSING в БД
    task_dto = TaskDTO(
        project_id="c5668b6a-a2c6-439e-a4cf-dbc2e99db645",
        type=TaskType.GENERATE,
        status=TaskStatus.PROCESSING,
        trace_id="test_trace",
        payload=GenerationRequest(
            project_id="c5668b6a-a2c6-439e-a4cf-dbc2e99db645",
            prompt="modern room",
            style="japandi",
            image_id="asset://test/room.png"
        )
    )
    
    # Записываем в базу
    repo = TaskRepository(db_session)
    await repo.create(task_dto)
    
    # Проверяем, что она в БД со статусом processing
    db_task = await repo.get(task_dto.id)
    assert db_task.status == TaskStatus.PROCESSING

    # Устанавливаем просроченный lease_expires_at, чтобы воркер считал её упавшей
    from datetime import datetime, timedelta
    from core.database.models import Task as DBTask
    from sqlalchemy import update
    await db_session.execute(
        update(DBTask)
        .where(DBTask.id == str(task_dto.id))
        .values(lease_expires_at=datetime.utcnow() - timedelta(seconds=10))
    )
    await db_session.commit()

    # 2. Запускаем восстановление
    # В conftest.py используется Memory SQLite, но TaskQueue использует AsyncSessionLocal.
    # Так как в тестах AsyncSessionLocal может указывать на реальную БД, а не in-memory, 
    # мы замокаем AsyncSessionLocal в модуле queue.manager для использования db_session.
    from unittest.mock import patch
    
    # Создаем мок-контекстный менеджер для сессии
    class MockSessionContext:
        def __init__(self, session):
            self.session = session
        async def __aenter__(self):
            return self.session
        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass

    with patch("core.database.session.AsyncSessionLocal", return_value=MockSessionContext(db_session)):
        await queue._recover_orphaned_tasks()

    # 3. Проверяем, что статус изменился на failed
    result = await db_session.execute(select(DBTask).where(DBTask.id == str(task_dto.id)))
    recovered_task = result.scalars().first()
    assert recovered_task.status == "failed"
    assert "engine crash/restart" in recovered_task.error


@pytest.mark.asyncio
async def test_queue_graceful_shutdown_cancellation(db_session, event_loop):
    import asyncio
    from unittest.mock import patch
    from core.events.dispatcher import EventDispatcher
    
    dispatcher = EventDispatcher()
    queue = TaskQueue(dispatcher)

    # 1. Создаем задачу в статусе PENDING
    task_dto = TaskDTO(
        project_id="c5668b6a-a2c6-439e-a4cf-dbc2e99db645",
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        trace_id="test_trace_cancel",
        payload=GenerationRequest(
            project_id="c5668b6a-a2c6-439e-a4cf-dbc2e99db645",
            prompt="modern room",
            style="japandi",
            image_id="asset://test/room.png"
        )
    )
    
    repo = TaskRepository(db_session)
    await repo.create(task_dto)
    await queue.enqueue(task_dto)

    # Функция-заглушка для executor, которая имитирует долгое выполнение
    async def mock_executor(task):
        await asyncio.sleep(5)

    # Патчим сессию для работы с тестовой БД в памяти
    class MockSessionContext:
        def __init__(self, session):
            self.session = session
        async def __aenter__(self):
            return self.session
        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass

    with patch("core.database.session.AsyncSessionLocal", return_value=MockSessionContext(db_session)):
        # Запускаем в фоновом режиме
        queue_task = asyncio.create_task(queue.start(mock_executor))
        await asyncio.sleep(0.1)  # Даем воркеру взять задачу из очереди
        
        # Отменяем таску воркера (имитация shutdown)
        queue_task.cancel()
        try:
            await queue_task
        except asyncio.CancelledError:
            pass

    # Проверяем, что задача в БД перевелась в failed с нужным описанием
    result = await db_session.execute(select(DBTask).where(DBTask.id == str(task_dto.id)))
    cancelled_task = result.scalars().first()
    assert cancelled_task.status == "failed"
    assert "worker shutdown/restart" in cancelled_task.error

