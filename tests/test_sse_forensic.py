import pytest
import asyncio
import json
import uuid
from unittest.mock import AsyncMock, MagicMock
from fastapi import Request
from api.routes.tasks import stream_task
from api.routes.sessions import stream_session
from core.database.models import Task as DBTask, EditingSessionDB, Project as DBProject
from api.dto.models import TaskStatus, TaskType

@pytest.fixture(autouse=True)
def force_in_memory_event_bus():
    from core.config.manager import ConfigManager
    from core.events import event_bus
    
    config = ConfigManager.get_instance()
    old_bus_type = config.config.get("event_bus", {}).get("type")
    
    # Force in-memory bus type
    config.config.setdefault("event_bus", {})["type"] = "in_memory"
    
    # Reset singleton event bus instance
    old_instance = event_bus._event_bus_instance
    event_bus._event_bus_instance = None
    
    yield
    
    # Restore configuration
    if old_bus_type is not None:
        config.config["event_bus"]["type"] = old_bus_type
    else:
        config.config.pop("event_bus", None)
    event_bus._event_bus_instance = old_instance

@pytest.mark.asyncio
async def test_tasks_sse_early_disconnect(db_session):
    """
    Проверяет, что при немедленном отключении клиента (is_disconnected()=True)
    до создания подписки на шину событий не происходит UnboundLocalError
    и генератор корректно завершается.
    """
    task_id = uuid.uuid4()
    project_id = str(uuid.uuid4())

    # Добавляем проект
    db_session.add(DBProject(id=project_id, name="Task Test Project"))
    await db_session.commit()
    
    # Добавляем задачу в базу
    db_task = DBTask(
        id=str(task_id),
        project_id=project_id,
        status=TaskStatus.PENDING.value,
        trace_id="test-trace-id",
        payload={
            "prompt": "test prompt",
            "room_type": "bedroom",
            "project_id": project_id
        }
    )
    db_session.add(db_task)
    await db_session.commit()

    # Создаем фиктивный Request, который сразу отключен
    mock_request = MagicMock(spec=Request)
    
    # Метод is_disconnected должен возвращать True
    async def is_disconnected_mock():
        return True
    mock_request.is_disconnected = is_disconnected_mock

    # Вызываем эндпоинт
    response = await stream_task(task_id=task_id, request=mock_request)
    
    # Пробуем прочитать генератор до конца
    events = []
    try:
        async for evt in response.body_iterator:
            events.append(evt)
    except Exception as e:
        # Тест провалится, если возникнет UnboundLocalError
        pytest.fail(f"SSE generator raised unexpected error: {e}")

    # Должен вернуться как минимум initial payload
    assert len(events) >= 1
    # Первый элемент должен быть update
    initial_event = events[0]
    assert initial_event["event"] == "update"
    data = json.loads(initial_event["data"])
    assert data["task_id"] == str(task_id)
    assert data["status"] == "pending"

@pytest.mark.asyncio
async def test_sessions_sse_early_disconnect(db_session):
    """
    Аналогично для сессий: проверяет, что при отключении клиента до подписки
    не выбрасывается UnboundLocalError.
    """
    session_id = uuid.uuid4()
    project_id = str(uuid.uuid4())

    # Добавляем проект для внешнего ключа
    db_session.add(DBProject(id=project_id, name="SSE Test Project"))
    await db_session.commit()

    # Создаем сессию
    db_session.add(EditingSessionDB(
        id=str(session_id),
        project_id=project_id,
        active_graph={}
    ))
    await db_session.commit()

    # Фиктивный отключенный запрос
    mock_request = MagicMock(spec=Request)
    async def is_disconnected_mock():
        return True
    mock_request.is_disconnected = is_disconnected_mock
    mock_request.headers = MagicMock()
    mock_request.headers.get = MagicMock(return_value=None)

    # Вызываем эндпоинт
    response = await stream_session(session_id=session_id, request=mock_request, db=db_session)

    events = []
    try:
        async for evt in response.body_iterator:
            events.append(evt)
    except Exception as e:
        pytest.fail(f"SSE generator raised unexpected error: {e}")

    # Так как подписка не началась из-за отключения (или мы вышли после первых проверок),
    # генератор должен корректно завершиться.
    assert isinstance(events, list)

@pytest.mark.asyncio
async def test_tasks_sse_not_found(db_session):
    """
    Проверяет, что при запросе несуществующей задачи возвращается корректная ошибка SSE
    и генератор завершается, не входя в бесконечный цикл.
    """
    nonexistent_id = uuid.uuid4()
    mock_request = MagicMock(spec=Request)
    async def is_disconnected_mock():
        return False
    mock_request.is_disconnected = is_disconnected_mock

    response = await stream_task(task_id=nonexistent_id, request=mock_request)
    events = []
    async for evt in response.body_iterator:
        events.append(evt)

    assert len(events) == 1
    assert events[0]["event"] == "error"
    data = json.loads(events[0]["data"])
    assert "Task not found" in data["message"]
