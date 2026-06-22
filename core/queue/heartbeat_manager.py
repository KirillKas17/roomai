import asyncio
from typing import Optional
from core.database.session import AsyncSessionLocal
from core.queue.task_claiming import TaskClaimingManager
from core.logging.logger import get_logger

logger = get_logger()

class HeartbeatManager:
    def __init__(self, worker_id: str, interval_seconds: float = 5.0, cleanup_interval_seconds: float = 15.0):
        self.worker_id = worker_id
        self.interval_seconds = interval_seconds
        self.cleanup_interval_seconds = cleanup_interval_seconds
        self._task: Optional[asyncio.Task] = None
        self._running = False

    async def start(self, metadata: Optional[dict] = None):
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop(metadata))
        logger.info(f"[HeartbeatManager] Started for worker {self.worker_id}")

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info(f"[HeartbeatManager] Stopped for worker {self.worker_id}")

    async def _loop(self, metadata: Optional[dict] = None):
        last_cleanup = 0.0
        while self._running:
            try:
                # Send heartbeat
                async with AsyncSessionLocal() as session:
                    await TaskClaimingManager.heartbeat_worker(self.worker_id, session, metadata)
                    
                    # Periodic stale worker detection
                    now = asyncio.get_event_loop().time()
                    if now - last_cleanup >= self.cleanup_interval_seconds:
                        await TaskClaimingManager.detect_stale_workers(session)
                        last_cleanup = now
                        
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[HeartbeatManager] Error in heartbeat loop: {e}")
                
            await asyncio.sleep(self.interval_seconds)
