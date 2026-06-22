from api.dto.models import TaskDTO, TaskStatus
from core.events.dispatcher import BaseEvent, EventDispatcher, EventType
from core.logging.logger import get_logger
from core.queue.base import BaseTaskQueue

logger = get_logger()

class CeleryTaskQueue(BaseTaskQueue):
    def __init__(self, dispatcher: EventDispatcher):
        self._dispatcher = dispatcher
        self._running = False
        
        # Ленивый импорт Celery, чтобы не падать локально, если celery не используется
        try:
            from core.queue.celery_app import celery_app, execute_pipeline_task
            self.celery_app = celery_app
            self.execute_pipeline_task = execute_pipeline_task
        except ImportError as e:
            logger.error(f"Failed to import Celery dependencies: {e}")
            raise

    async def enqueue(self, task: TaskDTO) -> None:
        """Отправка задачи в Celery-очередь"""
        # Преобразуем Pydantic модель в JSON-совместимый словарь
        task_data = task.model_dump(mode="json")
        
        # Отправляем в Celery с фиксированным task_id для возможности отмены
        self.execute_pipeline_task.apply_async(args=(task_data,), task_id=str(task.id))
        
        # Уведомляем систему о создании задачи
        await self._dispatcher.dispatch(BaseEvent(
            event_type=EventType.TASK_CREATED,
            payload={"task_id": str(task.id)},
            trace_id=task.trace_id
        ))
        logger.info(f"Task {task.id} successfully enqueued to Celery broker with custom task_id.")

    async def cancel_task(self, task_id) -> None:
        """Отмена задачи в Celery"""
        tid_str = str(task_id)
        logger.info(f"Requested Celery cancellation of task: {tid_str}")
        
        # 1. Отзываем задачу в Celery (terminate=True прерывает выполнение)
        self.celery_app.control.revoke(tid_str, terminate=True)
        
        # 2. Обновляем статус задачи в БД и отправляем событие
        from core.database.session import AsyncSessionLocal
        from core.database.repository import TaskRepository
        
        async with AsyncSessionLocal() as session:
            repo = TaskRepository(session)
            task = await repo.get(tid_str)
            if task:
                task.status = TaskStatus.CANCELLED
                task.error = "Cancelled by user"
                if task.result is None:
                    task.result = {"variants": [], "image_url": None, "metadata": {}}
                task.result.setdefault("metadata", {})["lifecycle_state"] = "cancelled"
                await repo.update(task)
                await session.commit()
                
                await self._dispatcher.dispatch(BaseEvent(
                    event_type=EventType.TASK_FAILED,
                    payload={
                        "task_id": tid_str,
                        "error": task.error,
                        "preview_status": "cancelled",
                        "lifecycle_state": "cancelled"
                    },
                    trace_id=task.trace_id
                ))
                logger.info(f"Celery task {tid_str} cancelled and marked in DB.")


    async def start(self, executor_func) -> None:
        """
        В Celery-очереди обработка запускается внешним процессом воркера:
        `celery -A core.queue.celery_app worker`
        Веб-серверу FastAPI не нужно запускать локальный цикл обработки.
        """
        self._running = True
        logger.info("CeleryTaskQueue client started (fastapi works as publisher).")

    def stop(self) -> None:
        self._running = False
        logger.info("CeleryTaskQueue client stopped.")
