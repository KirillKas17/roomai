import uuid
from datetime import datetime
import asyncio

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.dto.models import AssetDTO, AssetType, VersionDTO
from core.database.models import Version as DBVersion
from core.logging.logger import get_logger

logger = get_logger()
_sqlite_version_lock = asyncio.Lock()


class VersionRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def _to_dto(self, row: DBVersion) -> VersionDTO:
        artifacts_raw = row.artifacts or []
        artifacts = [
            AssetDTO(**a) if isinstance(a, dict) else a for a in artifacts_raw
        ]
        parent = str(row.parent_id) if row.parent_id else None
        scene_state = getattr(row, "scene_state", None) or {}
        return VersionDTO(
            id=str(row.id),
            project_id=str(row.project_id),
            parent_id=parent,
            version_number=row.version_number,
            name=row.name,
            config_snapshot=row.config_snapshot or {},
            artifacts=artifacts,
            scene_state=scene_state,
            thumbnail_url=row.thumbnail_url,
            created_at=row.created_at,
        )

    async def _next_version_number(self, project_id: str) -> int:
        from core.database.models import Project as DBProject
        await self.session.execute(
            select(DBProject).where(DBProject.id == str(project_id)).with_for_update()
        )
        result = await self.session.execute(
            select(func.max(DBVersion.version_number)).where(
                DBVersion.project_id == project_id
            )
        )
        current = result.scalar()
        return (current or 0) + 1

    async def create(
        self,
        project_id: uuid.UUID,
        task_id: uuid.UUID,
        name: str,
        config_snapshot: dict,
        artifacts: list[dict],
        parent_id: uuid.UUID | None = None,
        thumbnail_url: str | None = None,
        version_number: int | None = None,
        scene_state: dict | None = None,
    ) -> VersionDTO:
        # Check if version for this task already exists to prevent duplicates on pipeline retry
        stmt = select(DBVersion).where(DBVersion.task_id == str(task_id))
        res = await self.session.execute(stmt)
        existing_version = res.scalars().first()
        if existing_version:
            logger.info(f"[Idempotency] Version already exists for task {task_id}, returning existing version {existing_version.id}")
            return self._to_dto(existing_version)

        version_id = uuid.uuid4()
        if version_number is None:
            version_number = await self._next_version_number(str(project_id))
        row = DBVersion(
            id=str(version_id),
            project_id=str(project_id),
            task_id=str(task_id),
            parent_id=str(parent_id) if parent_id else None,
            version_number=version_number,
            name=name,
            config_snapshot=config_snapshot,
            artifacts=artifacts,
            scene_state=scene_state or {},
            thumbnail_url=thumbnail_url,
            created_at=datetime.utcnow(),
        )
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        return self._to_dto(row)

    async def get(self, version_id: str) -> VersionDTO | None:
        result = await self.session.execute(
            select(DBVersion).where(DBVersion.id == version_id)
        )
        row = result.scalars().first()
        return self._to_dto(row) if row else None

    async def list_by_project(self, project_id: str) -> list[VersionDTO]:
        result = await self.session.execute(
            select(DBVersion)
            .where(DBVersion.project_id == project_id)
            .order_by(DBVersion.version_number.desc())
        )
        return [self._to_dto(r) for r in result.scalars().all()]

    async def get_lineage(self, version_id: str) -> list[VersionDTO]:
        lineage: list[VersionDTO] = []
        current_id: str | None = version_id
        seen: set[str] = set()
        while current_id and current_id not in seen:
            seen.add(current_id)
            version = await self.get(current_id)
            if not version:
                break
            lineage.append(version)
            current_id = str(version.parent_id) if version.parent_id else None
        return lineage
