import os
from typing import Any, Optional

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()

from core.logging.logger import get_logger

logger = get_logger()


class AppFeatures(BaseModel):
    semantic_analysis: bool = True
    controlnet: bool = True
    sam_segmentation: bool = True
    mock_mode: bool = False
    minimal_pipeline_debug: bool = False


class ConfigManager:
    _instance: Optional['ConfigManager'] = None

    def __init__(self, env: str = "local"):
        self.env = env
        self.config: dict[str, Any] = {}
        self.features = AppFeatures()
        self._load_all()

    @property
    def config_dict(self) -> dict[str, Any]:
        return self.config

    def set(self, key: str, value: Any) -> None:
        parts = key.split(".")
        target = self.config
        for part in parts[:-1]:
            target = target.setdefault(part, {})
        target[parts[-1]] = value

    @classmethod
    def get_instance(cls) -> 'ConfigManager':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load_all(self):
        # 1. Load base config
        base_path = "config.yaml"
        if os.path.exists(base_path):
            with open(base_path, encoding="utf-8") as f:
                self.config = yaml.safe_load(f) or {}

        # 2. Load env-specific config (e.g., config_prod.yaml)
        env_path = f"config_{self.env}.yaml"
        if os.path.exists(env_path):
            with open(env_path, encoding="utf-8") as f:
                env_config = yaml.safe_load(f) or {}
                self._deep_merge(self.config, env_config)

        # 3. Secure env secret injection (single source of truth)
        _inject_secret(self.config, "generation.huggingface.api_key", ["HF_TOKEN", "HUGGINGFACEHUB_API_TOKEN"])
        _inject_secret(self.config, "llm.openrouter.api_key", ["OPENROUTER_API_KEY"])
        _inject_secret(self.config, "llm.deepinfra.api_key", ["DEEPINFRA_API_KEY"])
        _inject_secret(self.config, "llm.fal.api_key", ["FAL_KEY"])
        _inject_secret(self.config, "llm.gemini.api_key", ["GEMINI_API_KEY"])
        _inject_secret(self.config, "llm.openai.api_key", ["OPENAI_API_KEY"])
        _inject_secret(self.config, "llm.anthropic.api_key", ["ANTHROPIC_API_KEY"])
        _inject_secret(self.config, "llm.ollama.api_key", ["OLLAMA_API_KEY"])
        _inject_secret(self.config, "providers.horde.api_key", ["AI_HORDE_API_KEY"])
        _inject_secret(
            self.config,
            "storage.s3.secret_access_key",
            ["AWS_SECRET_ACCESS_KEY", "S3_SECRET_ACCESS_KEY"],
        )
        _inject_secret(
            self.config,
            "storage.r2.secret_access_key",
            ["CLOUDFLARE_R2_SECRET_TOKEN", "R2_SECRET_ACCESS_KEY"],
        )
        _inject_secret(
            self.config,
            "storage.gcs.service_account_json",
            ["GOOGLE_APPLICATION_CREDENTIALS_JSON"],
        )
        _inject_secret(self.config, "security.rpil_salt", ["RPIL_SALT", "SECURITY_RPIL_SALT"])
        _inject_secret(self.config, "database.password", ["DATABASE_PASSWORD"])
        _inject_secret(self.config, "redis.password", ["REDIS_PASSWORD"])

        # 4. Feature overrides
        if os.getenv("MINIMAL_PIPELINE_DEBUG") == "true":
            self.config.setdefault("features", {})["minimal_pipeline_debug"] = True

        if "features" in self.config:
            self.features = AppFeatures(**self.config["features"])

        if self.features.minimal_pipeline_debug:
            self.features.semantic_analysis = False
            self.features.controlnet = False
            self.features.sam_segmentation = False
            logger.warning("!!! MINIMAL_PIPELINE_DEBUG MODE ACTIVE !!!")
            logger.warning("Semantic analysis, ControlNet and SAM are DISABLED.")

        logger.info(f"Configuration loaded for environment: {self.env}")

    def _deep_merge(self, base: dict, overlay: dict):
        for k, v in overlay.items():
            if k in base and isinstance(base[k], dict) and isinstance(v, dict):
                self._deep_merge(base[k], v)
            else:
                base[k] = v

    def get(self, key: str, default: Any = None) -> Any:
        # Check environment override first (convention: database.replica_url -> DATABASE_REPLICA_URL)
        env_key = key.upper().replace(".", "_")
        if env_key in os.environ:
            env_val = os.environ[env_key]
            if env_val.lower() == "true":
                return True
            if env_val.lower() == "false":
                return False
            try:
                if "." in env_val:
                    return float(env_val)
                return int(env_val)
            except ValueError:
                return env_val

        parts = key.split(".")
        val = self.config
        found = True
        for part in parts:
            if isinstance(val, dict) and part in val:
                val = val[part]
            else:
                found = False
                break
        if found:
            return val
        return default

    def is_feature_enabled(self, feature_name: str) -> bool:
        return getattr(self.features, feature_name, False)


def _inject_secret(config: dict[str, Any], config_key: str, env_keys: list[str]) -> None:
    for env_key in env_keys:
        value = os.getenv(env_key)
        if value:
            parts = config_key.split(".")
            target = config
            for part in parts[:-1]:
                target = target.setdefault(part, {})
            target[parts[-1]] = value
