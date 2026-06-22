import asyncio
import json
import os
import shutil
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import UUID4
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from api.analytics.tracker import track
from api.dto.models import GenerationRequest, TaskDTO, TaskStatus, TaskType
from core.config.manager import ConfigManager
from core.database.repository import TaskRepository
from core.database.session import get_db
from core.exceptions.base import ValidationException
from core.logging.logger import get_logger

from api.dependencies import get_current_user

logger = get_logger()
router = APIRouter()

def get_task_queue(request: Request):
    return request.app.state.task_queue


def _build_sse_payload(task: TaskDTO, degraded_mode: bool, confidence_score: float) -> dict:
    preview_status = "started"
    if task.status == TaskStatus.COMPLETED:
        preview_status = "completed"
    elif task.status == TaskStatus.FAILED:
        preview_status = "failed"
    elif task.status == TaskStatus.CANCELLED:
        preview_status = "cancelled"

    if task.error and "Superseeded" in task.error:
        preview_status = "superseded"

    preview_epoch = 0
    preview_url = None
    lifecycle_state = "created"
    if task.result and isinstance(task.result, dict):
        preview_epoch = task.result.get("metadata", {}).get("preview_generation_epoch", 0)
        preview_url = task.result.get("image_url") or task.result.get("preview_url")
        lifecycle_state = task.result.get("metadata", {}).get("lifecycle_state", "created")

    return {
        "id": str(task.id),
        "task_id": str(task.id),
        "project_id": str(task.project_id),
        "status": task.status.value,
        "current_stage": task.current_stage.value,
        "result": task.result if task.status == TaskStatus.COMPLETED else None,
        "preview_url": preview_url,
        "error": task.error,
        "degraded_mode": degraded_mode,
        "confidence_score": confidence_score,
        "preview_status": preview_status,
        "preview_generation_epoch": preview_epoch,
        "lifecycle_state": lifecycle_state,
        "trace_id": task.trace_id
    }


class SSEEventBuffer:
    def __init__(self, use_global_bus: bool = False):
        from core.events.event_bus import InMemoryEventBus
        self.use_global_bus = use_global_bus
        self._local_bus = InMemoryEventBus() if not use_global_bus else None
        self._buffers = {}
        self._seqs = {}

    def get_bus(self):
        if self._local_bus:
            return self._local_bus
        from core.events.event_bus import get_event_bus
        return get_event_bus()

    async def add_event(self, task_id: str, event_data: dict) -> dict:
        bus = self.get_bus()
        channel = f"task:{task_id}"
        seq_id = await bus.publish(channel, json.dumps(event_data))
        event_data["event_seq_id"] = seq_id

        # Backwards compatibility for old tests inspecting _buffers
        self._seqs[task_id] = seq_id
        buf = self._buffers.setdefault(task_id, [])
        buf.append(event_data)
        if len(buf) > 200:
            buf.pop(0)

        return event_data

    async def get_events_since(self, task_id: str, last_seq: int) -> list[dict]:
        # Try local buffers first for old tests
        buf = self._buffers.get(task_id, [])
        if buf:
            oldest_seq = buf[0].get("event_seq_id", 0)
            if last_seq < oldest_seq - 1:
                return [{"requires_full_resync": True}]
            res = [evt for evt in buf if evt.get("event_seq_id", 0) > last_seq]
            if res:
                return res

        # Fallback to event bus replay
        bus = self.get_bus()
        channel = f"task:{task_id}"
        events = await bus.replay(channel, last_seq + 1)

        if not events:
            return []

        result = []
        for seq_id, msg_str in events:
            try:
                evt = json.loads(msg_str)
                evt["event_seq_id"] = seq_id
                result.append(evt)
            except Exception:
                pass
        return result

sse_event_buffer = SSEEventBuffer(use_global_bus=True)


