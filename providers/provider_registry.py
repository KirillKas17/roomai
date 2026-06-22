from typing import Dict, Optional, List, Any
from providers.provider_runtime import RuntimeProvider, WrappedRuntimeProvider
from core.logging.logger import get_logger

logger = get_logger()

class RuntimeProviderRegistry:
    _instance: Optional['RuntimeProviderRegistry'] = None

    def __init__(self):
        self._providers: Dict[str, RuntimeProvider] = {}

    @classmethod
    def get_instance(cls) -> 'RuntimeProviderRegistry':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def register(self, name: str, provider: Any) -> None:
        # Wrap any provider in WrappedRuntimeProvider to enforce async protocol
        if not isinstance(provider, WrappedRuntimeProvider):
            provider = WrappedRuntimeProvider(name, provider)
            
        self._providers[name] = provider
        logger.info(f"Registered RuntimeProvider: {name}")

    def get(self, name: str) -> RuntimeProvider:
        if name not in self._providers:
            raise KeyError(f"RuntimeProvider with name '{name}' is not registered.")
        return self._providers[name]

    def list_providers(self) -> List[str]:
        return list(self._providers.keys())

    async def load_all(self) -> None:
        for name, provider in self._providers.items():
            await provider.load()

    async def unload_all(self) -> None:
        for name, provider in self._providers.items():
            await provider.unload()
