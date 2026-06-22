import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.dto.models import VersionDTO
from core.database.session import get_db
from core.versioning.service import VersionManager
from api.dependencies import get_current_user
from core.database.models import Project as DBProject
from sqlalchemy import select

router = APIRouter(tags=["Versions"])


@router.get("/project/{project_id}", response_model=list[VersionDTO])
async def get_project_versions(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
) -> list[VersionDTO]:
    # 1. Verify Project IDOR
    proj_check = await db.execute(
        select(DBProject.id).where(DBProject.id == project_id).where(DBProject.user_id == user_id)
    )
    if not proj_check.scalars().first():
        raise HTTPException(status_code=404, detail="Project not found")

    manager = VersionManager(db)
    return await manager.list_project_versions(uuid.UUID(project_id))


@router.get("/detail/{version_id}", response_model=VersionDTO)
async def get_version(
    version_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
) -> VersionDTO:
    manager = VersionManager(db)
    version = await manager.get_version(uuid.UUID(version_id))
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")

    # 2. Verify Version IDOR via Project
    proj_check = await db.execute(
        select(DBProject.id).where(DBProject.id == version.project_id).where(DBProject.user_id == user_id)
    )
    if not proj_check.scalars().first():
        raise HTTPException(status_code=403, detail="Forbidden")

    return version


@router.get("/detail/{version_id}/lineage", response_model=list[VersionDTO])
async def get_version_lineage(
    version_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
) -> list[VersionDTO]:
    manager = VersionManager(db)
    version = await manager.get_version(uuid.UUID(version_id))
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")

    # Verify IDOR
    proj_check = await db.execute(
        select(DBProject.id).where(DBProject.id == version.project_id).where(DBProject.user_id == user_id)
    )
    if not proj_check.scalars().first():
        raise HTTPException(status_code=403, detail="Forbidden")

    lineage = await manager.get_lineage(uuid.UUID(version_id))
    return lineage

