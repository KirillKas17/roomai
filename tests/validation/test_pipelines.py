import os
import uuid

import pytest

from api.dto.models import GenerationRequest, TaskDTO, TaskStatus, TaskType
from core.events.dispatcher import EventDispatcher
from core.pipeline.executor import PipelineExecutor
from core.providers.registry import ProviderRegistry, ProviderType
from providers.generation.diffusers_provider import DiffusersProvider

from unittest.mock import MagicMock, patch
from core.database.models import Task as DBTask, Project as DBProject
from PIL import Image

@pytest.fixture(autouse=True)
def mock_diffusers_pipeline():
    mock_pipe = MagicMock()
    mock_pipe.return_value = MagicMock(images=[Image.new("RGB", (384, 384), (0, 255, 0))])
    
    # YOLO Mock
    async def mock_yolo_detect(image_path):
        return [{"label": "sofa", "confidence": 0.9, "bbox": [10, 10, 100, 100]}]
        
    # Depth Mock
    async def mock_estimate_depth(image_path):
        import uuid
        import numpy as np
        depth_dir = "data/depth"
        os.makedirs(depth_dir, exist_ok=True)
        depth_path = os.path.join(depth_dir, f"depth_{uuid.uuid4().hex[:8]}.png")
        Image.fromarray(np.zeros((384, 384), dtype=np.uint8)).save(depth_path)
        return depth_path
        
    # Segmentation Mock
    async def mock_segment_surface(image_path, surface_type):
        import uuid
        import numpy as np
        mask_dir = "data/masks"
        os.makedirs(mask_dir, exist_ok=True)
        mask_path = os.path.join(mask_dir, f"mask_{uuid.uuid4().hex[:8]}.png")
        Image.fromarray(np.ones((384, 384), dtype=np.uint8) * 255).save(mask_path)
        return mask_path

    # SAM Mock
    async def mock_sam_click_segmentation(image_path, clicks):
        import uuid
        import numpy as np
        mask_dir = "data/masks"
        os.makedirs(mask_dir, exist_ok=True)
        mask_path = os.path.join(mask_dir, f"sam_mask_{uuid.uuid4().hex[:8]}.png")
        Image.fromarray(np.ones((384, 384), dtype=np.uint8) * 255).save(mask_path)
        return mask_path

    # Generation Mock
    async def mock_generate(*args, **kwargs):
        image_path = kwargs.get("image_path")
        if not image_path and args:
            for arg in args:
                if isinstance(arg, str) and (arg.endswith(".jpg") or arg.endswith(".png")):
                    image_path = arg
                    break
        if not image_path:
            image_path = "data/uploads/test_room.jpg"
            # Ensure folder exists
            os.makedirs(os.path.dirname(image_path), exist_ok=True)
            if not os.path.exists(image_path):
                Image.new("RGB", (384, 384), (0, 255, 0)).save(image_path)
        
        # We need to return a generated result image path.
        # Let's return a dummy result path.
        res_dir = "data/results"
        os.makedirs(res_dir, exist_ok=True)
        import uuid
        res_path = os.path.join(res_dir, f"inpaint_result_{uuid.uuid4().hex[:8]}.png")
        Image.new("RGB", (384, 384), (0, 255, 0)).save(res_path)
        return res_path

    # Подменяем методы на инстансах в реестре
    from core.providers.registry import ProviderRegistry, ProviderType
    registry = ProviderRegistry.get_instance()
    
    yolo_inst = registry.get(ProviderType.VISION, "yolo") if "yolo" in registry.list_providers(ProviderType.VISION) else None
    if yolo_inst:
        orig_yolo_detect = yolo_inst.detect
        yolo_inst.detect = mock_yolo_detect
        
    depth_inst = registry.get(ProviderType.VISION, "depth") if "depth" in registry.list_providers(ProviderType.VISION) else None
    if depth_inst:
        orig_depth_estimate = depth_inst.estimate_depth
        depth_inst.estimate_depth = mock_estimate_depth
        
    seg_inst = registry.get(ProviderType.VISION, "segmentation") if "segmentation" in registry.list_providers(ProviderType.VISION) else None
    if seg_inst:
        orig_seg_surface = seg_inst.segment_surface
        seg_inst.segment_surface = mock_segment_surface
        
    sam_inst = registry.get(ProviderType.VISION, "sam") if "sam" in registry.list_providers(ProviderType.VISION) else None
    if sam_inst:
        orig_sam_click = sam_inst.click_segmentation
        sam_inst.click_segmentation = mock_sam_click_segmentation

    # Подменим методы на всех провайдерах генерации
    providers_to_mock = ["diffusers", "horde", "huggingface", "controlnet", "local_basic"]
    orig_methods = {}
    
    for p_name in providers_to_mock:
        prov = registry.get(ProviderType.GENERATION, p_name) if p_name in registry.list_providers(ProviderType.GENERATION) else None
        if prov:
            orig_methods[p_name] = {
                "generate_image": getattr(prov, "generate_image", None),
                "image_to_image": getattr(prov, "image_to_image", None),
                "inpaint": getattr(prov, "inpaint", None),
                "img2img": getattr(prov, "img2img", None),
                "redesign": getattr(prov, "redesign", None),
            }
            if hasattr(prov, "generate_image"):
                prov.generate_image = mock_generate
            if hasattr(prov, "image_to_image"):
                prov.image_to_image = mock_generate
            if hasattr(prov, "inpaint"):
                prov.inpaint = mock_generate
            if hasattr(prov, "img2img"):
                prov.img2img = mock_generate
            if hasattr(prov, "redesign"):
                prov.redesign = mock_generate
        
    with patch("core.generation.model_manager.ModelManager.load_pipeline", return_value=mock_pipe), \
         patch("core.generation.model_manager.ModelManager.get_controlnet", return_value=MagicMock()), \
         patch("providers.vision.object_detection.yolo_provider.YOLOProvider.detect", side_effect=mock_yolo_detect), \
         patch("providers.vision.depth_provider.DepthProvider.estimate_depth", side_effect=mock_estimate_depth), \
         patch("providers.vision.segmentation_provider.SemanticSegmentationProvider.segment_surface", side_effect=mock_segment_surface), \
         patch("providers.vision.sam_provider.SAMProvider.click_segmentation", side_effect=mock_sam_click_segmentation):
        yield

    # Восстанавливаем оригинальные методы после теста
    if yolo_inst:
        yolo_inst.detect = orig_yolo_detect
    if depth_inst:
        depth_inst.estimate_depth = orig_depth_estimate
    if seg_inst:
        seg_inst.segment_surface = orig_seg_surface
    if sam_inst:
        sam_inst.click_segmentation = orig_sam_click

    for p_name, methods in orig_methods.items():
        prov = registry.get(ProviderType.GENERATION, p_name)
        if prov:
            for m_name, m_val in methods.items():
                if m_val is not None:
                    setattr(prov, m_name, m_val)

