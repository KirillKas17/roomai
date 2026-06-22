import pytest
from unittest.mock import MagicMock, AsyncMock
import uuid
from datetime import datetime

from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest
from core.events.dispatcher import BaseEvent, EventDispatcher, EventType
from core.queue.celery_queue import CeleryTaskQueue
from core.database.models import Task as DBTask, Project as DBProject
from sqlalchemy.ext.asyncio import AsyncSession

@pytest.mark.asyncio
async def test_celery_task_queue_cancel(db_session: AsyncSession):
    # Setup mock event dispatcher
    dispatcher = MagicMock(spec=EventDispatcher)
    dispatcher.dispatch = AsyncMock()
    
    # Initialize CeleryTaskQueue
    queue = CeleryTaskQueue(dispatcher)
    
    # Mock celery app and task
    mock_celery_app = MagicMock()
    mock_execute = MagicMock()
    queue.celery_app = mock_celery_app
    queue.execute_pipeline_task = mock_execute
    
    # Generate test project and task
    project_id = uuid.uuid4()
    # Insert project
    db_proj = DBProject(id=str(project_id), name="Celery Test Project")
    db_session.add(db_proj)
    await db_session.commit()
    
    task_id = uuid.uuid4()
    db_task = DBTask(
        id=str(task_id),
        project_id=str(project_id),
        status=TaskStatus.PENDING.value,
        trace_id="celery-trace",
        payload={"project_id": str(project_id), "fast_mode": True}
    )
    db_session.add(db_task)
    await db_session.commit()
    
    # Test enqueue using apply_async
    task_dto = TaskDTO(
        id=task_id,
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=GenerationRequest(
            user_id="user_test",
            project_id=project_id,
            prompt="modern kitchen",
            room_type="kitchen"
        ),
        trace_id="celery-trace",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    await queue.enqueue(task_dto)
    
    # Assert apply_async was called with correct task_id
    mock_execute.apply_async.assert_called_once()
    kwargs = mock_execute.apply_async.call_args[1]
    assert kwargs["task_id"] == str(task_id)
    
    # Test cancel_task
    await queue.cancel_task(task_id)
    
    # Assert revoke was called on celery app control
    mock_celery_app.control.revoke.assert_called_once_with(str(task_id), terminate=True)
    
    # Check task in DB is updated to CANCELLED
    from core.database.repository import TaskRepository
    db_session.expire_all()
    repo = TaskRepository(db_session)
    updated_task = await repo.get(str(task_id))
    assert updated_task is not None
    assert updated_task.status == TaskStatus.CANCELLED
    
    # Assert event was dispatched
    dispatcher.dispatch.assert_called()
    called_events = [args[0] for args, _ in dispatcher.dispatch.call_args_list]
    failed_event = next(e for e in called_events if e.event_type == EventType.TASK_FAILED)
    assert failed_event.payload["task_id"] == str(task_id)
    assert failed_event.payload["preview_status"] == "cancelled"