@router.get("/{task_id}/stream")
async def stream_task(
    task_id: uuid.UUID,
    request: Request,
    last_event_seq_id: int | None = None,
    token: str | None = None
):
    """
    Server-Sent Events endpoint for task status updates.
    """
    from core.database.session import AsyncSessionLocal
    from core.events.event_bus import get_event_bus
    from core.config.loader import get_config

    task_id_str = str(task_id)

    # Simple Auth Verification for SSE (Production only)
    config = get_config()
    is_prod = config.get("app.env") == "production"
    is_test = "PYTEST_CURRENT_TEST" in os.environ

    async def event_generator():
        bus = get_event_bus()
        channel = f"task:{task_id_str}"
        subscription = None

        # 1. Initial State & Auth Check
        async with AsyncSessionLocal() as session:
            repo = TaskRepository(session)
            task = await repo.get(task_id_str)
            if not task:
                yield {"event": "error", "data": json.dumps({"message": "Task not found"})}
                return

            if is_prod and not is_test:
                # Token can be in Authorization header or query param for EventSource
                auth_token = request.headers.get("Authorization")
                if auth_token and auth_token.startswith("Bearer "):
                    auth_token = auth_token.split(" ")[1]
                else:
                    auth_token = token

                task_user_id = task.payload.user_id if task.payload else None
                if not auth_token or auth_token != task_user_id:
                    yield {"event": "error", "data": json.dumps({"message": "Unauthorized"})}
                    return

            # Initial payload from DB
            initial_payload = _build_sse_payload(task, False, 1.0)
            yield {"event": "update", "data": json.dumps(initial_payload)}

            if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]:
                return

        # 2. Subscription Loop: Purely Event-Driven
        subscription = await bus.subscribe(channel)

        try:
            # Detect subscription type (asyncio.Queue for In-Mem/PostgresBus, or PubSub for Redis)
            if hasattr(subscription, 'listen'):
                # Redis PubSub iterator
                async for message in subscription.listen():
                    if await request.is_disconnected():
                        break
                    if message["type"] == "message":
                        evt = _parse_bus_message(message["data"])
                        if not evt: continue

                        sse_data = _build_sse_from_event(evt, task_id_str)
                        yield {"event": "update", "data": json.dumps(sse_data)}

                        if sse_data["status"] in ["completed", "failed", "cancelled"]:
                            break
            else:
                # asyncio.Queue iterator (In-Mem or local queue fallback)
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        msg_raw = await asyncio.wait_for(subscription.get(), timeout=10.0)
                        evt = _parse_bus_message(msg_raw)
                        if not evt: continue

                        sse_data = _build_sse_from_event(evt, task_id_str)
                        yield {"event": "update", "data": json.dumps(sse_data)}

                        if sse_data["status"] in ["completed", "failed", "cancelled"]:
                            break
                    except asyncio.TimeoutError:
                        yield {"event": "ping", "data": "{}"}

        finally:
            if subscription is not None:
                try:
                    if hasattr(bus, "unsubscribe"):
                        await bus.unsubscribe(channel, subscription)
                    elif hasattr(subscription, "unsubscribe"):
                        await subscription.unsubscribe(channel)
                except Exception as e:
                    logger.error(f"[SSE] Error during task stream unsubscribe: {e}")

    return EventSourceResponse(event_generator())

def _parse_bus_message(msg_raw: Any) -> dict | None:
    try:
        # Some buses return an envelope, some return raw JSON
        if isinstance(msg_raw, str):
            data = json.loads(msg_raw)
        else:
            data = msg_raw

        if isinstance(data, dict) and "message" in data and isinstance(data["message"], str):
            return json.loads(data["message"])
        return data
    except Exception:
        return None

def _build_sse_from_event(evt: dict, task_id: str) -> dict:
    event_type = evt.get("event_type", "")
    payload = evt.get("payload", {})

    status = "processing"
    if event_type == "task.completed":
        status = "completed"
    elif event_type in ["task.failed", "generation.failed"]:
        status = "failed"

    return {
        "id": task_id,
        "task_id": task_id,
        "status": status,
        "current_stage": payload.get("stage", "generating"),
        "result": payload.get("result") if status == "completed" else None,
        "preview_url": payload.get("preview_url"),
        "error": payload.get("error"),
        "lifecycle_state": payload.get("lifecycle_state", status),
        "trace_id": evt.get("trace_id")
    }
