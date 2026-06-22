import os
import uuid
import pytest
import numpy as np
import torch
from PIL import Image
from unittest.mock import MagicMock

from api.dto.models import GenerationRequest, TaskDTO, TaskType
from core.events.dispatcher import EventDispatcher
from core.pipeline.executor import PipelineExecutor
from core.config.loader import get_config
from core.database.models import Task as DBTask, Project as DBProject


def ensure_test_image(storage_root: str, relative_path: str) -> str:
    full_path = os.path.join(storage_root, relative_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    if not os.path.exists(full_path):
        img = Image.fromarray(np.zeros((512, 512, 3), dtype=np.uint8))
        img.save(full_path)
    return relative_path


def ensure_test_mask(storage_root: str, relative_path: str) -> str:
    full_path = os.path.join(storage_root, relative_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    if not os.path.exists(full_path):
        mask = Image.fromarray(np.ones((512, 512), dtype=np.uint8) * 255)
        mask.save(full_path)
    return relative_path


def has_gpu() -> bool:
    try:
        return torch.cuda.is_available()
    except Exception:
        return False


async def run_scenario(
    db_session,
    intent: str,
    style: str,
    prompt: str,
    image_path: str,
    mask_path: str | None = None,
    object_type: str | None = None,
    params: dict = None,
):
    from core.generation.runtime_cache import RuntimeCache
    cache = RuntimeCache.get_instance()
    cache._mem_cache.clear()
    if os.path.exists(cache.cache_dir):
        for f in os.listdir(cache.cache_dir):
            try:
                os.remove(os.path.join(cache.cache_dir, f))
            except Exception:
                pass
                
    config = get_config()
    orig_mock = config.get("app.mock_mode")
    config.config_dict["app"]["mock_mode"] = True
    
    dispatcher = EventDispatcher()
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = db_session
    
    executor = PipelineExecutor(dispatcher, session_factory=mock_session_factory)
    project_id = uuid.uuid4()
    storage_root = config.get("storage.root", "data")
    
    rel_image = ensure_test_image(storage_root, image_path)
    rel_mask = ensure_test_mask(storage_root, mask_path) if mask_path else None
    
    base_params = {"steps": 5, "resolution": 384}
    if object_type:
        base_params["object_type"] = object_type
    if params:
        base_params.update(params)
        
    payload = GenerationRequest(
        project_id=project_id,
        intent=intent,
        style=style,
        prompt=prompt,
        image_path=rel_image,
        mask_path=rel_mask,
        request_analysis=True,
        params=base_params
    )
    
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        type=TaskType.GENERATE,
        trace_id=str(uuid.uuid4()),
        payload=payload
    )

    db_session.add(DBProject(id=str(task.project_id), name="Modern Gen Project"))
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
    config.config_dict["app"]["mock_mode"] = orig_mock
    
    return task


@pytest.mark.skipif(not has_gpu(), reason="Requires GPU for full pipeline execution")
@pytest.mark.asyncio
async def test_scenario_replace_sofa(db_session):
    """Scenario 1: replace sofa — GPU required"""
    task = await run_scenario(
        db_session=db_session,
        intent="replace_object",
        style="scandinavian",
        prompt="replace the old sofa with a modern Scandinavian beige fabric couch",
        image_path="uploads/room_sofa.jpg",
        mask_path="masks/sofa_mask.png",
        object_type="sofa"
    )
    assert task is not None
    assert task.status.value == "completed"
    assert task.result is not None
    assert "image_url" in task.result


@pytest.mark.skipif(not has_gpu(), reason="Requires GPU for full pipeline execution")
@pytest.mark.asyncio
async def test_scenario_redesign_bedroom(db_session):
    """Scenario 2: redesign bedroom — GPU required"""
    task = await run_scenario(
        db_session=db_session,
        intent="full_redesign",
        style="japandi",
        prompt="complete cozy redesign of this bedroom into a modern Japandi retreat",
        image_path="uploads/bedroom_before.jpg"
    )
    assert task is not None
    assert task.status.value == "completed"
    assert task.result is not None


@pytest.mark.skipif(not has_gpu(), reason="Requires GPU for full pipeline execution")
@pytest.mark.asyncio
async def test_scenario_recolor_kitchen(db_session):
    """Scenario 3: recolor kitchen — GPU required"""
    task = await run_scenario(
        db_session=db_session,
        intent="recolor_object",
        style="warm_modern",
        prompt="recolor the dark wooden cabinets to warm taupe finish",
        image_path="uploads/kitchen_before.jpg",
        mask_path="masks/cabinet_mask.png",
        object_type="cabinets"
    )
    assert task is not None
    assert task.status.value == "completed"
    assert task.result is not None


@pytest.mark.skipif(not has_gpu(), reason="Requires GPU for full pipeline execution")
@pytest.mark.asyncio
async def test_scenario_luxury_transformation(db_session):
    """Scenario 4: luxury transformation — GPU required"""
    task = await run_scenario(
        db_session=db_session,
        intent="full_redesign",
        style="luxury",
        prompt="luxury modern living room transformation with marble walls and gold accents",
        image_path="uploads/living_room_before.jpg"
    )
    assert task is not None
    assert task.status.value == "completed"
    assert task.result is not None
