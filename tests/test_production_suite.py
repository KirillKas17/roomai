import os
import uuid
import pytest
import numpy as np
from PIL import Image
from unittest.mock import MagicMock

from api.dto.models import GenerationRequest, TaskDTO, TaskStatus, TaskType
from core.events.dispatcher import EventDispatcher
from core.pipeline.executor import PipelineExecutor
from core.config.loader import get_config
from core.database.models import Task as DBTask, Project as DBProject

def ensure_test_image(storage_root: str, relative_path: str) -> str:
    full_path = os.path.join(storage_root, relative_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    if not os.path.exists(full_path):
        img = Image.fromarray(np.zeros((384, 384, 3), dtype=np.uint8))
        img.save(full_path)
    return relative_path

async def run_scenario(db_session, intent: str, style: str, prompt: str, image_path: str, params: dict = None):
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
    
    base_params = {"steps": 5, "resolution": 384}
    if params:
        base_params.update(params)
        
    payload = GenerationRequest(
        project_id=project_id,
        intent=intent,
        style=style,
        prompt=prompt,
        image_path=rel_image,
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

    # Debug DB url and tables
    try:
        from sqlalchemy import inspect
        print("\n[DEBUG DB] URL:", db_session.bind.url)
        def get_tbls(conn):
            return inspect(conn).get_table_names()
        tbls = await db_session.run_sync(get_tbls)
        print("[DEBUG DB] TABLES:", tbls)
    except Exception as db_err:
        print("[DEBUG DB] Failed to inspect:", db_err)

    db_session.add(DBProject(id=str(task.project_id), name="Production Suite Project"))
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

# ==========================================
# GROUP 1: SMOKE TESTS (5)
# ==========================================

@pytest.mark.asyncio
async def test_smoke_redesign(db_session):
    task = await run_scenario(db_session, "full_redesign", "modern", "redesign this room", "uploads/smoke_redesign.jpg")
    assert task.status == TaskStatus.COMPLETED
    assert "scene_analysis" in task.result["metadata"]

@pytest.mark.asyncio
async def test_smoke_replace_sofa(db_session):
    task = await run_scenario(db_session, "replace_object", "scandinavian", "replace the sofa", "uploads/smoke_replace.jpg", {"object_type": "sofa"})
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_smoke_remove_chair(db_session):
    task = await run_scenario(db_session, "remove_object", "minimal", "remove the black chair", "uploads/smoke_remove.jpg", {"object_type": "chair"})
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_smoke_recolor_wall(db_session):
    task = await run_scenario(db_session, "recolor_object", "loft", "recolor the brick wall to grey", "uploads/smoke_recolor.jpg", {"object_type": "wall"})
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_smoke_change_style(db_session):
    task = await run_scenario(db_session, "change_style", "japandi", "make it cozy", "uploads/smoke_style.jpg")
    assert task.status == TaskStatus.COMPLETED

# ==========================================
# GROUP 2: MULTI-INTENT TESTS (5)
# ==========================================

@pytest.mark.asyncio
async def test_multi_intent_sofa_and_plants(db_session):
    task = await run_scenario(db_session, "replace_object", "scandinavian", "replace sofa and add plants", "uploads/multi_1.jpg", {"object_type": "sofa"})
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_multi_intent_chair_and_walls(db_session):
    task = await run_scenario(db_session, "replace_object", "minimal", "remove chair and repaint walls", "uploads/multi_2.jpg", {"object_type": "chair"})
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_multi_intent_kitchen_keep_floor(db_session):
    task = await run_scenario(db_session, "full_redesign", "modern", "modernize kitchen but keep floor", "uploads/multi_3.jpg")
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_multi_intent_cozy_redesign(db_session):
    task = await run_scenario(db_session, "change_style", "japandi", "make bedroom cozy and add a rug", "uploads/multi_4.jpg")
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_multi_intent_table_and_lighting(db_session):
    task = await run_scenario(db_session, "replace_object", "loft", "replace table and improve lighting", "uploads/multi_5.jpg", {"object_type": "table"})
    assert task.status == TaskStatus.COMPLETED

# ==========================================
# GROUP 3: GEOMETRY PRESERVATION TESTS (5)
# ==========================================

@pytest.mark.asyncio
async def test_geometry_kitchen_preserve(db_session):
    task = await run_scenario(db_session, "full_redesign", "modern", "redesign the kitchen", "uploads/geo_1.jpg")
    assert task.status == TaskStatus.COMPLETED
    assert task.payload.preserve_geometry is True

@pytest.mark.asyncio
async def test_geometry_bathroom_preserve(db_session):
    task = await run_scenario(db_session, "full_redesign", "luxury", "redesign the bathroom", "uploads/geo_2.jpg")
    assert task.status == TaskStatus.COMPLETED
    assert task.payload.preserve_geometry is True

@pytest.mark.asyncio
async def test_geometry_negation_walls(db_session):
    task = await run_scenario(db_session, "full_redesign", "scandinavian", "do not touch walls, replace table only", "uploads/geo_3.jpg")
    assert task.status == TaskStatus.COMPLETED
    assert task.payload.preserve_geometry is True

@pytest.mark.asyncio
async def test_geometry_keep_layout(db_session):
    task = await run_scenario(db_session, "full_redesign", "loft", "keep layout, replace sofa", "uploads/geo_4.jpg")
    assert task.status == TaskStatus.COMPLETED
    assert task.payload.preserve_geometry is True

@pytest.mark.asyncio
async def test_geometry_conservative_fallback(db_session):
    task = await run_scenario(db_session, "full_redesign", "modern", "change something", "uploads/geo_5.jpg")
    assert task.status == TaskStatus.COMPLETED

# ==========================================
# GROUP 4: EXTERIOR TESTS (5)
# ==========================================

@pytest.mark.asyncio
async def test_exterior_facade_redesign(db_session):
    task = await run_scenario(db_session, "full_redesign", "modern", "redesign building facade", "uploads/ext_1.jpg")
    assert task.status == TaskStatus.COMPLETED
    assert task.payload.preserve_geometry is True

@pytest.mark.asyncio
async def test_exterior_villa_transform(db_session):
    task = await run_scenario(db_session, "full_redesign", "luxury", "transform exterior of house into modern villa", "uploads/ext_2.jpg")
    assert task.status == TaskStatus.COMPLETED
    assert task.payload.preserve_geometry is True

@pytest.mark.asyncio
async def test_exterior_reconstruct_rebuild(db_session):
    task = await run_scenario(db_session, "full_redesign", "modern", "completely reconstruct facade", "uploads/ext_3.jpg")
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_exterior_cozy_garden(db_session):
    task = await run_scenario(db_session, "change_style", "scandinavian", "make exterior garden cozy", "uploads/ext_4.jpg")
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_exterior_cap_strength(db_session):
    task = await run_scenario(db_session, "full_redesign", "loft", "facade upgrade", "uploads/ext_5.jpg")
    assert task.status == TaskStatus.COMPLETED
    assert task.payload.params.get("strength") <= 0.72

# ==========================================
# GROUP 5: CAFE/COMMERCIAL TESTS (5)
# ==========================================

@pytest.mark.asyncio
async def test_commercial_cafe_redesign(db_session):
    task = await run_scenario(db_session, "full_redesign", "loft", "redesign this cafe", "uploads/com_1.jpg")
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_commercial_office_modernize(db_session):
    task = await run_scenario(db_session, "full_redesign", "minimal", "modernize the office workspace", "uploads/com_2.jpg")
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_commercial_restaurant_style(db_session):
    task = await run_scenario(db_session, "change_style", "luxury", "change restaurant style", "uploads/com_3.jpg")
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_commercial_lobby_recolor(db_session):
    task = await run_scenario(db_session, "recolor_object", "modern", "recolor hotel lobby desk", "uploads/com_4.jpg", {"object_type": "desk"})
    assert task.status == TaskStatus.COMPLETED

@pytest.mark.asyncio
async def test_commercial_bar_decor(db_session):
    task = await run_scenario(db_session, "replace_object", "loft", "replace bar counter and add lighting", "uploads/com_5.jpg", {"object_type": "counter"})
    assert task.status == TaskStatus.COMPLETED
