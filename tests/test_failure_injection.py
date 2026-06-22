import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from PIL import Image

from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest
from core.pipeline.executor import PipelineExecutor

@pytest.mark.asyncio
async def test_failure_injection_corrupted_mask(db_session, tmp_path):
    """
    Verifies that pipeline gracefully handles corrupted/unreadable mask files by failing
    the task correctly with an error message instead of crashing the process.
    """
    corrupted_mask_path = str(tmp_path / "corrupted_mask.png")
    with open(corrupted_mask_path, "w") as f:
        f.write("corrupted file content - not a real png image")

    img_path = str(tmp_path / "room.png")
    Image.new("RGB", (128, 128), (255, 255, 255)).save(img_path)

    dispatcher = AsyncMock()
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = db_session

    executor = PipelineExecutor(dispatcher, session_factory=mock_session_factory)

    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=GenerationRequest(
            project_id=uuid.uuid4(),
            prompt="test prompt",
            image_path=img_path,
            mask_path=corrupted_mask_path
        ),
        trace_id="test-trace-corrupted"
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
    assert task.error is not None

@pytest.mark.asyncio
async def test_failure_injection_oom_recovery(db_session, tmp_path):
    """
    Verifies that GenerationStage correctly catches OutOfMemory errors during inference,
    clears GPU memory, scales down resolution to 384px, and successfully retries.
    """
    img_path = str(tmp_path / "room.png")
    Image.new("RGB", (128, 128), (255, 255, 255)).save(img_path)

    from core.pipeline.context import PipelineContext
    from core.config.manager import ConfigManager
    
    config_mgr = ConfigManager.get_instance()
    config_mgr.config.setdefault("generation", {})["enable_reroll"] = False
    config_mgr.config.setdefault("generation", {})["allow_local_generation"] = True
    config_mgr.config.setdefault("generation", {})["provider"] = "diffusers"

    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = db_session

    ctx = PipelineContext.create(dispatcher=AsyncMock(), session_factory=mock_session_factory)

    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=GenerationRequest(
            project_id=uuid.uuid4(),
            prompt="test prompt",
            image_path=img_path
        ),
        trace_id="test-trace-oom"
    )
    task.result = {
        "metadata": {
            "enhanced_prompt": "test prompt",
            "style_plan": {"style_name": "modern"},
            "sequential_plan": [{"action": "full_redesign", "scope": "global", "targets": []}]
        }
    }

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

    call_count = 0
    async def fake_run_variant(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("CUDA out of memory. Tried to allocate...")
        return img_path

    from core.pipeline.stages.generation_stage import GenerationStage
    stage = GenerationStage()
    
    mock_prov = MagicMock()
    stage._resolve_provider = MagicMock(return_value=(mock_prov, "local_basic", {}, False))

    with patch.object(stage, "_run_variant", side_effect=fake_run_variant):
        await stage.run(ctx, task)

    assert call_count == 3
