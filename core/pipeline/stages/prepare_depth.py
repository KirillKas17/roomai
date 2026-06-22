import os

from api.dto.models import PipelineStage, TaskDTO
from core.generation.runtime_cache import RuntimeCache
from core.pipeline.context import PipelineContext
from core.pipeline.stages.base import BaseStageHandler
from core.providers.registry import ProviderType


class PrepareDepthStage(BaseStageHandler):
    stage = PipelineStage.PREPARE_DEPTH

    async def run(self, ctx: PipelineContext, task: TaskDTO) -> None:
        if not task.payload.image_path:
            return

        cache = RuntimeCache.get_instance()
        cached_depth = cache.get_inference(task.payload.image_path, "depth_map")
        if cached_depth:
            local_depth = ctx.asset_manager.get_local_path(cached_depth)
            if os.path.exists(local_depth):
                task.result["metadata"]["depth_map"] = ctx.asset_manager.get_public_url(
                    local_depth
                )
                return

        from core.router.intent_router import IntentRouter

        if task.payload.intent:
            config = IntentRouter.route(task.payload.intent)
            if config.preserve_geometry:
                task.payload.preserve_geometry = True

        if task.payload.preserve_geometry and task.payload.image_path:
            depth_provider = ctx.registry.get(ProviderType.VISION, "depth")
            depth_path = await depth_provider.estimate_depth(task.payload.image_path)
            public = ctx.asset_manager.get_public_url(depth_path)
            task.result["metadata"]["depth_map"] = public
            cache.set_inference(task.payload.image_path, "depth_map", public)
