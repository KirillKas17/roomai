import abc
import asyncio
import json
from typing import Any, List, Optional, Protocol, Tuple, Dict
from core.logging.logger import get_logger
from core.config.loader import get_config
from core.database.session import AsyncSessionLocal
from core.database.repositories.event_repository import EventRepository

logger = get_logger()


class EventBusAdapter(Protocol):
    async def publish(self, channel: str, message: str) -> int:
        """Publishes a message to the specified channel and returns its sequence ID."""
        ...

    async def subscribe(self, channel: str) -> Any:
        """Subscribes to the specified channel and returns a subscription queue or iterator."""
        ...

    async def unsubscribe(self, channel: str, queue: Any) -> None:
        """Unsubscribes from the specified channel."""
        ...

    async def replay(self, channel: str, from_seq_id: int) -> List[Tuple[int, str]]:
        """Replays events on the channel starting from the given sequence ID."""
        ...

    async def acknowledge(self, channel: str, event_seq_id: int) -> None:
        """Acknowledges delivery or processing of an event."""
        ...


class BaseEventBus(abc.ABC, EventBusAdapter):
    pass


class InMemoryEventBus(BaseEventBus):
    def __init__(self):
        self._subscribers: Dict[str, List[asyncio.Queue]] = {}
        self._history: Dict[str, List[Tuple[int, str]]] = {}
        self._counters: Dict[str, int] = {}
        self._lock = asyncio.Lock()

    async def publish(self, channel: str, message: str) -> int:
        async with self._lock:
            # Generate next seq_id
            seq_id = self._counters.get(channel, 0) + 1
            self._counters[channel] = seq_id

            # Save to history for replay
            self._history.setdefault(channel, []).append((seq_id, message))

            # Dispatch to subscribers
            payload = json.dumps({"seq_id": seq_id, "message": message})
            if channel in self._subscribers:
                for queue in self._subscribers[channel]:
                    await queue.put(payload)

        logger.debug(f"[InMemory EventBus] Published to '{channel}' [seq={seq_id}]: {message}")
        return seq_id

    async def subscribe(self, channel: str) -> asyncio.Queue:
        queue = asyncio.Queue()
        async with self._lock:
            self._subscribers.setdefault(channel, []).append(queue)
        logger.debug(f"[InMemory EventBus] Subscribed to channel '{channel}'")
        return queue

    async def unsubscribe(self, channel: str, queue: asyncio.Queue) -> None:
        async with self._lock:
            if channel in self._subscribers:
                try:
                    self._subscribers[channel].remove(queue)
                except ValueError:
                    pass
                if not self._subscribers[channel]:
                    del self._subscribers[channel]
        logger.debug(f"[InMemory EventBus] Unsubscribed from channel '{channel}'")

    async def replay(self, channel: str, from_seq_id: int) -> List[Tuple[int, str]]:
        async with self._lock:
            history = self._history.get(channel, [])
            return [evt for evt in history if evt[0] >= from_seq_id]

    async def acknowledge(self, channel: str, event_seq_id: int) -> None:
        logger.debug(f"[InMemory EventBus] Acknowledged seq={event_seq_id} on '{channel}'")


class PostgreSQLEventBus(BaseEventBus):
    """Event bus using PostgreSQL/SQLite table with optional reconnect recovery."""
    def __init__(self):
        self._subscribers: Dict[str, List[asyncio.Queue]] = {}
        self._lock = asyncio.Lock()
        self._poll_task: Optional[asyncio.Task] = None
        self._last_polled_ids: Dict[str, int] = {}

    async def publish(self, channel: str, message: str) -> int:
        async with AsyncSessionLocal() as session:
            repo = EventRepository(session)
            seq_id = await repo.add_event(channel, message)

        logger.debug(f"[PostgreSQL EventBus] Published to '{channel}' [seq={seq_id}]: {message}")

        # Notify local subscribers immediately
        payload = json.dumps({"seq_id": seq_id, "message": message})
        async with self._lock:
            if channel in self._subscribers:
                for queue in self._subscribers[channel]:
                    await queue.put(payload)
        return seq_id


    async def subscribe(self, channel: str) -> asyncio.Queue:
        queue = asyncio.Queue()
        async with self._lock:
            self._subscribers.setdefault(channel, []).append(queue)

        # Start DB poller if not started (to simulate cross-process LISTEN/NOTIFY or queue backup)
        if self._poll_task is None or self._poll_task.done():
            self._poll_task = asyncio.create_task(self._poll_db_loop())

        logger.debug(f"[PostgreSQL EventBus] Subscribed to channel '{channel}'")
        return queue

    async def unsubscribe(self, channel: str, queue: asyncio.Queue) -> None:
        async with self._lock:
            if channel in self._subscribers:
                try:
                    self._subscribers[channel].remove(queue)
                except ValueError:
                    pass
                if not self._subscribers[channel]:
                    del self._subscribers[channel]
        logger.debug(f"[PostgreSQL EventBus] Unsubscribed from channel '{channel}'")

    async def replay(self, channel: str, from_seq_id: int) -> List[Tuple[int, str]]:
        async with AsyncSessionLocal() as session:
            repo = EventRepository(session)
            return await repo.get_events_from_seq(channel, from_seq_id)

    async def acknowledge(self, channel: str, event_seq_id: int) -> None:
        logger.debug(f"[PostgreSQL EventBus] Acknowledged seq={event_seq_id} on '{channel}'")

    async def _poll_db_loop(self):
        logger.info("[PostgreSQL EventBus] Starting database event poller...")
        try:
            while True:
                await asyncio.sleep(0.5)
                async with self._lock:
                    channels = list(self._subscribers.keys())

                for chan in channels:
                    last_id = self._last_polled_ids.get(chan, 0)
                    events = await self.replay(chan, last_id + 1)
                    for seq_id, msg in events:
                        self._last_polled_ids[chan] = seq_id
                        payload = json.dumps({"seq_id": seq_id, "message": msg})
                        async with self._lock:
                            if chan in self._subscribers:
                                for queue in self._subscribers[chan]:
                                    await queue.put(payload)
        except asyncio.CancelledError:
            logger.info("[PostgreSQL EventBus] Database event poller stopped.")
        except Exception as e:
            logger.error(f"[PostgreSQL EventBus] Error in poller loop: {e}")


