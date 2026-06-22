import os
import uuid
import pytest
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from api.dto.models import GenerationRequest, TaskDTO, TaskType
from core.exceptions.base import GeometryValidationException
from core.pipeline.stages.generation_stage import GenerationStage
from core.pipeline.context import PipelineContext
from core.providers.registry import ProviderRegistry, ProviderType
from core.config.manager import ConfigManager


@pytest.fixture
def mock_app():
    from main import create_app
    app = create_app()
    return app


@pytest.mark.asyncio
async def test_geometry_validation_middleware_prod(mock_app, db_session):
    # Set production environment mock
    config = ConfigManager.get_instance()
    orig_env = config.env
    config.env = "prod"
    os.environ["ENV"] = "prod"
    os.environ["APP_ENV"] = "prod"

    with TestClient(mock_app) as client:
        # Request without geometry: must be rejected with 400
        payload_no_geo = {
            "project_id": str(uuid.uuid4()),
            "intent": "full_redesign",
            "prompt": "redesign this room",
            "params": {}
        }
        
        response = client.post("/api/v1/tasks/", json=payload_no_geo)
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "geometry_validation_error"
        assert "GeometryValidationException" in data["error"]["message"]

        payload_with_mask = {
            "project_id": str(uuid.uuid4()),
            "intent": "replace_object",
            "prompt": "replace the sofa",
            "mask_path": "assets/mask.png",
            "params": {"depth": "auto"}
        }
        
        # We expect this request to not be blocked by GeometryValidationMiddleware
        response_with_mask = client.post("/api/v1/tasks/", json=payload_with_mask)
        assert response_with_mask.status_code != 400  # Passed geometry middleware

    # Cleanup env
    config.env = orig_env
    os.environ["ENV"] = orig_env
    os.environ["APP_ENV"] = orig_env


@pytest.mark.asyncio
async def test_generation_stage_geometry_rejection():
    # Test that GenerationStage._resolve_provider rejects requests without geometry signals
    stage = GenerationStage()
    
    ctx = MagicMock(spec=PipelineContext)
    ctx.config = ConfigManager.get_instance()
    ctx.config.config["app"]["mock_mode"] = False
    
    # Set env to prod to trigger strict production logic
    orig_env = ctx.config.env
    ctx.config.env = "prod"
    os.environ["ENV"] = "prod"
    os.environ["APP_ENV"] = "prod"
    
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        type=TaskType.GENERATE,
        trace_id=str(uuid.uuid4()),
        payload=GenerationRequest(
            project_id=uuid.uuid4(),
            intent="full_redesign",
            prompt="redesign this room",
            params={}
        ),
        result={"variants": [], "image_url": None, "metadata": {}}
    )
    
    # Run _resolve_provider and assert it raises GeometryValidationException
    with pytest.raises(GeometryValidationException) as exc_info:
        stage._resolve_provider(
            ctx=ctx,
            task=task,
            action={},
            preserve=True,
            step_mask_path=None,
            fast_mode=False
        )
    assert "Production request must contain" in str(exc_info.value)
    
    # Restore env
    ctx.config.env = orig_env
    os.environ["ENV"] = orig_env
    os.environ["APP_ENV"] = orig_env