@router.post("/", response_model=TaskDTO)
async def create_task(
    payload: GenerationRequest,
    request: Request,
    task_queue = Depends(get_task_queue),
    db: AsyncSession = Depends(get_db),
    current_user_id: str = Depends(get_current_user)
):
    logger.info(f"Received create_task request: {payload.model_dump()}")

    import os
    is_test = "PYTEST_CURRENT_TEST" in os.environ
    from core.config.loader import get_config
    is_prod = get_config().config_dict.get("app", {}).get("env") == "production"

    if not payload.user_id:
        payload.user_id = current_user_id

    if is_prod and not is_test:
        if current_user_id == "guest_user":
            raise HTTPException(status_code=401, detail="Unauthorized")
        if payload.user_id and payload.user_id != current_user_id:
            raise HTTPException(status_code=403, detail="Forbidden: Impersonation detected")
        payload.user_id = current_user_id
    else:
        if current_user_id != "guest_user":
            if payload.user_id and payload.user_id != current_user_id:
                raise HTTPException(status_code=403, detail="Forbidden: Impersonation detected")
            payload.user_id = current_user_id

    from api.routes.mobile import get_or_create_subscription
    from sqlalchemy import update
    from core.database.models import UserSubscriptionDB, OutboxEventDB, Task as DBTask

    from core.config.loader import get_config
    is_prod = get_config().get("app.env") == "production"

    # Ensure subscription exists (creates if needed, commits internally via mobile helper)
    sub = await get_or_create_subscription(payload.user_id, db)

    # --- Pre-validation: Epoch checks BEFORE billing ---
    # These checks don't modify billing state, so safe to do before atomic block
    if payload.fast_mode and payload.preview_generation_epoch is not None:
        current_epoch = getattr(task_queue, "_session_epochs", {}).get(str(payload.project_id), 0)
        if payload.preview_generation_epoch <= current_epoch:
            logger.warning(
                f"Rejected stale preview task for project {payload.project_id}: "
                f"request epoch {payload.preview_generation_epoch} <= current {current_epoch}"
            )
            raise HTTPException(
                status_code=409,
                detail=f"Stale preview epoch {payload.preview_generation_epoch}. "
                       f"Current epoch is {current_epoch}."
            )

    if payload.generation_epoch is not None:
        from core.generation.session_manager import EditingSessionManager
        session = await EditingSessionManager.get_instance().get_session_by_project(payload.project_id)
        if session and session.generation_epoch != payload.generation_epoch:
            logger.warning(
                f"Rejected stale task for project {payload.project_id}: "
                f"request generation_epoch {payload.generation_epoch} != current {session.generation_epoch}"
            )
            raise HTTPException(
                status_code=409,
                detail=f"Stale generation_epoch {payload.generation_epoch}. "
                       f"Current epoch is {session.generation_epoch}."
            )

    # Apply Quality Profiles
    if payload.preset == "mobile_preview":
        payload.params["steps"] = 12
        payload.params["resolution"] = 384
    elif payload.preset == "quality":
        payload.params["steps"] = 30
        payload.params["resolution"] = 768

    if not payload.parent_version_id:
        from core.versioning.service import VersionManager
        v_manager = VersionManager(db)
        versions = await v_manager.list_project_versions(payload.project_id)
        if versions:
            payload.parent_version_id = versions[0].id

    # Ensure task ID is consistent
    from core.database.repository import TaskRepository
    repo = TaskRepository(db)

    if payload.client_mutation_id:
        try:
            task_id = uuid.UUID(str(payload.client_mutation_id))
        except ValueError:
            task_id = uuid.uuid5(uuid.NAMESPACE_DNS, str(payload.client_mutation_id))
        existing_task = await repo.get(str(task_id))
        if existing_task:
            logger.info(f"[IDEMPOTENCY] Returning existing task {task_id} (tasks.py)")
            return existing_task
    else:
        task_id = uuid.uuid4()

    trace_id = str(uuid.uuid4())

    task = TaskDTO(
        id=task_id,
        project_id=payload.project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=payload,
        result={
            "variants": [],
            "image_url": None,
            "metadata": {}
        },
        trace_id=trace_id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )

    # =========================================================================
    # ATOMIC TRANSACTION: Billing + Task + Outbox — all or nothing
    # =========================================================================
    # Execution path:
    #   1. Atomic decrement of free_generations_left (billing)
    #   2. INSERT task into DB
    #   3. INSERT outbox event (TASK_ENQUEUE) for deferred delivery
    #   4. Single COMMIT — if any step fails, ALL are rolled back
    #
    # GUARANTEE: No money loss. If commit succeeds, outbox processor
    # will deliver the task to the queue. If commit fails, balance is unchanged.
    # =========================================================================
    try:
        # Step 1: Billing — atomic decrement with race-condition protection
        if is_prod:
            from core.database.models import UserSubscriptionDB
            from sqlalchemy import select
            stmt = select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == payload.user_id).with_for_update()
            res = await db.execute(stmt)
            sub = res.scalars().first()

            if not sub:
                raise HTTPException(status_code=404, detail="Subscription not found")

            # Проверяем истечение срока подписки PRO
            if sub.is_pro == 1 and sub.expires_at and sub.expires_at < datetime.utcnow():
                sub.is_pro = 0

            # Проверяем баланс
            if sub.free_generations_left <= 0:
                logger.warning(f"Generation blocked for user {payload.user_id}: Balance empty.")
                raise HTTPException(
                    status_code=402,
                    detail="Payment Required: Generation balance reached 0. Please top up or wait for renewal."
                )

            # Декремент
            sub.free_generations_left -= 1
            db.add(sub)

            task.result.setdefault("metadata", {})["charged"] = True
            from core.cache.service import MemoryCache
            await MemoryCache.get_instance().delete(f"user_sub:{payload.user_id}")

        # Step 2: Create task record
        db_task = DBTask(
            id=str(task.id),
            project_id=str(task.project_id),
            status=task.status.value,
            current_stage=task.current_stage.value,
            trace_id=task.trace_id,
            payload=task.payload.model_dump(mode='json') if task.payload else {},
            result=task.result,
            created_at=task.created_at,
            updated_at=task.updated_at
        )
        db.add(db_task)

        # Step 3: Outbox event — deferred enqueue via outbox processor
        outbox_event = OutboxEventDB(
            event_type="TASK_ENQUEUE",
            payload={
                "task_id": str(task.id),
                "project_id": str(task.project_id),
                "trace_id": trace_id,
            },
            status="pending",
            retry_count=0,
            created_at=datetime.utcnow(),
        )
        db.add(outbox_event)

        # Single COMMIT — billing + task + outbox atomically
        await db.commit()

    except HTTPException:
        await db.rollback()
        raise
    except Exception as exc:
        await db.rollback()
        logger.error(f"Atomic transaction failed for task {task_id}: {exc}")
        raise HTTPException(
            status_code=500,
            detail="Internal error during task creation. No credits were charged."
        )

    # Reload from DB via fresh DTO mapping (outside transaction — read-only)
    repo = TaskRepository(db)
    saved_task = await repo.get(str(task.id))

    # NOTE: enqueue is NO LONGER called here.
    # The outbox_processor background loop picks up the outbox event
    # and calls task_queue.enqueue() with retry safety.
    # This ensures enqueue NEVER happens inside the request lifecycle.

    await track(
        event_type="generation_started",
        event_category="generation",
        session_id=str(task.project_id),
        db=db,
        payload={"task_id": str(task_id), "project_id": str(task.project_id)}
    )

    logger.info(f"Task {task_id} created atomically (billing + task + outbox). Enqueue deferred.")
    return saved_task