@pytest.mark.asyncio
async def test_full_redesign_pipeline_validation(db_session):
    """
    Validate the full redesign pipeline end-to-end.
    """
    dispatcher = EventDispatcher()
    
    # Mock session factory for the executor
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = db_session
    
    registry = ProviderRegistry.get_instance()
    registry.register(ProviderType.GENERATION, "diffusers", DiffusersProvider(), is_default=True)
    executor = PipelineExecutor(dispatcher, session_factory=mock_session_factory)
    
    # Setup mock task
    project_id = uuid.uuid4()
    image_path = "uploads/test_room.jpg" 
    
    from core.config.loader import get_config
    storage_root = get_config().get("storage.root", "data")
    full_image_path = os.path.join(storage_root, image_path)
    os.makedirs(os.path.dirname(full_image_path), exist_ok=True)
    if not os.path.exists(full_image_path):
        import numpy as np
        from PIL import Image
        img = Image.fromarray(np.zeros((512, 512, 3), dtype=np.uint8))
        img.save(full_image_path)

    payload = GenerationRequest(
        project_id=project_id,
        intent="full_redesign",
        style="modern",
        image_path=image_path,
        request_analysis=True,
        params={"steps": 5, "resolution": 384} # Speed up test
    )
    
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        type=TaskType.GENERATE,
        trace_id=str(uuid.uuid4()),
        payload=payload
    )

    # Register in DB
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
    assert "image_url" in task.result
    assert "scene_analysis" in task.result["metadata"]
    assert "depth_map" in task.result["metadata"]

@pytest.mark.asyncio
async def test_object_replace_pipeline_validation(db_session):
    """
    Validate the replace object pipeline.
    """
    dispatcher = EventDispatcher()
    
    # Mock session factory for the executor
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = db_session

    registry = ProviderRegistry.get_instance()
    registry.register(ProviderType.GENERATION, "diffusers", DiffusersProvider(), is_default=True)
    executor = PipelineExecutor(dispatcher, session_factory=mock_session_factory)
    
    project_id = uuid.uuid4()
    image_path = "uploads/test_room.jpg"
    mask_path = "masks/test_mask.png"
    
    from core.config.loader import get_config
    storage_root = get_config().get("storage.root", "data")
    full_mask_path = os.path.join(storage_root, mask_path)
    os.makedirs(os.path.dirname(full_mask_path), exist_ok=True)
    import numpy as np
    from PIL import Image
    mask = Image.fromarray(np.ones((512, 512), dtype=np.uint8) * 255)
    mask.save(full_mask_path)

    payload = GenerationRequest(
        project_id=project_id,
        intent="replace_object",
        style="scandinavian",
        image_path=image_path,
        mask_path=mask_path,
        params={"steps": 5, "resolution": 384, "object_type": "sofa"}
    )
    
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        type=TaskType.GENERATE,
        trace_id=str(uuid.uuid4()),
        payload=payload
    )

    # Register in DB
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
    from core.config.manager import ConfigManager
    from core.config.loader import get_config
    config_mgr = ConfigManager.get_instance()
    config_loader = get_config()
    
    orig_mock = config_mgr.config.setdefault("app", {}).get("mock_mode", False)
    orig_allow = config_mgr.config.setdefault("generation", {}).get("allow_local_generation", False)
    
    config_mgr.config["app"]["mock_mode"] = False
    config_mgr.config["generation"]["allow_local_generation"] = True
    config_loader.config_dict.setdefault("app", {})["mock_mode"] = False
    config_loader.config_dict.setdefault("generation", {})["allow_local_generation"] = True
    
    # Also synchronize executor context config
    executor.ctx.config.config.setdefault("app", {})["mock_mode"] = False
    executor.ctx.config.config.setdefault("generation", {})["allow_local_generation"] = True
    
    try:
        await executor.execute(task)
    finally:
        config_mgr.config["app"]["mock_mode"] = orig_mock
        config_mgr.config["generation"]["allow_local_generation"] = orig_allow
        config_loader.config_dict["app"]["mock_mode"] = orig_mock
        config_loader.config_dict["generation"]["allow_local_generation"] = orig_allow
    
    assert task.status == TaskStatus.COMPLETED
    assert "inpaint" in task.result["image_url"] or "relight" in task.result["image_url"] or "control" in task.result["image_url"]
