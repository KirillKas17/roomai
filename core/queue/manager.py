import asyncio
import time
from datetime import datetime
from typing import Any

from api.dto.models import TaskDTO, TaskStatus, PreviewStatus
from core.events.dispatcher import BaseEvent, EventDispatcher, EventType
from core.logging.logger import get_logger
from core.queue.base import BaseTaskQueue

logger = get_logger()


class TaskQueue(BaseTaskQueue):
    def __init__(self, dispatcher: EventDispatcher):
        self._queue: asyncio.Queue[TaskDTO] = asyncio.Queue()
        self._dispatcher = dispatcher
        self._running = False
        self._current_task: TaskDTO | None = None
        self._current_execution_task: asyncio.Task | None = None

        # PROD HARDENING: Use limited size dicts or TTL-based structures to prevent leaks
        self._task_attempts: dict[str, int] = {}
        self._session_epochs: dict[str, int] = {}
        self._last_cleanup = time.time()

    def _cleanup_internal_state(self):
        """Periodically clean up internal tracking dicts to prevent memory leaks."""
        now = time.time()
        if now - self._last_cleanup < 300: # Every 5 minutes
            return

        self._last_cleanup = now
        # Keep only the last 1000 items to avoid unbounded growth
        if len(self._task_attempts) > 1000:
            # Sort by key (or use an OrderedDict) - simplest is just to reset if huge
            self._task_attempts = dict(list(self._task_attempts.items())[-500:])
        if len(self._session_epochs) > 1000:
            self._session_epochs = dict(list(self._session_epochs.items())[-500:])

    async def cancel_stale_previews(self, project_id: Any, new_task_id: Any):
        """Отменяет все устаревшие превью-задачи в очереди и на выполнении."""
        pid_str = str(project_id)
        nid_str = str(new_task_id)

        # 1. Отмена в очереди
        temp_queue = []
        while not self._queue.empty():
            task = self._queue.get_nowait()
            if (str(task.project_id) == pid_str and
                task.payload.fast_mode and
                str(task.id) != nid_str):

                task.status = TaskStatus.CANCELLED
                task.error = "Superseeded by new interactive update"
                if task.result is None:
                    task.result = {"variants": [], "image_url": None, "metadata": {}}
                task.result.setdefault("metadata", {})["lifecycle_state"] = "coalesced"
                await self._update_task_in_db(task)

                await self._dispatcher.dispatch(BaseEvent(
                    event_type=EventType.TASK_FAILED,
                    payload={
                        "task_id": str(task.id),
                        "error": task.error,
                        "preview_status": PreviewStatus.SUPERSEDED.value,
                        "lifecycle_state": "coalesced"
                    },
                    trace_id=task.trace_id
                ))
                logger.info(f"Stale task {task.id} in queue coalesced.")
            else:
                temp_queue.append(task)

        for task in temp_queue:
            await self._queue.put(task)

        # 2. Отмена текущей выполняющейся превью-задачи
        if (self._current_task and
            str(self._current_task.project_id) == pid_str and
            self._current_task.payload.fast_mode and
            str(self._current_task.id) != nid_str and
            self._current_execution_task and
            not self._current_execution_task.done()):

            logger.info(f"Cancelling active execution of stale task: {self._current_task.id}")
            self._current_task.status = TaskStatus.CANCELLED
            self._current_task.error = "Superseeded by new interactive update"
            if self._current_task.result is None:
                self._current_task.result = {"variants": [], "image_url": None, "metadata": {}}
            self._current_task.result.setdefault("metadata", {})["lifecycle_state"] = "superseded"
            await self._update_task_in_db(self._current_task)

            await self._dispatcher.dispatch(BaseEvent(
                event_type=EventType.TASK_FAILED,
                payload={
                    "task_id": str(self._current_task.id),
                    "error": self._current_task.error,
                    "preview_status": PreviewStatus.SUPERSEDED.value,
                    "lifecycle_state": "superseded"
                },
                trace_id=self._current_task.trace_id
            ))

            # Отменяем асинхронный таск исполнения
            self._current_execution_task.cancel()

    async def coalesce_project_previews(self, project_id: Any, new_task_id: Any):
        """Сливает (coalesce) и отменяет устаревшие превью-задачи в очереди."""
        await self.cancel_stale_previews(project_id, new_task_id)

    async def cancel_task(self, task_id: Any):
        """Отменяет конкретную задачу по её ID."""
        tid_str = str(task_id)
        logger.info(f"Requested cancellation of task: {tid_str}")

        # 1. Отмена в очереди
        temp_queue = []
        cancelled_task = None
        while not self._queue.empty():
            task = self._queue.get_nowait()
            if str(task.id) == tid_str:
                task.status = TaskStatus.CANCELLED
                task.error = "Cancelled by user"
                if task.result is None:
                    task.result = {"variants": [], "image_url": None, "metadata": {}}
                task.result.setdefault("metadata", {})["lifecycle_state"] = "cancelled"
                await self._update_task_in_db(task)
                cancelled_task = task
                await self._dispatcher.dispatch(BaseEvent(
                    event_type=EventType.TASK_FAILED,
                    payload={
                        "task_id": str(task.id),
                        "error": task.error,
                        "preview_status": "cancelled",
                        "lifecycle_state": "cancelled"
                    },
                    trace_id=task.trace_id
                ))
                logger.info(f"Task {task.id} in queue cancelled by user.")
            else:
                temp_queue.append(task)

        for task in temp_queue:
            await self._queue.put(task)

        if cancelled_task:
            return

        # 2. Отмена текущей выполняющейся задачи
        if (self._current_task and
            str(self._current_task.id) == tid_str and
            self._current_execution_task and
            not self._current_execution_task.done()):

            logger.info(f"Cancelling active execution of task: {self._current_task.id}")
            self._current_task.status = TaskStatus.CANCELLED
            self._current_task.error = "Cancelled by user"
            if self._current_task.result is None:
                self._current_task.result = {"variants": [], "image_url": None, "metadata": {}}
            self._current_task.result.setdefault("metadata", {})["lifecycle_state"] = "cancelled"
            await self._update_task_in_db(self._current_task)

            await self._dispatcher.dispatch(BaseEvent(
                event_type=EventType.TASK_FAILED,
                payload={
                    "task_id": str(self._current_task.id),
                    "error": self._current_task.error,
                    "preview_status": "cancelled",
                    "lifecycle_state": "cancelled"
                },
                trace_id=self._current_task.trace_id
            ))

            self._current_execution_task.cancel()

    async def enqueue(self, task: TaskDTO):
        self._cleanup_internal_state()
        from core.config.manager import ConfigManager
        config = ConfigManager.get_instance()

        # --- PROD FIX: Atomic S3/Cloud Hand-off ---
        if config.get("queue.provider") == "celery":
            # If Celery is enabled, we completely bypass local queue logic
            # to avoid task duplication or loss in multi-worker environments.
            from core.queue.celery_queue import CeleryTaskQueue
            # Use singleton-like access if possible, or create on the fly for hand-off
            celery_q = CeleryTaskQueue(self._dispatcher)
            await celery_q.enqueue(task)
            logger.info(f"[Cloud Hand-off] Task {task.id} delegated to Celery broker.")
            return
        # ------------------------------------------

        pid_str = str(task.project_id)

        # 1. Формальный Lifecycle State Machine - CREATED
        if task.result is None:
            task.result = {"variants": [], "image_url": None, "metadata": {}}
        task.result.setdefault("metadata", {})["lifecycle_state"] = "created"

        if task.payload.fast_mode:
            client_epoch = task.payload.preview_generation_epoch
            current_epoch = self._session_epochs.get(pid_str, 0)

            # Попробуем прочесть из сессии
            from core.generation.session_manager import EditingSessionManager
            session = await EditingSessionManager.get_instance().get_session_by_project(task.project_id)
            if session:
                current_epoch = max(current_epoch, session.preview_generation_epoch)

            # 2. Отбраковываем старую эпоху сразу (STALE_REJECTED)
            if client_epoch is not None and client_epoch < current_epoch:
                task.status = TaskStatus.CANCELLED
                task.result["metadata"]["lifecycle_state"] = "stale_rejected"
                task.error = f"Stale preview epoch {client_epoch}. Current is {current_epoch}."
                await self._update_task_in_db(task)

                await self._dispatcher.dispatch(BaseEvent(
                    event_type=EventType.TASK_FAILED,
                    payload={
                        "task_id": str(task.id),
                        "error": task.error,
                        "lifecycle_state": "stale_rejected"
                    },
                    trace_id=task.trace_id
                ))
                logger.info(f"Rejected stale preview epoch task {task.id} immediately (client: {client_epoch}, current: {current_epoch}).")
                return

            # Ведение эпох генерации для превью
            if client_epoch is not None:
                epoch = client_epoch
            else:
                epoch = current_epoch + 1

            self._session_epochs[pid_str] = epoch
            if session:
                session.preview_generation_epoch = epoch
            task.payload.params["preview_generation_epoch"] = epoch

            # Отмена устаревших задач
            await self.coalesce_project_previews(task.project_id, task.id)

        # Переход в QUEUED
        task.result["metadata"]["lifecycle_state"] = "queued"
        await self._queue.put(task)

        from core.observability.metrics import MetricsCollector
        MetricsCollector.get_instance().record_queue_size(self._queue.qsize())

        await self._dispatcher.dispatch(BaseEvent(
            event_type=EventType.TASK_CREATED,
            payload={"task_id": str(task.id), "lifecycle_state": "queued"},
            trace_id=task.trace_id
        ))
        logger.info(f"Task {task.id} enqueued (state: queued).")
        logger.info(f"[QUEUE_RECEIVED] Task {task.id} enqueued (state: queued).")

    async def start(self, executor_func):
        self._running = True
        await self._recover_orphaned_tasks()

        while self._running:
            task = await self._queue.get()
            self._current_task = task
            task_id = str(task.id)

            if task.result is None:
                task.result = {"variants": [], "image_url": None, "metadata": {}}
            task.result.setdefault("metadata", {})["lifecycle_state"] = "dequeued"
            await self._update_task_in_db(task)

            await self._dispatcher.dispatch(BaseEvent(
                event_type=EventType.TASK_PROGRESS,
                payload={"task_id": task_id, "lifecycle_state": "dequeued"},
                trace_id=task.trace_id
            ))

            attempts = self._task_attempts.get(task_id, 0) + 1
            self._task_attempts[task_id] = attempts

            max_attempts = 3
            if attempts > max_attempts:
                logger.warning(f"Task {task_id} exceeded max attempts ({max_attempts}). Sending to DLQ.")
                task.status = TaskStatus.FAILED
                task.error = f"Task exceeded limit of {max_attempts} attempts. Sent to DLQ."
                task.result.setdefault("metadata", {})["lifecycle_state"] = "failed"
                await self._update_task_in_db(task)
                self._queue.task_done()
                self._current_task = None
                continue

            task_timeout = 300.0
            try:
                # Обернем выполнение в asyncio.Task для поддержки cancellation
                self._current_execution_task = asyncio.create_task(executor_func(task))
                await asyncio.wait_for(self._current_execution_task, timeout=task_timeout)
            except asyncio.TimeoutError:
                logger.error(f"Task {task_id} execution timed out after {task_timeout}s.")
                task.status = TaskStatus.FAILED
                task.error = f"Task execution timed out after {task_timeout} seconds."
                task.result.setdefault("metadata", {})["lifecycle_state"] = "failed"
                await self._update_task_in_db(task)
            except asyncio.CancelledError as e:
                logger.warning(f"Task {task_id} execution was cancelled.")
                if task.status == TaskStatus.CANCELLED:
                    await self._update_task_in_db(task)
                else:
                    task.status = TaskStatus.FAILED
                    task.error = "Task execution cancelled due to worker shutdown/restart."
                    task.result.setdefault("metadata", {})["lifecycle_state"] = "cancelled"
                    await self._update_task_in_db(task)
                    raise e
            except Exception as e:
                logger.error(f"Error executing task {task.id}: {e}")
                task.status = TaskStatus.FAILED
                task.error = str(e)
                task.result.setdefault("metadata", {})["lifecycle_state"] = "failed"
                await self._update_task_in_db(task)
            finally:
                self._queue.task_done()
                self._current_task = None
                self._current_execution_task = None

    def stop(self):
        self._running = False

    async def _recover_orphaned_tasks(self):
        """
        CLOUD-SAFE Recovery: Only fail tasks that have an EXPIRED lease or are stuck in PENDING status.
        Prevents new workers from killing active tasks of other workers.
        Also refunds credits to users for any orphaned tasks that were previously charged.
        """
        try:
            from core.database.session import AsyncSessionLocal
            from core.database.models import Task as DBTask, UserSubscriptionDB
            from sqlalchemy import select, update, and_
            from datetime import timedelta

            async with AsyncSessionLocal() as session:
                # 1. Recover processing tasks with expired leases
                stmt_processing = select(DBTask).where(and_(
                    DBTask.status == "processing",
                    DBTask.lease_expires_at < datetime.utcnow()
                )).with_for_update()
                
                res_proc = await session.execute(stmt_processing)
                proc_tasks = res_proc.scalars().all()
                
                # 2. Recover pending tasks stuck for more than 15 minutes
                stmt_pending = select(DBTask).where(and_(
                    DBTask.status == "pending",
                    DBTask.created_at < datetime.utcnow() - timedelta(minutes=15)
                )).with_for_update()
                
                res_pend = await session.execute(stmt_pending)
                pend_tasks = res_pend.scalars().all()
                
                tasks = list(proc_tasks) + list(pend_tasks)
                
                if not tasks:
                    return

                from core.config.loader import get_config
                is_prod = get_config().get("app.env") == "production"

                refunded_users = set()
                for task in tasks:
                    # Check if charged and not yet refunded
                    charged = (task.result or {}).get("metadata", {}).get("charged", False)
                    is_refunded = task.is_refunded == 1
                    
                    if charged and not is_refunded and task.payload:
                        user_id = task.payload.get("user_id")
                        if user_id:
                            # Atomic refund increment
                            await session.execute(
                                update(UserSubscriptionDB)
                                .where(UserSubscriptionDB.user_id == user_id)
                                .values(free_generations_left=UserSubscriptionDB.free_generations_left + 1)
                            )
                            task.is_refunded = 1
                            refunded_users.add(user_id)
                            logger.info(f"[OrphanRecovery] Refunded 1 credit to user {user_id} due to stuck/orphaned task {task.id}")
                    
                    if task.status == "pending":
                        task.error = "Task pending timeout (expired in queue/broker)."
                    else:
                        task.error = "Task lease expired (engine crash/restart) and was marked as orphaned."
                    
                    task.status = "failed"
                    task.updated_at = datetime.utcnow()
                    
                    if task.result is None:
                        task.result = {}
                    task.result.setdefault("metadata", {})["lifecycle_state"] = "failed"

                await session.commit()

                if refunded_users:
                    from core.cache.service import MemoryCache
                    cache = MemoryCache.get_instance()
                    for u_id in refunded_users:
                        await cache.delete(f"user_sub:{u_id}")

                logger.info(f"Crash recovery: processed and failed {len(tasks)} tasks.")
        except Exception as e:
            logger.error(f"Crash recovery failed: {e}")

    async def _update_task_in_db(self, task: TaskDTO):
        try:
            from core.database.session import AsyncSessionLocal
            from core.database.repository import TaskRepository
            async with AsyncSessionLocal() as session:
                await TaskRepository(session).update(task)
        except Exception as e:
            logger.error(f"Queue failed to update task state in DB: {e}")
