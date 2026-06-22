from abc import ABC, abstractmethod
from api.dto.models import TaskDTO


class BaseTaskQueue(ABC):
    @abstractmethod
    async def enqueue(self, task: TaskDTO) -> None:
        """
        Enqueue a task for execution.
        """
        pass

    @abstractmethod
    async def start(self, executor_func) -> None:
        """
        Start the queue processing loop.
        """
        pass

    @abstractmethod
    def stop(self) -> None:
        """
        Stop the queue processing loop.
        """
        pass

    @abstractmethod
    async def cancel_task(self, task_id) -> None:
        """
        Cancel a task by ID.
        """
        pass