class RedisEventBus(BaseEventBus):
    """Future Redis Event Bus with PostgreSQL fallback for ordered replay."""
    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 0):
        self.host = host
        self.port = port
        self.db = db
        self.redis_client = None

    def connect(self):
        try:
            import redis.asyncio as aioredis
            self.redis_client = aioredis.Redis(host=self.host, port=self.port, db=self.db, decode_responses=True)
            logger.info(f"[Redis EventBus] Connected to Redis at {self.host}:{self.port}")
        except Exception as e:
            logger.error(f"[Redis EventBus] Failed to initialize Redis client: {e}")
            raise

    async def publish(self, channel: str, message: str) -> int:
        if self.redis_client is None:
            self.connect()

        # Save to database to support ordered replay and sequence IDs
        async with AsyncSessionLocal() as session:
            repo = EventRepository(session)
            seq_id = await repo.add_event(channel, message)

        payload = json.dumps({"seq_id": seq_id, "message": message})
        try:
            # Publish event to Redis
            await self.redis_client.publish(channel, payload)
            logger.debug(f"[Redis EventBus] Published to '{channel}' [seq={seq_id}]: {message}")
        except Exception as e:
            logger.error(f"[Redis EventBus] Publish failed: {e}")

        return seq_id

    async def subscribe(self, channel: str) -> Any:
        if self.redis_client is None:
            self.connect()
        try:
            pubsub = self.redis_client.pubsub()
            await pubsub.subscribe(channel)
            logger.debug(f"[Redis EventBus] Subscribed to Redis channel '{channel}'")
            return pubsub
        except Exception as e:
            logger.error(f"[Redis EventBus] Subscription failed: {e}")
            raise

    async def unsubscribe(self, channel: str, pubsub: Any) -> None:
        try:
            await pubsub.unsubscribe(channel)
            logger.debug(f"[Redis EventBus] Unsubscribed from Redis channel '{channel}'")
        except Exception as e:
            logger.error(f"[Redis EventBus] Unsubscription failed: {e}")

    async def replay(self, channel: str, from_seq_id: int) -> List[Tuple[int, str]]:
        # Fallback to PostgreSQLEventBus or internal history
        logger.warning("[Redis EventBus] Replay requested, falling back to PostgreSQL/SQLite storage.")
        async with AsyncSessionLocal() as session:
            repo = EventRepository(session)
            return await repo.get_events_from_seq(channel, from_seq_id)

    async def acknowledge(self, channel: str, event_seq_id: int) -> None:
        logger.debug(f"[Redis EventBus] Acknowledged seq={event_seq_id} on '{channel}'")


_event_bus_instance: BaseEventBus | None = None

def get_event_bus() -> BaseEventBus:
    global _event_bus_instance
    if _event_bus_instance is None:
        config = get_config()
        # FORCE RedisEventBus for Production Reliability
        # We only use InMemoryEventBus if explicitly in dev AND redis is not available
        bus_type = config.get("event_bus.type", "redis")

        if bus_type == "redis":
            redis_host = config.get("redis.host", "localhost")
            redis_port = config.get("redis.port", 6379)
            try:
                bus = RedisEventBus(host=redis_host, port=redis_port)
                bus.connect()
                _event_bus_instance = bus
                logger.info("[EventBus] Initialized Production RedisEventBus.")
            except Exception as e:
                if config.get("app.env") == "production":
                    logger.critical(f"[EventBus] Redis connection failed in PRODUCTION: {e}")
                    raise
                logger.warning(f"[EventBus] Redis connection failed ({e}). Falling back to InMemoryEventBus.")
                _event_bus_instance = InMemoryEventBus()
        elif bus_type == "postgres":
            logger.info("[EventBus] Initializing PostgreSQLEventBus (Legacy Fallback).")
            _event_bus_instance = PostgreSQLEventBus()
        else:
            _event_bus_instance = InMemoryEventBus()

    return _event_bus_instance
