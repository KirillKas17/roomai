from core.generation.gpu_scheduler import GPUScheduler
from core.logging.logger import get_logger

logger = get_logger()

class InferenceReservation:
    """
    Context manager to safely request and release a GPU execution token.
    Usage:
        async with InferenceReservation(task_id, is_preview):
            # Run GPU inference code
    """
    def __init__(self, task_id: str, is_preview: bool):
        self.task_id = task_id
        self.is_preview = is_preview
        self.token_id = None

    async def __aenter__(self):
        scheduler = GPUScheduler.get_instance()
        self.token_id = await scheduler.acquire_token(self.task_id, self.is_preview)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.token_id:
            scheduler = GPUScheduler.get_instance()
            await scheduler.release_token(self.token_id)
        # Propagate exceptions if any
        return False
