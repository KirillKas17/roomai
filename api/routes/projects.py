from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from typing import List, Optional
import uuid
import os
import shutil

from api.analytics.tracker import track
from core.database.session import get_db
from core.database.models import Project as DBProject, Asset as DBAsset, Task as DBTask, EditingSessionDB, CheckpointDB
from api.dto.models import ProjectDTO, ProjectCreateDTO
from core.config.loader import get_config
from api.dependencies import get_current_user
from core.storage.asset_manager import AssetManager
from core.logging.logger import get_logger

router = APIRouter(tags=["Projects"])
logger = get_logger()

@router.post("/", response_model=ProjectDTO)
async def create_project(
    payload: ProjectCreateDTO,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    project_id = str(uuid.uuid4())
    db_project = DBProject(
        id=project_id,
        user_id=user_id,
        name=payload.name,
        description=payload.description
    )
    db.add(db_project)
    await db.commit()
    await db.refresh(db_project)

    return ProjectDTO(
        id=db_project.id,
        user_id=db_project.user_id,
        name=db_project.name,
        description=db_project.description,
        created_at=db_project.created_at
    )

@router.get("/", response_model=List[ProjectDTO])
async def list_projects(
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    result = await db.execute(
        select(DBProject)
        .where(DBProject.user_id == user_id)
        .order_by(DBProject.created_at.desc())
    )
    projects = result.scalars().all()
    return [
        ProjectDTO(
            id=p.id,
            user_id=p.user_id,
            name=p.name,
            description=p.description,
            created_at=p.created_at
        ) for p in projects
    ]

@router.get("/{project_id}", response_model=ProjectDTO)
async def get_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    result = await db.execute(
        select(DBProject)
        .where(DBProject.id == project_id)
        .where(DBProject.user_id == user_id)
    )
    project = result.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    return ProjectDTO(
        id=project.id,
        user_id=project.user_id,
        name=project.name,
        description=project.description,
        created_at=project.created_at
    )

@router.delete("/{project_id}")
async def delete_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    result = await db.execute(
        select(DBProject)
        .where(DBProject.id == project_id)
        .where(DBProject.user_id == user_id)
    )
    project = result.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # 1. Fetch and delete all physical assets related to the project
    stmt = select(DBAsset.path).join(DBTask).where(DBTask.project_id == project_id)
    res = await db.execute(stmt)
    asset_paths = res.scalars().all()

    asset_mgr = AssetManager.get_instance()
    for path in asset_paths:
        try:
            await asset_mgr.delete_asset(path)
        except Exception as e:
            logger.error(f"Failed to delete physical asset {path}: {e}")

    # 2. Delete local project folder if exists
    project_dir = os.path.join(asset_mgr.storage_root, "projects", project_id)
    if os.path.exists(project_dir):
        try:
            shutil.rmtree(project_dir)
        except Exception as e:
            logger.error(f"Failed to delete local project dir {project_dir}: {e}")

    # 3. Clean up checkpoints for project tasks
    stmt_tasks = select(DBTask.id).where(DBTask.project_id == project_id)
    res_tasks = await db.execute(stmt_tasks)
    task_ids = res_tasks.scalars().all()
    if task_ids:
        await db.execute(delete(CheckpointDB).where(CheckpointDB.task_id.in_(task_ids)))

    # 4. Clean up editing sessions for project
    await db.execute(delete(EditingSessionDB).where(EditingSessionDB.project_id == project_id))

    # 5. Delete the project (will cascade to tasks, versions, assets)
    await db.delete(project)
    await db.commit()
    return {"status": "deleted"}
