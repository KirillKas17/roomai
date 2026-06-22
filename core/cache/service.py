import time
import json
from typing import Any, Optional
from core.logging.logger import get_logger
from core.config.manager import ConfigManager

logger = get_logger()

class MemoryCache:
    _instance: Optional['MemoryCache'] = None

    def __init__(self, ttl: int = 3600):
        config = ConfigManager.get_instance()
        self.redis_enabled = config.get("redis.enabled", False)
        self.redis_url = config.get("redis.url", "redis://localhost:6379/0")
        self._redis = None
        self._local_cache: dict[str, dict[str, Any]] = {}
        self.ttl = ttl

        if self.redis_enabled:
            try:
                import redis.asyncio as aioredis
                self._redis = aioredis.from_url(
                    self.redis_url,
                    decode_responses=True,
                    socket_timeout=1.0
                )
                logger.info(f"MemoryCache initialized with Redis: {self.redis_url}")
            except Exception as e:
                logger.error(f"Failed to connect to Redis: {e}. Falling back to local memory.")
                self._redis = None

    @classmethod
    def get_instance(cls) -> 'MemoryCache':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def set(self, key: str, value: Any, ttl: int | None = None):
        expiry_seconds = ttl or self.ttl

        if self._redis:
            try:
                # Serialize complex objects to JSON
                if isinstance(value, (dict, list)):
                    val_str = json.dumps(value)
                else:
                    val_str = str(value)
                await self._redis.set(key, val_str, ex=expiry_seconds)
                return
            except Exception as e:
                logger.warning(f"Redis set failed for {key}: {e}")

        # Local fallback
        expiry_time = time.time() + expiry_seconds
        self._local_cache[key] = {"value": value, "expiry": expiry_time}
        logger.debug(f"Local Cache set: {key}")

    async def get(self, key: str) -> Any | None:
        if self._redis:
            try:
                val = await self._redis.get(key)
                if val is None:
                    return None
                try:
                    return json.loads(val)
                except (json.JSONDecodeError, TypeError):
                    return val
            except Exception as e:
                logger.warning(f"Redis get failed for {key}: {e}")

        # Local fallback
        if key not in self._local_cache:
            return None

        entry = self._local_cache[key]
        if time.time() > entry["expiry"]:
            del self._local_cache[key]
            return None

        return entry["value"]

    async def delete(self, key: str):
        if self._redis:
            try:
                await self._redis.delete(key)
            except Exception:
                pass
        if key in self._local_cache:
            del self._local_cache[key]

    def cleanup(self):
        """Only cleans local cache. Redis handles expiry automatically."""
        now = time.time()
        expired = [k for k, v in self._local_cache.items() if now > v["expiry"]]
        for k in expired:
            del self._local_cache[k]
        if expired:
            logger.info(f"Local Cache cleaned up: {len(expired)} items removed.")
