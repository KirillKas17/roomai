import os
import uuid
import pytest
from PIL import Image
from unittest.mock import AsyncMock, MagicMock

from core.router.scene_aware_prompt_augmenter import SceneAwarePromptAugmenter
from providers.generation.ic_light_provider import ICLightProvider
from core.critic.reroll_orchestrator import RerollOrchestrator
from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest
from core.pipeline.executor import PipelineExecutor
from core.providers.registry import ProviderRegistry
from core.database.models import Task as DBTask, Project as DBProject
from core.events.dispatcher import EventDispatcher
from core.config.loader import get_config


def test_scene_aware_prompt_augmentation():
    augmenter = SceneAwarePromptAugmenter()
    original_prompt = "modern sofa"
    scene_graph = {"objects": [{"label": "sofa"}, {"label": "floor"}]}
    material_analysis = {"detected_materials": {"floor": "oak", "sofa": "boucle"}}
    style_plan = {"style_name": "japandi", "lighting_profile": "soft warm natural light"}

    final_prompt = augmenter.augment(
        original_prompt, scene_graph, material_analysis, style_plan
    )

    # Проверяем, что добавились материалы и стиль
    assert "sofa" in final_prompt
    assert "japandi" in final_prompt
    assert "boucle" in final_prompt
    assert "oak" in final_prompt


@pytest.mark.asyncio
async def test_ic_light_provider_mock(monkeypatch):
    # Включаем mock_mode
    monkeypatch.setitem(get_config().config_dict.setdefault("app", {}), "mock_mode", True)

    provider = ICLightProvider.get_instance()
    img_path = "data/assets/test_flux.png"
    
    os.makedirs("data/assets", exist_ok=True)
    with Image.new("RGB", (64, 64), color="red") as img:
        img.save(img_path)

    res_path = await provider.relight(
        image_path=img_path,
        mask_path=None,
        light_source="warm light",
        trace_id="test_trace"
    )
    assert res_path == img_path


@pytest.mark.asyncio
async def test_advanced_visual_critic_scoring(monkeypatch):
    # Включаем mock_mode
    monkeypatch.setitem(get_config().config_dict.setdefault("app", {}), "mock_mode", True)

    orchestrator = RerollOrchestrator()
    img_path = "data/assets/test_flux.png"

    with Image.new("RGB", (64, 64), color="blue") as img:
        img.save(img_path)

    decision = await orchestrator.evaluate_and_decide(
        image_path=img_path,
        depth_map_path=None,
        objects_data=[{"label": "chair", "bbox": [0, 0, 50, 50]}],
        style_preset="minimal",
        material_harmonious=True,
        dominant_colors=["#ffffff"],
        image_stats={"brightness": 0.5},
        current_strength=0.7,
        trace_id="test_trace"
    )

    assert decision.final_score > 0.0
    assert not decision.should_reroll


@pytest.mark.asyncio
async def test_preview_to_final_consistency(db_session, monkeypatch):
    registry = ProviderRegistry.get_instance()
    
    # Включаем mock_mode
    monkeypatch.setitem(get_config().config_dict.setdefault("app", {}), "mock_mode", True)

    dispatcher = AsyncMock(spec=EventDispatcher)
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = db_session

    executor = PipelineExecutor(dispatcher, session_factory=mock_session_factory)

    img_path = "data/assets/test_flux.png"
    with Image.new("RGB", (64, 64), color="green") as img:
        img.save(img_path)
        
    mask_path = "data/assets/dummy_mask.png"
    with Image.new("L", (64, 64), color=255) as mask:
        mask.save(mask_path)

    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=GenerationRequest(
            project_id=uuid.uuid4(),
            prompt="cozy chair",
            image_path=img_path,
            mask_path=mask_path
        ),
        trace_id="test-p1-consistency-trace"
    )

    # Добавляем проект и таску в БД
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

    # Проверяем, что в метаданных сохранились seed и CN weight
    observability = task.result["metadata"].get("observability", {})
    best_seeds = observability.get("best_seeds", {})
    best_cn_weights = observability.get("best_cn_weights", {})

    assert len(best_seeds) > 0
    assert len(best_cn_weights) > 0


