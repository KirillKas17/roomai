import asyncio
import os
import sys
import uuid
from typing import Optional
from core.database.session import AsyncSessionLocal
from core.queue.task_claiming import TaskClaimingManager
from core.queue.heartbeat_manager import HeartbeatManager
from core.queue.distributed_executor import DistributedExecutor
from core.logging.logger import get_logger
from api.dto.models import TaskStatus

logger = get_logger()

class WorkerRuntime:
    def __init__(self, worker_id: Optional[str] = None, poll_interval: float = 1.0):
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.poll_interval = poll_interval
        self.heartbeat_manager = HeartbeatManager(self.worker_id)
        self.executor = DistributedExecutor()
        self._running = False
        self._active_task_id: Optional[str] = None

    async def start(self):
        self._running = True
        
        # Start background heartbeat updates and cleanup
        await self.heartbeat_manager.start(metadata={"pid": os.getpid(), "os": sys.platform})
        
        logger.info(f"[WorkerRuntime] Worker {self.worker_id} started polling for tasks.")
        
        try:
            while self._running:
                # 1. Try to claim a task from the database
                async with AsyncSessionLocal() as session:
                    task = await TaskClaimingManager.claim_task(self.worker_id, session, lease_duration_seconds=300)
                
                if task:
                    self._active_task_id = str(task.id)
                    logger.info(f"[WorkerRuntime] Claimed Task {task.id} successfully.")
                    
                    try:
                        # 2. Execute task through DistributedExecutor
                        await self.executor.execute_task(task)
                    except Exception as e:
                        logger.error(f"[WorkerRuntime] Task {task.id} execution failed with error: {e}")
                        # Update task in DB to FAILED
                        async with AsyncSessionLocal() as session:
                            from core.database.models import Task as DBTask
                            from sqlalchemy import select
                            result = await session.execute(select(DBTask).where(DBTask.id == str(task.id)))
                            db_task = result.scalars().first()
                            if db_task and db_task.status == TaskStatus.PROCESSING.value:
                                db_task.status = TaskStatus.FAILED.value
                                db_task.error = str(e)
                                await session.commit()
                    finally:
                        self._active_task_id = None
                else:
                    # 3. No tasks available, wait before polling again
                    await asyncio.sleep(self.poll_interval)
                    
        except asyncio.CancelledError:
            logger.info(f"[WorkerRuntime] Worker {self.worker_id} polling cancelled.")
        except Exception as e:
            logger.error(f"[WorkerRuntime] Fatal error in worker loop: {e}", exc_info=True)
        finally:
            await self.stop()

    async def stop(self):
        self._running = False
        await self.heartbeat_manager.stop()
        
        # Release currently leased task if stopped abruptly
        if self._active_task_id:
            logger.warning(f"[WorkerRuntime] Stopping worker with active task {self._active_task_id}. Releasing lease.")
            async with AsyncSessionLocal() as session:
                await TaskClaimingManager.release_task(self._active_task_id, session)
                
        logger.info(f"[WorkerRuntime] Worker {self.worker_id} stopped.")

async def main():
    worker = WorkerRuntime()
    await worker.start()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
