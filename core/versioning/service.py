import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.dto.models import AssetDTO, TaskDTO, VersionDTO
from core.database.version_repository import VersionRepository
from core.logging.logger import get_logger

logger = get_logger()


class VersionManager:
    """Персистентное версионирование через SQLite."""

    def __init__(self, session: AsyncSession):
        self.repo = VersionRepository(session)

    async def create_version(
        self,
        project_id: str,
        task: TaskDTO,
        parent_id: str | None = None,
        artifacts: list[AssetDTO] | None = None,
    ) -> VersionDTO:
        is_sqlite = False
        try:
            bind = self.repo.session.get_bind()
            is_sqlite = (bind.dialect.name == "sqlite")
        except Exception:
            pass

        if is_sqlite:
            from core.database.version_repository import _sqlite_version_lock
            async with _sqlite_version_lock:
                return await self._create_version_impl(project_id, task, parent_id, artifacts)
        else:
            return await self._create_version_impl(project_id, task, parent_id, artifacts)

    async def _create_version_impl(
        self,
        project_id: str,
        task: TaskDTO,
        parent_id: str | None = None,
        artifacts: list[AssetDTO] | None = None,
    ) -> VersionDTO:
        intent = task.payload.intent or "edit"
        scene = task.result.get("metadata", {}).get("scene_analysis", {}) if task.result else {}
        style = task.payload.style or scene.get("style")
        version_number = await self.repo._next_version_number(str(project_id))
        name_parts = [f"v{version_number}", intent]
        if style:
            name_parts.append(style)
        name = " · ".join(name_parts)

        artifact_payloads = [
            a.model_dump(mode="json") for a in (artifacts or [])
        ]
        thumbnail = task.result.get("image_url") if task.result else None

        # Extract scene state for persistence and validate integrity
        meta = task.result.get("metadata", {}) if task.result else {}
        scene_state = meta.get("scene_graph") or meta.get("intelligence", {}).get("scene_graph") or {}

        from core.scene_analysis.scene_graph_validator import SceneGraphConsistencyValidator
        scene_state, _ = SceneGraphConsistencyValidator().validate_and_repair(scene_state)

        version = await self.repo.create(
            project_id=project_id,
            task_id=task.id,
            name=name,
            config_snapshot=task.payload.model_dump(mode="json"),
            artifacts=artifact_payloads,
            parent_id=parent_id,
            thumbnail_url=thumbnail,
            version_number=version_number,
            scene_state=scene_state,
        )
        logger.info(
            f"Version {version.id} (#{version.version_number}) for project {project_id}, parent={parent_id}"
        )
        return version

    async def get_version(self, version_id: str) -> VersionDTO | None:
        return await self.repo.get(str(version_id))

    async def list_project_versions(self, project_id: str) -> list[VersionDTO]:
        return await self.repo.list_by_project(str(project_id))

    async def get_lineage(self, version_id: str) -> list[VersionDTO]:
        return await self.repo.get_lineage(str(version_id))
