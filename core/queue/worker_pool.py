import asyncio
from collections.abc import Callable

from api.dto.models import TaskDTO, TaskStatus
from core.logging.logger import get_logger

logger = get_logger()

class WorkerPool:
    def __init__(self, num_workers: int = 1):
        self.num_workers = num_workers
        self._queue: asyncio.Queue[TaskDTO] = asyncio.Queue()
        self._workers: list[asyncio.Task] = []
        self._running = False

    async def start(self, executor_func: Callable[[TaskDTO], asyncio.Future]):
        self._running = True
        for i in range(self.num_workers):
            worker = asyncio.create_task(self._worker_loop(i, executor_func))
            self._workers.append(worker)
        logger.info(f"Worker pool started with {self.num_workers} workers.")

    async def _worker_loop(self, worker_id: int, executor_func: Callable):
        while self._running:
            task = await self._queue.get()
            logger.info(f"Worker {worker_id} picking up task {task.id}")
            try:
                await executor_func(task)
            except Exception as e:
                logger.error(f"Worker {worker_id} failed on task {task.id}: {e}")
                task.status = TaskStatus.FAILED
                task.error = str(e)
            finally:
                self._queue.task_done()

    async def submit(self, task: TaskDTO):
        await self._queue.put(task)
        logger.debug(f"Task {task.id} submitted to worker pool.")

    def stop(self):
        self._running = False
        for w in self._workers:
            w.cancel()
        logger.info("Worker pool stopped.")
