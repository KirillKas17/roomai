import asyncio
import time
import uuid
from typing import Dict, Optional, List, Tuple
from core.logging.logger import get_logger

logger = get_logger()

class GPUScheduler:
    _instance: Optional['GPUScheduler'] = None

    def __init__(self, starvation_timeout_seconds: float = 10.0):
        self.starvation_timeout_seconds = starvation_timeout_seconds
        self._gpu_lock = asyncio.Lock()
        self._current_token: Optional[str] = None
        self._current_task_id: Optional[str] = None
        
        # Pending requests: list of tuples (priority, timestamp, task_id, future)
        self._pending_requests: List[Tuple[float, float, str, asyncio.Future]] = []
        self._scheduler_task: Optional[asyncio.Task] = None
        self._running = False
        
        self.start()

    @classmethod
    def get_instance(cls) -> 'GPUScheduler':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def start(self):
        if self._running:
            return
        self._running = True
        self._scheduler_task = asyncio.create_task(self._schedule_loop())
        logger.info("[GPUScheduler] Started GPU priority scheduler loop.")

    async def stop(self):
        self._running = False
        if self._scheduler_task:
            self._scheduler_task.cancel()
            try:
                await self._scheduler_task
            except asyncio.CancelledError:
                pass
        logger.info("[GPUScheduler] Stopped GPU priority scheduler loop.")

    async def acquire_token(self, task_id: str, is_preview: bool) -> str:
        """
        Requests a GPU execution token.
        Previews have high priority (1.0), final renders have low priority (2.0).
        Returns token UUID once acquired.
        """
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        
        # Initial priority
        priority = 1.0 if is_preview else 2.0
        timestamp = time.time()
        
        logger.info(
            f"[GPUScheduler] Task {task_id} requested GPU token. "
            f"Preview: {is_preview}, Priority: {priority}"
        )
        
        self._pending_requests.append((priority, timestamp, task_id, future))
        
        # Wait until scheduler resolves this future
        return await future

    async def release_token(self, token_id: str) -> None:
        """Releases the GPU execution token."""
        if self._current_token == token_id:
            logger.info(f"[GPUScheduler] Released GPU token {token_id} (Task: {self._current_task_id})")
            self._current_token = None
            self._current_task_id = None
            if self._gpu_lock.locked():
                self._gpu_lock.release()

    async def _schedule_loop(self):
        while self._running:
            try:
                await asyncio.sleep(0.05)
                
                if not self._pending_requests:
                    continue
                    
                # 1. Apply Starvation Prevention: check waiting times (runs even if GPU is locked)
                now = time.time()
                updated_requests = []
                for priority, ts, task_id, fut in self._pending_requests:
                    if fut.cancelled():
                        continue
                        
                    waiting_time = now - ts
                    current_priority = priority
                    if waiting_time > self.starvation_timeout_seconds and priority > 0.0:
                        # Promote to highest priority (0.0) to prevent starvation
                        current_priority = 0.0
                        logger.warning(
                            f"[GPUScheduler] Task {task_id} has been waiting for {waiting_time:.1f}s. "
                            f"Promoting to priority 0.0 (Starvation Prevention)."
                        )
                    updated_requests.append((current_priority, ts, task_id, fut))
                
                self._pending_requests = updated_requests
                if not self._pending_requests:
                    continue
                    
                # If GPU is currently busy, do not grant next token yet
                if self._gpu_lock.locked():
                    continue
                    
                # 2. Sort requests by priority (ascending), then timestamp (ascending)
                self._pending_requests.sort(key=lambda r: (r[0], r[1]))
                
                # 3. Take the highest priority request and acquire lock
                priority, ts, task_id, future = self._pending_requests.pop(0)
                
                await self._gpu_lock.acquire()
                token_id = str(uuid.uuid4())
                self._current_token = token_id
                self._current_task_id = task_id
                
                logger.info(
                    f"[GPUScheduler] Granted GPU token {token_id} to Task {task_id} "
                    f"(Priority: {priority}, Waited: {now - ts:.1f}s)"
                )
                
                future.set_result(token_id)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[GPUScheduler] Error in scheduler loop: {e}", exc_info=True)
                await asyncio.sleep(0.5)
