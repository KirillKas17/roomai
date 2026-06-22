import asyncio
import time
from datetime import datetime
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from core.database.models import OutboxEventDB
from core.database.session import AsyncSessionLocal
from core.logging.logger import get_logger

logger = get_logger()

class OutboxProcessor:
    def __init__(self, task_queue):
        self.task_queue = task_queue
        self._running = False

    async def start(self, interval: float = 1.0):
        self._running = True
        logger.info(f"Outbox processor started with interval {interval}s")
        while self._running:
            try:
                await self.process_events()
            except Exception as e:
                logger.error(f"Error in outbox processor loop: {e}")
            await asyncio.sleep(interval)

    def stop(self):
        self._running = False

    async def _fail_and_refund_task(self, task_id: str, session: AsyncSession):
        from core.database.models import Task as DBTask, UserSubscriptionDB
        from core.config.loader import get_config
        from core.cache.service import MemoryCache

        try:
            stmt = select(DBTask).where(DBTask.id == task_id).with_for_update()
            res = await session.execute(stmt)
            task = res.scalars().first()
            if task and task.status == "pending":
                task.status = "failed"
                task.error = "Task enqueuing failed (outbox delivery failure)."
                task.updated_at = datetime.utcnow()
                if task.result is None:
                    task.result = {}
                task.result.setdefault("metadata", {})["lifecycle_state"] = "failed"

                charged = task.result.get("metadata", {}).get("charged", False)
                is_refunded = task.is_refunded == 1

                if charged and not is_refunded and task.payload:
                    user_id = task.payload.get("user_id")
                    if user_id:
                        await session.execute(
                            update(UserSubscriptionDB)
                            .where(UserSubscriptionDB.user_id == user_id)
                            .values(free_generations_left=UserSubscriptionDB.free_generations_left + 1)
                        )
                        task.is_refunded = 1
                        task.result.setdefault("metadata", {})["is_refunded"] = True
                        await MemoryCache.get_instance().delete(f"user_sub:{user_id}")
                        logger.info(f"[OutboxRefund] Refunded 1 credit to user {user_id} due to enqueuing failure on task {task_id}")
        except Exception as e:
            logger.error(f"Outbox fail_and_refund_task failed: {e}")

    async def process_events(self):
        async with AsyncSessionLocal() as session:
            # 1. Fetch pending events with lock to prevent race conditions in multi-pod setup
            from sqlalchemy import and_, or_
            now = datetime.utcnow()
            stmt = (
                select(OutboxEventDB)
                .where(
                    and_(
                        OutboxEventDB.status == "pending",
                        or_(
                            OutboxEventDB.next_retry_at.is_(None),
                            OutboxEventDB.next_retry_at <= now
                        )
                    )
                )
                .limit(50)
                .with_for_update(skip_locked=True)
            )
            res = await session.execute(stmt)
            events = res.scalars().all()
            if not events:
                return

        logger.info(f"Outbox: Processing {len(events)} pending events")

        for event in events:
            async with AsyncSessionLocal() as session:
                stmt = select(OutboxEventDB).where(OutboxEventDB.id == event.id).with_for_update()
                res = await session.execute(stmt)
                db_event = res.scalars().first()
                if not db_event or db_event.status != "pending":
                    continue

                from core.database.repository import TaskRepository
                repo = TaskRepository(session)

                try:
                    if db_event.event_type == "TASK_ENQUEUE":
                        task_id = db_event.payload.get("task_id")
                        task = await repo.get(task_id)
                        if task:
                            try:
                                await self.task_queue.enqueue(task)
                                logger.info(f"Outbox: Successfully enqueued task {task_id}")
                                
                                db_event.status = "sent"
                                db_event.processed_at = datetime.utcnow()
                                await session.commit()
                            except Exception as queue_exc:
                                logger.error(f"Outbox: Failed to enqueue task {task_id} to queue, rolling back: {queue_exc}")
                                await session.rollback()
                                
                                async with AsyncSessionLocal() as fail_session:
                                    fail_stmt = select(OutboxEventDB).where(OutboxEventDB.id == event.id).with_for_update()
                                    fail_res = await fail_session.execute(fail_stmt)
                                    fail_event = fail_res.scalars().first()
                                    if fail_event:
                                        fail_event.retry_count += 1
                                        if fail_event.retry_count > 10:
                                            fail_event.status = "failed"
                                            await self._fail_and_refund_task(task_id, fail_session)
                                        else:
                                            fail_event.status = "pending"
                                            from datetime import timedelta
                                            backoff_seconds = min(15.0, 1.0 * (1.5 ** fail_event.retry_count))
                                            fail_event.next_retry_at = datetime.utcnow() + timedelta(seconds=backoff_seconds)
                                        await fail_session.commit()
                        else:
                            logger.warning(f"Outbox: Task {task_id} not found for event {db_event.id}")
                            db_event.status = "failed"
                            await session.commit()
                    else:
                        logger.warning(f"Outbox: Unknown event type {db_event.event_type}")
                        db_event.status = "failed"
                        await session.commit()

                except Exception as e:
                    logger.error(f"Outbox: Failed to process event {db_event.id}: {e}")
                    try:
                        await session.rollback()
                        async with AsyncSessionLocal() as fail_session:
                            fail_stmt = select(OutboxEventDB).where(OutboxEventDB.id == event.id).with_for_update()
                            fail_res = await fail_session.execute(fail_stmt)
                            fail_event = fail_res.scalars().first()
                            if fail_event:
                                fail_event.retry_count += 1
                                if fail_event.retry_count > 10:
                                    fail_event.status = "failed"
                                    task_id = db_event.payload.get("task_id") if db_event else None
                                    if task_id:
                                        await self._fail_and_refund_task(task_id, fail_session)
                                else:
                                    fail_event.status = "pending"
                                    from datetime import timedelta
                                    backoff_seconds = min(15.0, 1.0 * (1.5 ** fail_event.retry_count))
                                    fail_event.next_retry_at = datetime.utcnow() + timedelta(seconds=backoff_seconds)
                                await fail_session.commit()
                    except Exception as commit_exc:
                        logger.error(f"Outbox: Failed to rollback event status in DB: {commit_exc}")
