import os
from typing import Any

import yaml
from pydantic_settings import BaseSettings

from core.config.manager import ConfigManager

class Settings(BaseSettings):
    @property
    def config_dict(self) -> dict[str, Any]:
        return ConfigManager.get_instance().config

    def get(self, path: str, default: Any = None) -> Any:
        # Prioritize ConfigManager as it handles env vars and production enforcement
        return ConfigManager.get_instance().get(path, default)

    @classmethod
    def get_instance(cls) -> "ConfigManager":
        return ConfigManager.get_instance()


_settings: Settings | None = None


def load_config(config_path: str = "config.yaml") -> Settings:
    global _settings
    if _settings is None:
        # ConfigManager is already loaded at import time (module-level singleton).
        # We only need to ensure the yaml is parsed if it hasn't been yet.
        if not os.path.isabs(config_path):
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            config_path = os.path.join(base_dir, config_path)
        # Force ConfigManager to be initialized (it self-loads config.yaml on get_instance())
        ConfigManager.get_instance()
        _settings = Settings()
    return _settings



def get_config() -> Settings:
    if _settings is None:
        return load_config()
    return _settings
