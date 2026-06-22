import time
from typing import Dict, Any, List, Tuple
from core.logging.logger import get_logger

logger = get_logger()

class BackpressureScheduler:
    """
    Queue orchestration & backpressure scheduler for RoomAI.
    Manages rate limits, dynamic traffic shaping, and balances requests between providers.
    """
    _instance = None

    def __init__(self, max_concurrent: int = 5, rate_limit_per_min: int = 60):
        self.max_concurrent = max_concurrent
        self.rate_limit_per_min = rate_limit_per_min
        
        self.active_jobs: int = 0
        self.request_timestamps: List[float] = []

    @classmethod
    def get_instance(cls) -> "BackpressureScheduler":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def acquire_execution_slot(self) -> Tuple[bool, str]:
        """
        Attempts to acquire a slot for execution.
        Implements rate limit checks and concurrency backpressure.
        """
        now = time.time()
        
        # 1. Clean timestamps older than 60 seconds
        self.request_timestamps = [t for t in self.request_timestamps if now - t < 60.0]
        
        # 2. Check global rate limit (Requests Per Minute)
        if len(self.request_timestamps) >= self.rate_limit_per_min:
            logger.warning("[Scheduler] Rate limit exceeded! Throttling incoming request.")
            return False, "Rate limit exceeded (backpressure)."
            
        # 3. Check concurrency limits (Active parallel runs)
        if self.active_jobs >= self.max_concurrent:
            logger.warning(f"[Scheduler] Concurrency limit ({self.max_concurrent}) reached. Queue is backpressured.")
            return False, "Concurrency limit reached. Request queued."
            
        # 4. Successful slot acquisition
        self.active_jobs += 1
        self.request_timestamps.append(now)
        logger.info(f"[Scheduler] Slot acquired. Concurrent active: {self.active_jobs}/{self.max_concurrent}")
        return True, "Success"

    def release_execution_slot(self) -> None:
        if self.active_jobs > 0:
            self.active_jobs -= 1
            logger.info(f"[Scheduler] Slot released. Concurrent active: {self.active_jobs}")
        else:
            self.active_jobs = 0
            
    def get_balanced_provider(self, preferred_provider: str) -> str:
        """
        Balances requests between Fal.ai and Replicate based on concurrency.
        If Fal.ai experiences high load, traffic is automatically shifted to Replicate.
        """
        if preferred_provider == "fal_ai" and self.active_jobs >= self.max_concurrent - 1:
            logger.info("[Scheduler] Balancing load. Rerouting traffic from Fal.ai to Replicate fallback.")
            return "replicate"
        return preferred_provider