@pytest.mark.asyncio
async def test_infinite_reroll_prevention(monkeypatch):
    """Проверяет, что рероллы останавливаются по лимиту при стабильно низких оценках."""
    monkeypatch.setitem(get_config().config_dict.setdefault("app", {}), "mock_mode", True)
    # Устанавливаем порог 0.90 для гарантированного срабатывания реролла
    monkeypatch.setitem(
        get_config().config_dict.setdefault("generation", {}).setdefault("critic", {}),
        "threshold",
        0.90
    )
    
    orchestrator = RerollOrchestrator()
    img_path = "data/assets/test_flux.png"
    
    decisions = []
    for count in range(4):
        decision = await orchestrator.evaluate_and_decide(
            image_path=img_path,
            depth_map_path=None,
            objects_data=[{"label": "chair", "bbox": [0, 0, 50, 50]}],
            style_preset="minimal",
            material_harmonious=False,
            dominant_colors=["#ff0000"],
            image_stats={"brightness": 0.99},
            current_strength=0.7,
            reroll_count=count
        )
        decisions.append(decision)
        
    assert decisions[0].should_reroll is True
    assert decisions[2].should_reroll is True
    # На 4-й раз (reroll_count=3) should_reroll обязан быть False для предотвращения вечного цикла
    assert decisions[3].should_reroll is False


@pytest.mark.asyncio
async def test_broken_relight_output_recovery(monkeypatch):
    """Имитация сбоя / поломки картинки в IC-Light и проверка безопасного восстановления оригинального кадра."""
    monkeypatch.setitem(get_config().config_dict.setdefault("app", {}), "mock_mode", False)
    
    provider = ICLightProvider.get_instance()
    
    def mock_open_raise(*args, **kwargs):
        raise IOError("Corrupted image file in test")
        
    monkeypatch.setattr(Image, "open", mock_open_raise)
    
    res = await provider.relight(
        image_path="data/assets/test_flux.png",
        mask_path=None,
        trace_id="test_crash"
    )
    # Должен безопасно вернуться исходный путь
    assert res == "data/assets/test_flux.png"


@pytest.mark.asyncio
async def test_cuda_oom_during_relight(monkeypatch):
    """Проверка переключения IC-Light на CPU fallback при нехватке VRAM (OutOfMemoryError)."""
    import torch
    monkeypatch.setitem(get_config().config_dict.setdefault("app", {}), "mock_mode", False)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    
    provider = ICLightProvider.get_instance()
    
    orig_save = Image.Image.save
    def mock_save(self_img, fp, *args, **kwargs):
        if "relight_" in str(fp) and provider.device == "cuda":
            raise torch.cuda.OutOfMemoryError("CUDA out of memory in test")
        return orig_save(self_img, fp, *args, **kwargs)
        
    monkeypatch.setattr(Image.Image, "save", mock_save)
    
    res = await provider.relight(
        image_path="data/assets/test_flux.png",
        mask_path=None,
        trace_id="test_oom"
    )
    # Устройство переключилось на cpu
    assert provider.device == "cpu"
    assert res != "data/assets/test_flux.png"


@pytest.mark.asyncio
async def test_seed_desync_determinism(db_session, monkeypatch):
    """Проверка, что финальная генерация с использованием сохраненных семян превью детерминирована."""
    monkeypatch.setitem(get_config().config_dict.setdefault("app", {}), "mock_mode", True)
    
    dispatcher = AsyncMock(spec=EventDispatcher)
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = db_session
    
    executor = PipelineExecutor(dispatcher, session_factory=mock_session_factory)
    
    img_path = "data/assets/test_flux.png"
    mask_path = "data/assets/dummy_mask.png"
    
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=GenerationRequest(
            project_id=uuid.uuid4(),
            prompt="cozy chair",
            image_path=img_path,
            mask_path=mask_path,
            seed=42
        ),
        trace_id="test-p1-determinism-trace"
    )
    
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
    
    observability = task.result["metadata"].get("observability", {})
    best_seeds = observability.get("best_seeds", {})
    
    assert best_seeds.get("0") == 42
    
    gen_meta = task.result["metadata"].get("generation", {})
    assert gen_meta.get("seed") == 42


