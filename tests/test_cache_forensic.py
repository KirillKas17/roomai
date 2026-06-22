import pytest
import asyncio
import time
from unittest.mock import AsyncMock, MagicMock
from core.cache.service import MemoryCache
from core.config.manager import ConfigManager

@pytest.mark.asyncio
async def test_cache_local_operations():
    """
    Проверяет базовые операции GET, SET, DELETE в локальном режиме (без Redis).
    """
    # Гарантируем, что Redis отключен
    config = ConfigManager.get_instance()
    config.config.setdefault("redis", {})["enabled"] = False
    
    cache = MemoryCache(ttl=2)
    
    # Запись
    await cache.set("test_key", "test_value")
    
    # Чтение
    val = await cache.get("test_key")
    assert val == "test_value"
    
    # Удаление
    await cache.delete("test_key")
    val_after_delete = await cache.get("test_key")
    assert val_after_delete is None

@pytest.mark.asyncio
async def test_cache_ttl_expiration():
    """
    Проверяет, что записи с истекшим TTL автоматически удаляются.
    """
    config = ConfigManager.get_instance()
    config.config.setdefault("redis", {})["enabled"] = False
    
    # Создаем кэш с TTL = 1 секунда
    cache = MemoryCache(ttl=1)
    
    await cache.set("expiring_key", "val")
    
    # Читаем сразу — должно быть на месте
    assert await cache.get("expiring_key") == "val"
    
    # Ждем 1.2 секунды
    await asyncio.sleep(1.2)
    
    # Должно вернуть None
    assert await cache.get("expiring_key") is None

@pytest.mark.asyncio
async def test_cache_cleanup_method():
    """
    Проверяет ручной вызов метода cleanup() для очистки устаревших записей в локальном кэше.
    """
    config = ConfigManager.get_instance()
    config.config.setdefault("redis", {})["enabled"] = False
    
    cache = MemoryCache(ttl=1)
    
    await cache.set("k1", "v1")
    await cache.set("k2", "v2", ttl=5) # Эта запись не должна истечь
    
    await asyncio.sleep(1.1)
    
    # Вызываем cleanup
    cache.cleanup()
    
    # k1 должна быть удалена из словаря, k2 должна остаться
    assert "k1" not in cache._local_cache
    assert "k2" in cache._local_cache
    assert await cache.get("k2") == "v2"

@pytest.mark.asyncio
async def test_cache_redis_fallback_on_error():
    """
    Проверяет, что при сбоях Redis кэш автоматически делает fallback в локальный кэш,
    не выбрасывая исключения наружу.
    """
    config = ConfigManager.get_instance()
    config.config.setdefault("redis", {})["enabled"] = True
    config.config.setdefault("redis", {})["url"] = "redis://nonexistent_host:6379/0"
    
    # Создаем экземпляр MemoryCache
    cache = MemoryCache(ttl=10)
    
    # Имитируем падение Redis методов
    mock_redis = MagicMock()
    mock_redis.set = AsyncMock(side_effect=Exception("Connection lost"))
    mock_redis.get = AsyncMock(side_effect=Exception("Connection lost"))
    cache._redis = mock_redis
    
    # Запись не должна упасть, а должна сохраниться в локальный кэш-fallback
    await cache.set("fallback_key", "fallback_val")
    
    # Чтение также не должно упасть и должно вернуть значение из локального кэша
    val = await cache.get("fallback_key")
    assert val == "fallback_val"
