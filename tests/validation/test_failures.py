import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from api.dto.models import GenerationRequest, TaskDTO, TaskType
from core.pipeline.stages.generation_stage import GenerationStage


@pytest.mark.asyncio
async def test_failure_recovery_resolution_downgrade():
    """GenerationStage снижает resolution при первой ошибке."""
    stage = GenerationStage()
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        type=TaskType.GENERATE,
        trace_id="test-recovery",
        payload=GenerationRequest(
            project_id=uuid.uuid4(),
            intent="full_redesign",
            image_path="uploads/room.jpg",
            params={"resolution": 512},
        ),
    )
    task.result = {
        "metadata": {"enhanced_prompt": "modern room", "mask_path": None},
        "variants": [],
    }

    mock_method = AsyncMock(side_effect=[
        Exception("CUDA OOM"), "data/assets/out.png",
        Exception("CUDA OOM"), "data/assets/out.png"
    ])
    ctx = MagicMock()
    ctx.config.get = lambda key, default=None: {
        "generation.provider": "diffusers",
        "generation.default_model": "runwayml/stable-diffusion-v1-5",
        "generation.inpaint_model": "runwayml/stable-diffusion-inpainting",
        "generation.allow_local_generation": True,
        "app.mock_mode": True,
    }.get(key, default)
    ctx.registry.get.return_value = MagicMock()
    ctx.asset_manager.get_public_url.return_value = "/data/assets/out.png"
    ctx.dispatcher.dispatch = AsyncMock()

    from core.database.repository import TaskRepository
    with patch.object(stage, "_resolve_provider", return_value=(MagicMock(), "diffusers", {}, False)):
        with patch.object(stage, "_run_variant", mock_method):
            with patch.object(TaskRepository, "update", new_callable=AsyncMock):
                await stage.run(ctx, task)

    assert mock_method.call_count == 4
    retry_kwargs = mock_method.call_args_list[1].args[6]
    assert retry_kwargs.get("resolution") == 384
    assert task.result["image_url"] == "/data/assets/out.png"
