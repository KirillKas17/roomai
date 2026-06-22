from api.dto.models import AssetType, PipelineStage, TaskDTO
from core.pipeline.context import PipelineContext
from core.pipeline.stages.base import BaseStageHandler
from core.storage.artifact_registry import ArtifactRegistry


class SaveResultsStage(BaseStageHandler):
    stage = PipelineStage.SAVE_RESULTS

    async def run(self, ctx: PipelineContext, task: TaskDTO) -> None:
        registry = ArtifactRegistry.get_instance()
        task.result.setdefault("assets", [])

        if task.payload.image_path:
            asset = await registry.register_artifact(
                task.id, AssetType.IMAGE, task.payload.image_path, {"role": "source"}
            )
            task.result["assets"].append(asset.model_dump(mode="json"))

        mask_path = task.result["metadata"].get("mask_path")
        if mask_path:
            asset = await registry.register_artifact(
                task.id, AssetType.MASK, mask_path, {"role": "edit_mask"}
            )
            task.result["assets"].append(asset.model_dump(mode="json"))

        for url in task.result.get("variants", []):
            asset = await registry.register_artifact(
                task.id,
                AssetType.RESULT,
                url,
                task.result.get("metadata", {}).get("generation"),
            )
            task.result["assets"].append(asset.model_dump(mode="json"))
