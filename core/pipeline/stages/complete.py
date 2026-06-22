import time
from datetime import datetime
import numpy as np

from api.dto.models import PipelineStage, TaskDTO
from core.pipeline.context import PipelineContext
from core.pipeline.stages.base import BaseStageHandler
from core.logging.logger import get_logger
from providers.vision.object_detection.yolo_provider import YOLOProvider

logger = get_logger()

class CompleteStage(BaseStageHandler):
    stage = PipelineStage.COMPLETE

    async def run(self, ctx: PipelineContext, task: TaskDTO) -> None:
        """
        Final stage: Performs post-generation scene analysis and builds shopping recommendations (RPIL).
        Separating this from GenerationStage ensures that generation success isn't blocked by auxiliary AI tasks.
        """
        task.updated_at = datetime.utcnow()
        task_id = str(task.id)

        # 1. Get the final generated image
        final_image_url = task.result.get("image_url")
        if not final_image_url:
            logger.warning(f"[CompleteStage] No image_url found in task {task_id}. Skipping analysis.")
            return

        local_image_path = ctx.asset_manager.get_local_path(final_image_url)

        # 2. Scene Analysis (YOLO + Scene Graph)
        try:
            logger.info(f"[CompleteStage] Starting post-generation scene analysis for task {task_id}")

            yolo = YOLOProvider.get_instance()
            await yolo.detect(local_image_path) # Warmup/Detect

            from core.scene_analysis.scene_graph import SceneGraphBuilder
            builder = SceneGraphBuilder()
            scene_graph_obj = await builder.build(
                local_image_path, task.payload.parent_version_id
            )

            from core.scene_analysis.scene_object_registry import SceneObjectRegistry
            registry = SceneObjectRegistry()

            # Load existing registry from parent version
            existing_registry_data = []
            if task.payload.parent_version_id:
                try:
                    from core.database.version_repository import VersionRepository
                    async with ctx.session_factory() as db_session:
                        repo = VersionRepository(db_session)
                        parent_ver = await repo.get(str(task.payload.parent_version_id))
                        if parent_ver and parent_ver.scene_state:
                            existing_registry_data = parent_ver.scene_state.get("registry", [])
                except Exception as e:
                    logger.error(f"Failed to load parent registry: {e}")

            detected_dicts = [o.model_dump() for o in scene_graph_obj.objects]

            # Match objects to maintain stable UUIDs
            epoch_val = task.result.get("metadata", {}).get("preview_generation_epoch", 0)
            matched_registry = registry.match_objects(
                detected_objects=detected_dicts,
                existing_registry=existing_registry_data,
                parent_version_id=str(task.payload.parent_version_id) if task.payload.parent_version_id else None,
                current_epoch=epoch_val
            )

            scene_graph_obj.metadata["registry"] = [o.model_dump() for o in matched_registry]

            # Assign matched UUIDs to graph objects
            for obj in scene_graph_obj.objects:
                for reg_obj in matched_registry:
                    if (obj.label.lower() == reg_obj.label.lower() and
                        np.allclose(obj.bbox, reg_obj.bbox, atol=0.05)):
                        obj.object_id = reg_obj.object_uuid
                        break

            from core.scene_analysis.scene_graph_validator import SceneGraphConsistencyValidator
            graph_dict = scene_graph_obj.model_dump()
            repaired_dict, _ = SceneGraphConsistencyValidator().validate_and_repair(graph_dict)
            task.result["metadata"]["scene_graph"] = repaired_dict

        except Exception as e:
            logger.error(f"[CompleteStage] Scene analysis failed: {e}")
            task.result["metadata"]["scene_graph_error"] = str(e)

        # 3. Product Discovery (RPIL)
        try:
            from core.product_intelligence.manager import ProductIntelligenceService
            rpil_service = ProductIntelligenceService.get_instance()

            if not rpil_service.is_loaded:
                await rpil_service.load()

            async with ctx.session_factory() as rpil_db_session:
                scene_graph_data = task.result["metadata"].get("scene_graph")
                if scene_graph_data:
                    compose_result = await rpil_service.compose_room(
                        scene_graph=scene_graph_data,
                        session=rpil_db_session,
                        budget_preset=task.payload.preset or "balanced",
                        ranking_mode="ux",
                        session_id=task.trace_id
                    )

                    task.result["metadata"]["product_discovery"] = {
                        "enabled": True,
                        "shopping_list": compose_result,
                        "revenue_stats": {
                            "sponsored_injected": len([i for i in compose_result.get("items", []) if i.get("is_sponsored")]),
                            "estimated_value": compose_result.get("room_total_price", 0)
                        }
                    }
                    logger.info(f"[CompleteStage] RPIL completed for task {task_id}")
                else:
                    task.result["metadata"]["product_discovery"] = {"enabled": False, "reason": "no scene graph"}
        except Exception as rpil_err:
            logger.error(f"[CompleteStage] RPIL failed: {rpil_err}")
            task.result["metadata"]["product_discovery"] = {"enabled": False, "error": str(rpil_err)}
