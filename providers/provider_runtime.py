import inspect
from typing import Protocol, Any, Dict
from core.logging.logger import get_logger

logger = get_logger()

class RuntimeProvider(Protocol):
    async def load(self) -> None:
        """Loads models/pipelines into memory (VRAM/RAM)."""
        ...

    async def unload(self) -> None:
        """Unloads models/pipelines from memory to free VRAM/RAM."""
        ...

    async def infer(self, **kwargs) -> Any:
        """Runs inference with the provider."""
        ...

    async def warmup(self) -> None:
        """Performs warmup inference to compile/cache models."""
        ...

    async def healthcheck(self) -> bool:
        """Checks if the provider is healthy and loaded correctly."""
        ...


class WrappedRuntimeProvider(RuntimeProvider):
    def __init__(self, provider_name: str, raw_provider: Any):
        self.name = provider_name
        self.provider = raw_provider
        self.is_loaded = False

    async def load(self) -> None:
        logger.info(f"Loading provider {self.name}...")
        # Check if the raw provider has a load/initialize method
        if hasattr(self.provider, "load"):
            if asyncio_is_coroutine(self.provider.load):
                await self.provider.load()
            else:
                self.provider.load()
        elif hasattr(self.provider, "initialize"):
            if asyncio_is_coroutine(self.provider.initialize):
                await self.provider.initialize()
            else:
                self.provider.initialize()
        self.is_loaded = True

    async def unload(self) -> None:
        logger.info(f"Unloading provider {self.name}...")
        if hasattr(self.provider, "unload"):
            if asyncio_is_coroutine(self.provider.unload):
                await self.provider.unload()
            else:
                self.provider.unload()
        self.is_loaded = False

    async def infer(self, **kwargs) -> Any:
        if not self.is_loaded:
            await self.load()
        # Delegate inference to the appropriate method
        method = None
        for candidate in ["infer", "generate", "inpaint", "segment", "predict", "estimate_depth", "run"]:
            if hasattr(self.provider, candidate):
                method = getattr(self.provider, candidate)
                break
        
        if not method:
            raise AttributeError(f"Raw provider {type(self.provider).__name__} does not have an inference method.")
        
        if inspect.iscoroutinefunction(method):
            return await method(**kwargs)
        return method(**kwargs)

    async def warmup(self) -> None:
        logger.info(f"Warming up provider {self.name}...")
        if hasattr(self.provider, "warmup"):
            if inspect.iscoroutinefunction(self.provider.warmup):
                await self.provider.warmup()
            else:
                self.provider.warmup()

    async def healthcheck(self) -> bool:
        if hasattr(self.provider, "healthcheck"):
            if inspect.iscoroutinefunction(self.provider.healthcheck):
                return await self.provider.healthcheck()
            return self.provider.healthcheck()
        return True


def asyncio_is_coroutine(func) -> bool:
    import inspect
    return inspect.iscoroutinefunction(func)
