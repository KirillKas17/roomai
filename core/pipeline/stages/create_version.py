from api.dto.models import AssetDTO, PipelineStage, TaskDTO
from core.events.dispatcher import BaseEvent, EventType
from core.pipeline.context import PipelineContext
from core.pipeline.stages.base import BaseStageHandler
from core.storage.artifact_registry import ArtifactRegistry
from core.versioning.service import VersionManager


class CreateVersionStage(BaseStageHandler):
    stage = PipelineStage.CREATE_VERSION

    async def run(self, ctx: PipelineContext, task: TaskDTO) -> None:
        artifact_registry = ArtifactRegistry.get_instance()
        artifacts = [
            AssetDTO(**a) if isinstance(a, dict) else a
            for a in task.result.get("assets", [])
        ]

        async with ctx.session_factory() as session:
            version_manager = VersionManager(session)
            version = await version_manager.create_version(
                task.project_id,
                task,
                parent_id=task.payload.parent_version_id,
                artifacts=artifacts,
            )

        task.result["version_id"] = str(version.id)
        task.result["version_number"] = version.version_number
        task.result["version_name"] = version.name

        await ctx.dispatcher.dispatch(
            BaseEvent(
                event_type=EventType.VERSION_CREATED,
                payload={
                    "task_id": str(task.id),
                    "version_id": str(version.id),
                    "version_number": version.version_number,
                    "parent_id": str(task.payload.parent_version_id)
                    if task.payload.parent_version_id
                    else None,
                },
                trace_id=task.trace_id,
            )
        )