@pytest.mark.asyncio
async def test_adaptive_preview_resolution():
    """Тест адаптивного выбора разрешения превью."""
    from core.pipeline.stages.generation_stage import GenerationStage
    stage = GenerationStage()
    
    res = stage.select_preview_resolution(bbox=[0, 0, 100, 100], is_fast_interaction=True)
    assert res == 256
    
    res = stage.select_preview_resolution(bbox=[0, 0, 0.1, 0.1], is_fast_interaction=False)
    assert res == 256
    
    res = stage.select_preview_resolution(bbox=[0, 0, 0.4, 0.4], is_fast_interaction=False)
    assert res == 384
    
    res = stage.select_preview_resolution(bbox=[0, 0, 0.8, 0.8], is_fast_interaction=False)
    assert res == 512


@pytest.mark.asyncio
async def test_hybrid_object_identity():
    """Тест стабильности Object IDs по гибридной метрике."""
    from core.scene_analysis.scene_object_registry import SceneObjectRegistry
    registry = SceneObjectRegistry()
    
    old_registry = [
        {
            "object_uuid": "stable-sofa-uuid",
            "label": "sofa",
            "bbox": [100.0, 100.0, 300.0, 300.0],
            "centroid": [200.0, 200.0],
            "clip_embedding": [0.1, 0.2, 0.3],
            "parent_version": None,
            "generation_epoch": 0
        }
    ]
    
    detected = [
        {
            "label": "sofa",
            "bbox": [105.0, 95.0, 295.0, 305.0],
            "clip_embedding": [0.11, 0.19, 0.31]
        }
    ]
    
    matched = registry.match_objects(
        detected_objects=detected,
        existing_registry=old_registry,
        current_epoch=1
    )
    
    assert len(matched) == 1
    assert matched[0].object_uuid == "stable-sofa-uuid"
    assert matched[0].generation_epoch == 1


@pytest.mark.asyncio
async def test_epoch_sync_and_cancellation():
    """Тест отмены устаревших превью и инкремента эпох в очереди задач."""
    from core.queue.manager import TaskQueue
    from core.events.dispatcher import EventDispatcher
    
    dispatcher = AsyncMock(spec=EventDispatcher)
    queue = TaskQueue(dispatcher)
    
    pid = uuid.uuid4()
    
    task1 = TaskDTO(
        id=uuid.uuid4(),
        project_id=pid,
        payload=GenerationRequest(project_id=pid, fast_mode=True),
        trace_id="t1"
    )
    task2 = TaskDTO(
        id=uuid.uuid4(),
        project_id=pid,
        payload=GenerationRequest(project_id=pid, fast_mode=True),
        trace_id="t2"
    )
    task3 = TaskDTO(
        id=uuid.uuid4(),
        project_id=pid,
        payload=GenerationRequest(project_id=pid, fast_mode=True),
        trace_id="t3"
    )
    
    await queue.enqueue(task1)
    assert task1.payload.params.get("preview_generation_epoch") == 1
    
    await queue.enqueue(task2)
    assert task2.payload.params.get("preview_generation_epoch") == 2
    assert task1.status == TaskStatus.CANCELLED
    
    await queue.enqueue(task3)
    assert task3.payload.params.get("preview_generation_epoch") == 3
    assert task2.status == TaskStatus.CANCELLED


@pytest.mark.asyncio
async def test_fast_mode_invariants(db_session, monkeypatch):
    """Проверка выполнения инвариантов и метаданных в режиме fast_mode."""
    monkeypatch.setitem(get_config().config_dict.setdefault("app", {}), "mock_mode", True)
    
    dispatcher = AsyncMock(spec=EventDispatcher)
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = db_session
    
    executor = PipelineExecutor(dispatcher, session_factory=mock_session_factory)
    
    img_path = "data/assets/test_flux.png"
    mask_path = "data/assets/dummy_mask.png"
    
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=GenerationRequest(
            project_id=uuid.uuid4(),
            prompt="relight warm",
            image_path=img_path,
            mask_path=mask_path,
            fast_mode=True
        ),
        trace_id="test-p2-fastmode-trace"
    )
    
    task.result = {
        "variants": [],
        "image_url": None,
        "metadata": {
            "enforcement": {
                "p0_mask_merge_used": True,
                "p0_shadow_pass_executed": True,
                "p0_frequency_blend_used": True
            }
        }
    }
    
    from core.database.models import Project as DBProject, Task as DBTask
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
    assert task.result["metadata"].get("fast_mode_preview") is True
    assert "scene_graph" in task.result["metadata"]
