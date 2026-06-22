import io
import os
import uuid
import base64
import json
import asyncio
import time
from datetime import datetime
from typing import List, Dict, Any, Optional
from PIL import Image
import numpy as np

from fastapi import APIRouter, Depends, HTTPException, Body, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sse_starlette.sse import EventSourceResponse

from api.analytics.tracker import track
from core.database.session import get_db
from core.generation.session_manager import EditingSessionManager, EditingSession
from core.generation.operations import deserialize_operation
from core.providers.registry import ProviderRegistry, ProviderType
from core.storage.asset_manager import AssetManager
from core.database.repositories.session_repository import SessionRepository
from core.events.dispatcher import register_task_session
from api.routes.tasks import sse_event_buffer
from core.logging.logger import get_logger
from api.dependencies import get_current_user
from core.database.models import Project

router = APIRouter(tags=["Editing Sessions"])
session_manager = EditingSessionManager.get_instance()
asset_manager = AssetManager.get_instance()
logger = get_logger()

class CreateSessionRequest(BaseModel):
    project_id: uuid.UUID

class AddOperationRequest(BaseModel):
    type: str
    targets: List[str] = []
    params: Dict[str, Any] = {}
    scene_revision_id: int | None = None
    scene_state_hash: str | None = None

class ClickCoordinate(BaseModel):
    x: int
    y: int
    label: int = 1  # 1 foreground, 0 background

class RegisterClickRequest(BaseModel):
    image_path: str
    clicks: List[ClickCoordinate]
    scene_revision_id: int | None = None
    scene_state_hash: str | None = None

class SelectObjectRequest(BaseModel):
    object_id: Optional[str] = None
    click_x: Optional[int] = None
    click_y: Optional[int] = None
    scene_state_hash: Optional[str] = None
    scene_revision_id: Optional[int] = None

class CommandRequest(BaseModel):
    command_id: Optional[str] = None
    command_type: str
    payload: Dict[str, Any] = Field(default_factory=dict)
    scene_state_hash: Optional[str] = None
    scene_revision_id: Optional[int] = None


async def get_session_helper(session_id: uuid.UUID, db: AsyncSession, user_id: str) -> EditingSession:
    """
    Вспомогательная функция для получения сессии из базы данных с проверкой владельца.
    """
    repo = SessionRepository(db)
    session = await repo.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Editing session not found")

    from sqlalchemy import select
    res = await db.execute(select(Project.user_id).where(Project.id == str(session.project_id)))
    project_user_id = res.scalar()

    if project_user_id and project_user_id != user_id:
        logger.warning(f"IDOR Attempt: User {user_id} tried to access session {session_id} belonging to {project_user_id}")
        raise HTTPException(status_code=403, detail="Forbidden: You do not own this session")

    return session


async def update_session_helper(session: EditingSession, db: AsyncSession, expected_hash: str | None = None) -> None:
    """
    Вспомогательная функция для сохранения сессии в базу данных.
    """
    repo = SessionRepository(db)
    await repo.update(session, expected_state_hash=expected_hash)


