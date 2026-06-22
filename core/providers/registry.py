from enum import Enum
from typing import Any, Optional

from core.logging.logger import get_logger

logger = get_logger()

class ProviderType(str, Enum):
    GENERATION = "generation"
    VISION = "vision"
    LLM = "llm"
    STORAGE = "storage"

class ProviderRegistry:
    _instance: Optional['ProviderRegistry'] = None

    def __init__(self):
        self._providers: dict[ProviderType, dict[str, Any]] = {
            t: {} for t in ProviderType
        }
        self._default_providers: dict[ProviderType, str] = {}

    @classmethod
    def get_instance(cls) -> 'ProviderRegistry':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def register(self, p_type: ProviderType, name: str, instance: Any, is_default: bool = False):
        self._providers[p_type][name] = instance
        if is_default or name not in self._default_providers:
            self._default_providers[p_type] = name
        logger.info(f"Registered {p_type} provider: {name}")

        # Integration with RuntimeProviderRegistry for VRAM orchestration
        try:
            from providers.provider_registry import RuntimeProviderRegistry
            runtime_registry = RuntimeProviderRegistry.get_instance()
            # If the provider has load/unload or is a known heavy runtime provider,
            # we register it in the runtime registry as well.
            if hasattr(instance, "load") or hasattr(instance, "unload"):
                runtime_registry.register(name, instance)
        except ImportError:
            pass # RuntimeProviderRegistry might not be available in all contexts

    def get(self, p_type: ProviderType, name: str | None = None) -> Any:
        target_name = name or self._default_providers.get(p_type)
        if not target_name:
            raise ValueError(f"No default provider registered for {p_type}")

        provider = self._providers[p_type].get(target_name)
        if not provider:
            raise ValueError(f"Provider {target_name} not found for type {p_type}")

        return provider

    def list_providers(self, p_type: ProviderType) -> list[str]:
        return list(self._providers[p_type].keys())

    def check_health(self) -> dict[str, bool]:
        # Basic health check implementation
        results = {}
        for p_type, providers in self._providers.items():
            for name, _instance in providers.items():
                # In real scenario, call instance.ping() or similar
                results[f"{p_type}:{name}"] = True
        return results
