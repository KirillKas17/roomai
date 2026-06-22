from typing import Any
from api.dto.models import TaskDTO, TaskStatus
from core.events.dispatcher import get_dispatcher
from core.pipeline.executor import PipelineExecutor
from core.logging.logger import get_logger

logger = get_logger()

class DistributedExecutor:
    def __init__(self, session_factory: Any = None):
        self.dispatcher = get_dispatcher()
        self.session_factory = session_factory

    async def execute_task(self, task: TaskDTO) -> None:
        """
        Executes a task using the PipelineExecutor.
        Captures trace_id, logs lineage, and updates execution context.
        """
        trace_id = task.trace_id or f"trace-{task.id}"
        logger.info(
            f"[DistributedExecutor] Starting execution for Task {task.id}. "
            f"Trace ID: {trace_id}. Retry count: {task.payload.params.get('retry_count', 0) if task.payload else 0}"
        )
        
        executor = PipelineExecutor(dispatcher=self.dispatcher, session_factory=self.session_factory)
        
        try:
            # Run the actual pipeline executor
            await executor.execute(task)
            logger.info(f"[DistributedExecutor] Completed execution for Task {task.id}. Status: {task.status}")
        except Exception as e:
            logger.error(f"[DistributedExecutor] Unhandled exception executing Task {task.id}: {e}", exc_info=True)
            task.status = TaskStatus.FAILED
            task.error = str(e)
            raise