@pytest.mark.asyncio
async def test_cost_and_latency_guards():
    # Test that GenerationStage._resolve_provider applies cost and latency guards in production
    stage = GenerationStage()
    
    ctx = MagicMock(spec=PipelineContext)
    ctx.config = ConfigManager.get_instance()
    ctx.config.config["app"]["mock_mode"] = False
    
    # Setup Provider Registry Mock
    registry = ProviderRegistry.get_instance()
    mock_fal_provider = MagicMock()
    registry.register(ProviderType.GENERATION, "fal_ai", mock_fal_provider, is_default=True)
    ctx.registry = registry
    
    # Set env to prod
    orig_env = ctx.config.env
    ctx.config.env = "prod"
    os.environ["ENV"] = "prod"
    os.environ["APP_ENV"] = "prod"
    
    # Case 1: Final generation with mask AND depth (Flux would exceed cost limit $0.02 and latency SLA 8s)
    # Expected result: Downgrade to SDXL ControlNet Depth with robust normalization (model_id: fal-ai/controlnet/sdxl/depth)
    task_mask_depth = TaskDTO(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        type=TaskType.GENERATE,
        trace_id=str(uuid.uuid4()),
        payload=GenerationRequest(
            project_id=uuid.uuid4(),
            intent="replace_object",
            prompt="replace the sofa",
            mask_path="assets/mask.png",
            params={}
        ),
        result={"variants": [], "image_url": None, "metadata": {"depth_map": "assets/depth.png"}}
    )
    
    # Mock asset manager for local path retrieval
    ctx.asset_manager = MagicMock()
    ctx.asset_manager.get_local_path.return_value = "tests/test_assets/dummy_depth.png"
    
    # Ensure local path file exists
    os.makedirs("tests/test_assets", exist_ok=True)
    
    # Write a dummy image to pass PIL open
    from PIL import Image
    import numpy as np
    dummy_img = Image.fromarray(np.zeros((100, 100), dtype=np.uint8))
    dummy_img.save("tests/test_assets/dummy_depth.png")
    
    provider, name, extra_kwargs, use_txt2img = stage._resolve_provider(
        ctx=ctx,
        task=task_mask_depth,
        action={},
        preserve=False,
        step_mask_path="assets/mask.png",
        fast_mode=False
    )
    
    assert name == "fal_ai"
    assert extra_kwargs["model_id"] == "fal-ai/controlnet/sdxl/depth"
    assert "norm_" in extra_kwargs["control_image_path"]  # Robust normalizer was applied!
    assert extra_kwargs["controlnet_scale"] == 0.95
    assert extra_kwargs["cfg"] == 5.0
    assert use_txt2img is False
    
    # Restore env
    ctx.config.env = orig_env
    os.environ["ENV"] = orig_env
    os.environ["APP_ENV"] = orig_env
    
    # Clean files
    if os.path.exists("tests/test_assets/dummy_depth.png"):
        os.remove("tests/test_assets/dummy_depth.png")
    norm_path = "tests/test_assets/norm_dummy_depth.png"
    if os.path.exists(norm_path):
        os.remove(norm_path)


@pytest.mark.asyncio
async def test_observability_telemetry():
    from core.pipeline.routing.observability import LiveTelemetryTracker
    tracker = LiveTelemetryTracker.get_instance()
    task_id = str(uuid.uuid4())
    
    tracker.track_step(task_id, "sam2", "fal_ai", 0.75, 0.0007)
    tracker.track_step(task_id, "generation", "fal_ai", 3.2, 0.0050)
    
    summary = tracker.get_task_summary(task_id)
    assert summary["total_cost"] == 0.0057
    assert summary["total_latency"] == 3.95
    assert len(summary["steps"]) == 2


@pytest.mark.asyncio
async def test_policy_simulator():
    from core.pipeline.routing.simulator import PolicySimulator
    is_compliant, report, reason = PolicySimulator.simulate_pipeline(
        intent="replace_object",
        has_mask=True,
        has_depth=True,
        fast_mode=False
    )
    assert is_compliant is True
    assert report["estimated_total_cost_usd"] > 0.005
    assert report["is_compliant"] is True


@pytest.mark.asyncio
async def test_scheduler_backpressure():
    from core.pipeline.routing.scheduler import BackpressureScheduler
    scheduler = BackpressureScheduler(max_concurrent=2, rate_limit_per_min=5)
    scheduler.active_jobs = 0
    scheduler.request_timestamps = []
    
    ok1, msg1 = scheduler.acquire_execution_slot()
    ok2, msg2 = scheduler.acquire_execution_slot()
    ok3, msg3 = scheduler.acquire_execution_slot()
    
    assert ok1 is True
    assert ok2 is True
    assert ok3 is False  # Concurrency limit reached
    assert "Concurrency limit" in msg3
    
    scheduler.release_execution_slot()
    ok4, msg4 = scheduler.acquire_execution_slot()
    assert ok4 is True


@pytest.mark.asyncio
async def test_contract_evolution():
    from core.pipeline.routing.contracts import RequestSchemaV1, ContractCompatibilityLayer
    payload_v1 = RequestSchemaV1(
        project_id=uuid.uuid4(),
        intent="replace_object",
        prompt="redesign bedroom",
        image_path="uploads/room.jpg",
        mask_path="masks/mask.png",
        params={"depth": "auto"}
    )
    
    payload_v2 = ContractCompatibilityLayer.migrate_v1_to_v2(payload_v1)
    assert payload_v2.aspect_ratio == "1:1"
    assert payload_v2.intent == "replace_object"
    assert len(payload_v2.lora_weights) == 0