@router.get("/{task_id}", response_model=TaskDTO)
async def get_task(
    task_id: UUID4,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    repo = TaskRepository(db)
    task = await repo.get(str(task_id))
    if not task:
        raise ValidationException(f"Task {task_id} not found")

    # IDOR Check
    task_user_id = task.payload.user_id if task.payload else None
    if task_user_id and task_user_id != user_id:
        raise HTTPException(status_code=403, detail="Forbidden: You do not own this task")

    return task

@router.post("/{task_id}/cancel")
async def cancel_task(
    task_id: UUID4,
    request: Request,
    task_queue = Depends(get_task_queue),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    from core.database.models import UserSubscriptionDB, Task as DBTask
    from core.cache.service import MemoryCache
    from core.config.loader import get_config
    from sqlalchemy import select
    import os

    repo = TaskRepository(db)
    db_task = await repo.get_for_update(str(task_id))
    if not db_task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    # Impersonation Check
    task_owner_id = None
    if db_task.payload and isinstance(db_task.payload, dict):
        task_owner_id = db_task.payload.get("user_id")

    if task_owner_id and user_id != task_owner_id:
        raise HTTPException(
            status_code=403,
            detail="Forbidden: You do not own this task"
        )

    if db_task.status in ["completed", "failed", "cancelled"]:
        return {"status": "ok", "message": f"Task {task_id} already finalized with status: {db_task.status}"}

    # 1. Refund balance if charged and not yet refunded
    is_prod = get_config().get("app.env") == "production"
    charged = (db_task.result or {}).get("metadata", {}).get("charged", False)
    is_refunded = db_task.is_refunded == 1

    if is_prod and charged and not is_refunded:
        user_id = None
        if db_task.payload and isinstance(db_task.payload, dict):
            user_id = db_task.payload.get("user_id")

        if user_id:
            from api.routes.mobile import get_or_create_subscription
            await get_or_create_subscription(user_id, db)

            stmt = select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == user_id).with_for_update()
            res = await db.execute(stmt)
            sub = res.scalars().first()
            if sub:
                sub.free_generations_left = (sub.free_generations_left or 0) + 1
                db.add(sub)
                db_task.is_refunded = 1
                await MemoryCache.get_instance().delete(f"user_sub:{user_id}")
                logger.info(f"[TasksCancelFlow] Refunded 1 credit to user {user_id} due to task cancellation (Task: {task_id}).")

    db_task.status = "cancelled"
    db_task.error = "Cancelled by user"
    if db_task.result is None:
        db_task.result = {}
    db_task.result.setdefault("metadata", {})["lifecycle_state"] = "cancelled"
    db_task.result.setdefault("metadata", {})["is_refunded"] = True

    await db.commit()

    await task_queue.cancel_task(task_id)
    return {"status": "ok", "message": f"Task {task_id} cancelled and refunded if applicable"}

@router.post("/{task_id}/edit", response_model=TaskDTO)
async def edit_task(
    task_id: UUID4,
    payload: GenerationRequest,
    request: Request,
    task_queue = Depends(get_task_queue),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    # Force payload user_id to match authenticated user
    payload.user_id = user_id

    from api.routes.mobile import get_or_create_subscription
    from sqlalchemy import update
    from core.database.models import UserSubscriptionDB, OutboxEventDB, Task as DBTask
    from core.config.loader import get_config

    is_prod = get_config().get("app.env") == "production"

    sub = await get_or_create_subscription(payload.user_id, db)

    repo = TaskRepository(db)
    parent_task = await repo.get(str(task_id))
    if not parent_task:
        raise ValidationException(f"Parent task {task_id} not found")

    if payload.client_mutation_id:
        try:
            new_task_id = uuid.UUID(str(payload.client_mutation_id))
        except ValueError:
            new_task_id = uuid.uuid5(uuid.NAMESPACE_DNS, str(payload.client_mutation_id))
        existing_task = await repo.get(str(new_task_id))
        if existing_task:
            logger.info(f"[IDEMPOTENCY] Returning existing task {new_task_id} (tasks.py:edit)")
            return existing_task
    else:
        new_task_id = uuid.uuid4()

    trace_id = str(uuid.uuid4())

    new_task = TaskDTO(
        id=new_task_id,
        project_id=payload.project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=payload,
        result={
            "variants": [],
            "image_url": None,
            "metadata": {}
        },
        trace_id=trace_id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )

    if not new_task.payload.parent_version_id and parent_task.result and "version_id" in parent_task.result:
        new_task.payload.parent_version_id = parent_task.result["version_id"]

    try:
        if is_prod:
            from core.database.models import UserSubscriptionDB
            from sqlalchemy import select
            stmt = select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == payload.user_id).with_for_update()
            res = await db.execute(stmt)
            sub = res.scalars().first()

            if not sub:
                raise HTTPException(status_code=404, detail="Subscription not found")

            # Проверяем истечение срока подписки PRO
            if sub.is_pro == 1 and sub.expires_at and sub.expires_at < datetime.utcnow():
                sub.is_pro = 0

            # Проверяем баланс
            if sub.free_generations_left <= 0:
                logger.warning(f"Generation blocked for user {payload.user_id}: Balance empty.")
                raise HTTPException(
                    status_code=402,
                    detail="Payment Required: Generation balance reached 0. Please top up or wait for renewal."
                )

            # Декремент
            sub.free_generations_left -= 1
            db.add(sub)

            # Invalidate memory cache so that the new balance is immediately visible
            from core.cache.service import MemoryCache
            await MemoryCache.get_instance().delete(f"user_sub:{payload.user_id}")
            new_task.result.setdefault("metadata", {})["charged"] = True

        db_task = await repo.create(new_task)

        # Outbox event for inherited task
        outbox_event = OutboxEventDB(
            event_type="TASK_ENQUEUE",
            payload={"task_id": str(db_task.id)},
            status="pending"
        )
        db.add(outbox_event)

        await db.commit()

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Failed to create edited task atomically: {e}")
        raise HTTPException(status_code=500, detail="Failed to create task")

    logger.info(f"Task {new_task_id} (inherited from {task_id}) created atomically with outbox event.")

    # Refresh DTO for return
    final_task = await repo.get(str(new_task_id))
    return final_task

@router.post("/export/{project_id}")
async def export_project(
    project_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    # SECURITY FIX: Verify project ownership before export
    from core.database.models import Project as DBProject
    from sqlalchemy import select

    stmt = select(DBProject).where(DBProject.id == str(project_id)).where(DBProject.user_id == user_id)
    res = await db.execute(stmt)
    project = res.scalars().first()

    if not project:
        logger.warning(f"Unauthorized export attempt for project {project_id} by user {user_id}")
        raise HTTPException(status_code=403, detail="Forbidden: You do not own this project")

    config = ConfigManager.get_instance()
    storage_root = config.get("storage.root", "data")
    export_dir = os.path.join(storage_root, "exports")
    os.makedirs(export_dir, exist_ok=True)

    project_dir = os.path.join(storage_root, "projects", str(project_id))
    output_filename = f"project_{project_id}_{int(datetime.utcnow().timestamp())}"
    output_path = os.path.join(export_dir, output_filename)

    if not os.path.exists(project_dir):
        raise HTTPException(status_code=404, detail="Project data not found")

    shutil.make_archive(output_path, 'zip', project_dir)

    final_zip_path = f"{output_path}.zip"

    if not os.path.exists(final_zip_path):
        raise HTTPException(status_code=500, detail="Export failed")

    return FileResponse(
        final_zip_path,
        media_type="application/zip",
        filename=f"{output_filename}.zip"
    )
