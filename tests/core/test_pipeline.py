import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch
from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest
from core.pipeline.executor import PipelineExecutor
from core.events.dispatcher import EventDispatcher

@pytest.mark.asyncio
async def test_pipeline_executor_mock_mode(db_session):
    dispatcher = AsyncMock(spec=EventDispatcher)
    
    # Mock session factory for the executor
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = db_session
    
    executor = PipelineExecutor(dispatcher, session_factory=mock_session_factory)

    mock_handler = AsyncMock()
    mock_handler.run = AsyncMock()
    with patch("core.pipeline.executor.get_stage_handler", return_value=mock_handler) as mock_get:
        task = TaskDTO(
            id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            type=TaskType.GENERATE,
            status=TaskStatus.PENDING,
            payload=GenerationRequest(
                project_id=uuid.uuid4(),
                prompt="test prompt"
            ),
            trace_id="test-trace"
        )
        
        # We need to manually add the task to the DB because executor.execute calls repo.update()
        # which expects the task to exist.
        from core.database.models import Task as DBTask, Project as DBProject
        db_session.add(DBProject(id=str(task.project_id), name="Test"))
        db_session.add(DBTask(
            id=str(task.id), 
            project_id=str(task.project_id),
            status=task.status.value,
            payload=task.payload.model_dump(mode='json'),
            current_stage=task.current_stage.value,
            trace_id=task.trace_id
        ))
        await db_session.commit()

        await executor.execute(task)

        assert task.status == TaskStatus.COMPLETED
        assert mock_handler.run.call_count > 0
        
        # Verify persistence
        from core.database.repository import TaskRepository
        repo = TaskRepository(db_session)
        persisted_task = await repo.get(str(task.id))
        assert persisted_task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_pipeline_executor_failure(db_session):
    dispatcher = AsyncMock(spec=EventDispatcher)
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = db_session
    executor = PipelineExecutor(dispatcher, session_factory=mock_session_factory)

    mock_handler = AsyncMock()
    mock_handler.run = AsyncMock(side_effect=Exception("Test Error"))
    with patch("core.pipeline.executor.get_stage_handler", return_value=mock_handler):

        task = TaskDTO(
            id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            type=TaskType.GENERATE,
            status=TaskStatus.PENDING,
            payload=GenerationRequest(
                project_id=uuid.uuid4(),
                prompt="test prompt"
            ),
            trace_id="test-trace"
        )

        from core.database.models import Task as DBTask, Project as DBProject
        db_session.add(DBProject(id=str(task.project_id), name="Test"))
        db_session.add(DBTask(
            id=str(task.id),
            project_id=str(task.project_id),
            status=task.status.value,
            payload=task.payload.model_dump(mode='json'),
            current_stage=task.current_stage.value,
            trace_id=task.trace_id
        ))
        await db_session.commit()

        await executor.execute(task)

        assert task.status == TaskStatus.FAILED
        assert "Test Error" in task.error