@router.post("/", response_model=EditingSession)
async def create_session(
    payload: CreateSessionRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    from sqlalchemy import select
    res = await db.execute(select(Project).where(Project.id == str(payload.project_id)))
    project = res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project {payload.project_id} not found")

    if project.user_id and project.user_id != user_id:
         raise HTTPException(status_code=403, detail="Forbidden: You do not own this project")

    session = await session_manager.create_session(payload.project_id)

    await track(
        event_type="room_edited",
        event_category="project",
        session_id=str(payload.project_id),
        db=db,
        payload={"session_id": str(session.session_id), "project_id": str(payload.project_id)}
    )
    return session


@router.get("/{session_id}", response_model=EditingSession)
async def get_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    return await get_session_helper(session_id, db, user_id)


@router.delete("/{session_id}")
async def delete_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    session = await get_session_helper(session_id, db, user_id)

    repo = SessionRepository(db)
    await repo.delete(session_id)
    session_manager._purge_session_files(session)
    await track(
        event_type="room_updated",
        event_category="project",
        session_id=str(session.project_id),
        db=db,
        payload={"session_id": str(session_id), "project_id": str(session.project_id), "action": "session_deleted"}
    )
    return {"status": "session_deleted"}


@router.post("/{session_id}/click")
async def register_click(
    session_id: uuid.UUID,
    payload: RegisterClickRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    session = await get_session_helper(session_id, db, user_id)

    if payload.scene_state_hash is not None and payload.scene_state_hash != session.scene_state_hash:
        raise HTTPException(
            status_code=409,
            detail=f"Stale scene state hash. Client has '{payload.scene_state_hash}', but session is at '{session.scene_state_hash}'."
        )

    if payload.scene_revision_id is not None and payload.scene_revision_id < session.scene_revision_id:
        raise HTTPException(
            status_code=409,
            detail=f"Stale scene revision. Client has {payload.scene_revision_id}, but session is at {session.scene_revision_id}."
        )

    registry = ProviderRegistry.get_instance()
    sam = registry.get(ProviderType.VISION, "sam")
    if not sam:
        raise HTTPException(status_code=500, detail="SAM provider not registered")

    local_img_path = asset_manager.get_local_path(payload.image_path)
    if not os.path.exists(local_img_path):
        raise HTTPException(status_code=404, detail=f"Image not found: {payload.image_path}")

    # Combine previous clicks with new ones for incremental selection
    all_clicks = session.recent_clicks + [p.model_dump() for p in payload.clicks]
    formatted_points = all_clicks

    try:
        mask_path = await sam.click_segmentation(local_img_path, formatted_points)

        session.temporary_masks.append(mask_path)
        session.recent_clicks = all_clicks
        session.scene_revision_id += 1
        session.scene_state_hash = session.generate_scene_hash()
        session.generation_epoch += 1
        session.invalidate_cache()
        session.touch()

        # Создаем preview оверлей асинхронно
        preview_url = ""
        try:
            def render_and_save_overlay(local_img_path: str, mask_path: str):
                with Image.open(local_img_path).convert("RGBA") as img:
                    with Image.open(mask_path).convert("L") as mask:
                        overlay = Image.new("RGBA", img.size, (0, 120, 255, 100))
                        highlighted = Image.composite(overlay, Image.new("RGBA", img.size, (0, 0, 0, 0)), mask)
                        combined = Image.alpha_composite(img, highlighted)

                        # Save to session temporary previews
                        preview_filename = f"preview_{uuid.uuid4().hex[:8]}.jpg"
                        preview_path = os.path.join(os.path.dirname(mask_path), preview_filename)
                        combined.convert("RGB").save(preview_path, format="JPEG", quality=85)
                        return preview_path

            saved_preview_path = await asyncio.to_thread(render_and_save_overlay, local_img_path, mask_path)
            session.preview_assets.append(saved_preview_path)
            preview_url = asset_manager.get_public_url(saved_preview_path)
        except Exception as e:
            get_logger().error(f"Failed to generate preview in session click: {e}")

        await update_session_helper(session, db)

        from core.vision.contours import extract_smooth_svg_path
        svg_path = extract_smooth_svg_path(mask_path)

        return {
            "mask_path": asset_manager.get_public_url(mask_path),
            "preview_url": preview_url,
            "svg_path": svg_path,
            "session": session
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{session_id}/select-object", response_model=EditingSession)
async def select_object(
    session_id: uuid.UUID,
    payload: SelectObjectRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    session = await get_session_helper(session_id, db, user_id)

    if payload.scene_state_hash is not None and payload.scene_state_hash != session.scene_state_hash:
        raise HTTPException(
            status_code=409,
            detail=f"Stale scene state hash. Client has '{payload.scene_state_hash}', but session is at '{session.scene_state_hash}'."
        )

    if payload.scene_revision_id is not None and payload.scene_revision_id < session.scene_revision_id:
        raise HTTPException(
            status_code=409,
            detail=f"Stale scene revision. Client has {payload.scene_revision_id}, but session is at {session.scene_revision_id}."
        )

    found_id = None
    if payload.click_x is not None and payload.click_y is not None:
        if session.active_graph and session.active_graph.nodes:
            candidates = []
            for node in session.active_graph.nodes:
                mask_hit = False
                bbox_hit = False
                # 1. Check Segmentation Mask first
                if getattr(node, "mask_path", None):
                    local_mask_path = asset_manager.get_local_path(node.mask_path)
                    if os.path.exists(local_mask_path):
                        try:
                            with Image.open(local_mask_path) as mask_img:
                                w, h = mask_img.size
                                if w <= 0 or h <= 0:
                                    raise ValueError("Invalid mask dimensions")
                                cx, cy = payload.click_x, payload.click_y
                                if cx <= 1.0 and cy <= 1.0:
                                    cx = int(cx * w)
                                    cy = int(cy * h)
                                if 0 <= cx < w and 0 <= cy < h:
                                    pixel = mask_img.getpixel((cx, cy))
                                    if isinstance(pixel, tuple):
                                        if len(pixel) >= 3:
                                            mask_hit = pixel[0] > 0 or pixel[1] > 0 or pixel[2] > 0
                                            if len(pixel) == 4:
                                                mask_hit = mask_hit and pixel[3] > 0
                                    else:
                                        mask_hit = pixel > 0
                        except Exception as e:
                            get_logger().warning(f"Mask file '{local_mask_path}' is corrupted or unreadable: {e}. Falling back to bounding box.")
                    else:
                        get_logger().warning(f"Mask file '{local_mask_path}' not found on disk. Falling back to bounding box.")

                # 2. Fallback to Bounding Box
                if not mask_hit and node.bbox and isinstance(node.bbox, list) and len(node.bbox) == 4:
                    xmin, ymin, xmax, ymax = node.bbox
                    cx, cy = payload.click_x, payload.click_y

                    img_w = session.active_graph.metadata.get("image_width", 1024) if session.active_graph.metadata else 1024
                    img_h = session.active_graph.metadata.get("image_height", 1024) if session.active_graph.metadata else 1024

                    bbox_normalized = xmax <= 1.0 and ymax <= 1.0
                    click_normalized = cx <= 1.0 and cy <= 1.0

                    if bbox_normalized and click_normalized:
                        bbox_hit = xmin <= cx <= xmax and ymin <= cy <= ymax
                    elif bbox_normalized and not click_normalized:
                        bbox_hit = xmin <= (cx / img_w) <= xmax and ymin <= (cy / img_h) <= ymax
                    elif not bbox_normalized and click_normalized:
                        bbox_hit = xmin <= (cx * img_w) <= xmax and ymin <= (cy * img_h) <= ymax
                    else:
                        bbox_hit = xmin <= cx <= xmax and ymin <= cy <= ymax

                if mask_hit or bbox_hit:
                    depth = 999.0
                    confidence = getattr(node, "confidence", 0.0)
                    if hasattr(node, "spatial_anchor") and node.spatial_anchor and hasattr(node.spatial_anchor, "position_3d") and node.spatial_anchor.position_3d:
                        depth = node.spatial_anchor.position_3d.z
                    elif isinstance(getattr(node, "spatial_anchor", None), dict):
                        pos_3d = node.spatial_anchor.get("position_3d")
                        if pos_3d:
                            depth = pos_3d.get("z", 999.0)
                    candidates.append((node.node_uuid, mask_hit, depth, confidence))

            if candidates:
                candidates.sort(key=lambda x: (not x[1], x[2], -x[3]))
                found_id = candidates[0][0]

    if found_id:
        session.selected_object_id = found_id
    elif payload.object_id:
        session.selected_object_id = payload.object_id

    session.scene_revision_id += 1
    session.scene_state_hash = session.generate_scene_hash()
    session.generation_epoch += 1
    session.invalidate_cache()
    session.touch()

    await update_session_helper(session, db)
    return session


@router.post("/{session_id}/command", response_model=EditingSession)
async def execute_command(
    session_id: uuid.UUID,
    payload: CommandRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    session = await get_session_helper(session_id, db, user_id)

    if payload.scene_state_hash is not None and payload.scene_state_hash != session.scene_state_hash:
        raise HTTPException(
            status_code=409,
            detail=f"Stale scene state hash. Client has '{payload.scene_state_hash}', but session is at '{session.scene_state_hash}'."
        )

    if payload.scene_revision_id is not None and payload.scene_revision_id < session.scene_revision_id:
        raise HTTPException(
            status_code=409,
            detail=f"Stale scene revision. Client has {payload.scene_revision_id}, but session is at {session.scene_revision_id}."
        )

    # 1. Идемпотентность: проверяем, нет ли уже команды с таким ID
    if payload.command_id:
        existing = next((op for op in session.pending_operations if op.get("command_id") == payload.command_id), None)
        if existing:
            return session

    from core.router.commands import deserialize_command
    cmd_data = {
        "command_id": payload.command_id or str(uuid.uuid4()),
        "command_type": payload.command_type,
        **payload.payload
    }

    try:
        deserialize_command(cmd_data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid command parameters: {e}")

    cmd_dict = {
        "command_id": cmd_data["command_id"],
        "command_type": payload.command_type,
        "type": payload.command_type,  # legacy compat
        "object_id": payload.payload.get("object_id"),
        "targets": [payload.payload.get("object_id")] if payload.payload.get("object_id") else [],  # legacy compat
        "payload": payload.payload,
        **payload.payload  # legacy flat compatibility
    }

    # 2. Усечение истории при записи после Undo
    if session.scene_revision_id < len(session.pending_operations):
        session.pending_operations = session.pending_operations[:session.scene_revision_id]

    session.pending_operations.append(cmd_dict)
    session.scene_revision_id = len(session.pending_operations)
    session.scene_state_hash = session.generate_scene_hash()
    session.generation_epoch += 1
    session.invalidate_cache()
    session.touch()

    await update_session_helper(session, db)
    return session


@router.post("/{session_id}/operation", response_model=EditingSession)
async def add_operation(
    session_id: uuid.UUID,
    payload: AddOperationRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    session = await get_session_helper(session_id, db, user_id)

    if payload.scene_state_hash is not None and payload.scene_state_hash != session.scene_state_hash:
        raise HTTPException(
            status_code=409,
            detail=f"Stale scene state hash. Client has '{payload.scene_state_hash}', but session is at '{session.scene_state_hash}'."
        )

    if payload.scene_revision_id is not None and payload.scene_revision_id < session.scene_revision_id:
        raise HTTPException(
            status_code=409,
            detail=f"Stale scene revision. Client has {payload.scene_revision_id}, but session is at {session.scene_revision_id}."
        )

    try:
        op_data = payload.model_dump()
        params = op_data.pop("params", {}) or {}
        flat_op_data = {**op_data, **params}

        deserialize_operation(flat_op_data)
        session.pending_operations.append(op_data)
        session.scene_revision_id += 1
        session.scene_state_hash = session.generate_scene_hash()
        session.generation_epoch += 1
        session.invalidate_cache()
        session.touch()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid operation format: {e}")

    await update_session_helper(session, db)
    return session


@router.post("/{session_id}/undo", response_model=EditingSession)
async def undo_last_action(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    session = await get_session_helper(session_id, db, user_id)

    # В новой архитектуре Undo сдвигает указатель scene_revision_id назад по списку команд
    if session.pending_operations:
        if session.scene_revision_id > 0:
            session.scene_revision_id -= 1
            session.scene_state_hash = session.generate_scene_hash()
            session.generation_epoch += 1
            session.invalidate_cache()
            session.touch()
            await update_session_helper(session, db)
            return session

    # Совместимость с legacy кликами
    if session.recent_clicks:
        session.recent_clicks.clear()
        if session.temporary_masks:
            last_mask = session.temporary_masks.pop()
            if os.path.exists(last_mask):
                try:
                    os.remove(last_mask)
                except Exception:
                    pass
        session.scene_revision_id += 1
        session.scene_state_hash = session.generate_scene_hash()
        session.generation_epoch += 1
        session.invalidate_cache()
        session.touch()
        await update_session_helper(session, db)
        return session

    return session


@router.post("/{session_id}/redo", response_model=EditingSession)
async def redo_last_action(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    session = await get_session_helper(session_id, db, user_id)

    max_rev = len(session.pending_operations)
    if session.scene_revision_id < max_rev:
        session.scene_revision_id += 1
        session.scene_state_hash = session.generate_scene_hash()
        session.generation_epoch += 1
        session.invalidate_cache()
        session.touch()
        await update_session_helper(session, db)

    return session


@router.post("/{session_id}/restore-version/{version_id}", response_model=EditingSession)
async def restore_session_version(
    session_id: uuid.UUID,
    version_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    from core.versioning.service import VersionManager
    v_manager = VersionManager(db)
    version = await v_manager.get_version(version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")

    # Check version ownership
    res = await db.execute(select(Project.user_id).where(Project.id == str(version.project_id)))
    project_user_id = res.scalar()
    if project_user_id and project_user_id != user_id:
        raise HTTPException(status_code=403, detail="Forbidden: You do not own this version")

    repo = SessionRepository(db)
    session = await repo.get(session_id)
    is_new = False
    if not session:
        is_new = True
        session = EditingSession(session_id=session_id, project_id=version.project_id)
    else:
        # Check current session ownership if it exists
        await get_session_helper(session_id, db, user_id)

    # Восстанавливаем состояние сессии из версии
    if version.scene_state:
        from core.scene_analysis.scene_graph import SceneRuntimeGraph
        try:
            session.active_graph = SceneRuntimeGraph(**version.scene_state)
        except Exception as e:
            get_logger().error(f"Failed to parse scene_state from version {version_id}: {e}")
            session.active_graph = None
    else:
        session.active_graph = None

    session.pending_operations = []
    session.temporary_masks = []
    session.recent_clicks = []
    session.selected_object_id = None
    session.scene_revision_id = 1
    session.generation_epoch += 1
    session.scene_state_hash = session.generate_scene_hash()

    if is_new:
        await repo.create(session)
    else:
        await repo.update(session)

    return session


@router.post("/{session_id}/commit")
async def commit_session(
    session_id: uuid.UUID,
    request: Request,
    image_path: str = Body(..., embed=True),
    scene_state_hash: str | None = Body(None, embed=True),
    client_mutation_id: str | None = Body(None, embed=True),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    session = await get_session_helper(session_id, db, user_id)

    if scene_state_hash is not None and scene_state_hash != session.scene_state_hash:
        raise HTTPException(
            status_code=409,
            detail=f"Stale scene state hash. Client has '{scene_state_hash}', but session is at '{session.scene_state_hash}'."
        )

    if not session.pending_operations:
        raise HTTPException(status_code=400, detail="No pending operations to commit")

    # Строим последовательный план
    sequential_plan = []
    # Применяем только активные команды (до scene_revision_id)
    active_ops = session.pending_operations[:session.scene_revision_id]
    for op in active_ops:
        action_name = op.get("type") or op.get("command_type")
        targets = op.get("targets", [])
        sequential_plan.append({
            "action": action_name,
            "targets": targets,
            "scope": "local" if session.temporary_masks else "global"
        })

    from api.dto.models import GenerationRequest, TaskDTO, TaskStatus, TaskType
    from core.database.repository import TaskRepository
    from core.versioning.service import VersionManager

    v_manager = VersionManager(db)
    versions = await v_manager.list_project_versions(session.project_id)
    latest_version_id = versions[0].id if versions else None

    target_mask = session.temporary_masks[-1] if session.temporary_masks else None

    # Сохраняем задачу
    repo = TaskRepository(db)

    if client_mutation_id:
        try:
            task_id = uuid.UUID(str(client_mutation_id))
        except ValueError:
            task_id = uuid.uuid5(uuid.NAMESPACE_DNS, str(client_mutation_id))
        existing_task = await repo.get(str(task_id))
        if existing_task:
            logger.info(f"[IDEMPOTENCY] Returning existing task {task_id} (sessions.py)")
            return existing_task
    else:
        task_id = uuid.uuid4()

    req_payload = GenerationRequest(
        project_id=session.project_id,
        parent_version_id=latest_version_id,
        prompt="Commit session transformation sequence",
        image_path=image_path,
        mask_path=asset_manager.get_public_url(target_mask) if target_mask else None,
        scene_state_hash=session.scene_state_hash,
        generation_epoch=session.generation_epoch,
        user_id=user_id,
        client_mutation_id=client_mutation_id
    )

    trace_id = str(uuid.uuid4())

    task = TaskDTO(
        id=task_id,
        project_id=session.project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=req_payload,
        result={
            "variants": [],
            "image_url": None,
            "metadata": {
                "sequential_plan": sequential_plan,
                "session_id": str(session_id)
            }
        },
        trace_id=trace_id
    )
    from core.database.models import OutboxEventDB, UserSubscriptionDB
    from api.routes.mobile import get_or_create_subscription
    from sqlalchemy import update
    from core.config.loader import get_config

    is_prod = get_config().get("app.env") == "production"

    try:
        if user_id and is_prod:
            sub = await get_or_create_subscription(user_id, db)
            if sub.is_pro == 1 and sub.expires_at and sub.expires_at < datetime.utcnow():
                sub.is_pro = 0
                db.add(sub)

            billing_stmt = (
                update(UserSubscriptionDB)
                .where(UserSubscriptionDB.user_id == user_id)
                .where(UserSubscriptionDB.free_generations_left > 0)
                .values(free_generations_left=UserSubscriptionDB.free_generations_left - 1)
            )
            result = await db.execute(billing_stmt)
            if result.rowcount == 0:
                logger.warning(f"Generation blocked for user {user_id}: Balance empty.")
                raise HTTPException(
                    status_code=402,
                    detail="Payment Required: Generation balance reached 0. Please top up or wait for renewal."
                )

            # Invalidate memory cache so that the new balance is immediately visible
            from core.cache.service import MemoryCache
            await MemoryCache.get_instance().delete(f"user_sub:{user_id}")
            task.result.setdefault("metadata", {})["charged"] = True

        db_task = await repo.create(task)

        # Регистрируем маппинг задачи к сессии в EventDispatcher
        register_task_session(str(db_task.id), str(session_id))

        # Outbox event for session commit task
        outbox_event = OutboxEventDB(
            event_type="TASK_ENQUEUE",
            payload={"task_id": str(db_task.id)},
            status="pending"
        )
        db.add(outbox_event)

        # Очищаем временную маску
        if target_mask and target_mask in session.temporary_masks:
            session.temporary_masks.remove(target_mask)

        # These remain in the transaction for consistency
        db_repo = SessionRepository(db)
        await db_repo.delete(session_id)

        await db.commit()

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Failed to commit session atomically: {e}")
        raise HTTPException(status_code=500, detail="Failed to commit session")

    # In-memory session manager cleanup
    await session_manager.delete_session(session_id)

    # Refresh DTO for return
    final_task = await repo.get(str(task_id))
    return final_task


@router.get("/{session_id}/sse")
async def stream_session(
    session_id: uuid.UUID,
    request: Request,
    last_event_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Server-Sent Events стрим для обновления статусов генерации и прогресса в сессии.
    """
    # 1. Initial State & Auth Check
    await get_session_helper(session_id, db, user_id)

    async def event_generator():
        from core.events.event_bus import get_event_bus, InMemoryEventBus
        bus = get_event_bus()
        session_id_str = str(session_id)
        subscription = None

        # Поддержка воспроизведения пропущенных событий (Last-Event-ID / reconnect)
        sent_seqs = set()
        last_seq = None
        if last_event_id is not None:
            try:
                last_seq = int(last_event_id)
            except ValueError:
                pass

        # Получаем Last-Event-ID из заголовков запроса, если не передан параметром
        if last_seq is None:
            header_id = request.headers.get("last-event-id")
            if header_id:
                try:
                    last_seq = int(header_id)
                except ValueError:
                    pass

        channel = f"session:{session_id_str}"

        # Если есть пропущенные события, пытаемся их воспроизвести из шины событий
        if last_seq is not None:
            missed = await bus.replay(channel, last_seq + 1)
            for seq_id, msg_str in missed:
                if seq_id not in sent_seqs:
                    sent_seqs.add(seq_id)
                    yield {
                        "event": "update",
                        "data": msg_str,
                        "id": str(seq_id)
                    }

        subscription = await bus.subscribe(channel)

        try:
            if hasattr(subscription, "listen"):
                # Redis PubSub iterator
                async for message in subscription.listen():
                    if await request.is_disconnected():
                        break
                    if message["type"] == "message":
                        event_data = message["data"].decode("utf-8") if isinstance(message["data"], bytes) else message["data"]
                        seq_id = int(time.time() * 1000)
                        yield {
                            "event": "update",
                            "data": event_data,
                            "id": str(seq_id)
                        }
            else:
                # asyncio.Queue iterator (In-Mem or local PostgreSQL queue fallback)
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        event_data = await asyncio.wait_for(subscription.get(), timeout=1.0)
                        seq_id = int(time.time() * 1000)
                        yield {
                            "event": "update",
                            "data": event_data,
                            "id": str(seq_id)
                        }
                    except asyncio.TimeoutError:
                        continue
        finally:
            if subscription is not None:
                try:
                    if hasattr(bus, "unsubscribe"):
                        await bus.unsubscribe(channel, subscription)
                    elif hasattr(subscription, "unsubscribe"):
                        await subscription.unsubscribe(channel)
                except Exception as e:
                    get_logger().error(f"[SSE Session] Error during unsubscribe: {e}")

    return EventSourceResponse(event_generator())
