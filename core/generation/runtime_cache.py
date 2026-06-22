import hashlib
import json
import os
import pickle
from typing import Any

from core.config.loader import get_config
from core.logging.logger import get_logger

logger = get_logger()

class RuntimeCache:
    _instance = None

    def __init__(self):
        self.config = get_config()
        self.cache_dir = os.path.join(self.config.get("storage.root", "data"), "cache")
        os.makedirs(self.cache_dir, exist_ok=True)
        # In-memory cache for fast access during a single session
        self._mem_cache: dict[str, Any] = {}

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _generate_key(self, prefix: str, data: Any) -> str:
        """Generate a stable hash key for data."""
        if isinstance(data, dict | list):
            data_str = json.dumps(data, sort_keys=True)
        else:
            data_str = str(data)
        
        content_hash = hashlib.sha256(data_str.encode()).hexdigest()[:16]
        return f"{prefix}_{content_hash}"

    def get_file_hash(self, file_path: str) -> str:
        """Generate hash of file content."""
        if not os.path.exists(file_path):
            return "none"
        
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()[:16]

    def set(self, key: str, value: Any, persistent: bool = True):
        self._mem_cache[key] = value
        if persistent:
            file_path = os.path.join(self.cache_dir, f"{key}.pkl")
            try:
                with open(file_path, "wb") as f:
                    pickle.dump(value, f)
            except Exception as e:
                logger.error(f"Failed to persist cache {key}: {e}")

    def get(self, key: str) -> Any | None:
        if key in self._mem_cache:
            return self._mem_cache[key]
        
        file_path = os.path.join(self.cache_dir, f"{key}.pkl")
        if os.path.exists(file_path):
            try:
                with open(file_path, "rb") as f:
                    value = pickle.load(f)
                    self._mem_cache[key] = value
                    return value
            except Exception as e:
                logger.error(f"Failed to load cache {key}: {e}")
        return None

    def get_inference(self, image_path: str, task_type: str, params: dict | None = None) -> Any | None:
        img_hash = self.get_file_hash(image_path)
        key = self._generate_key(f"inf_{task_type}_{img_hash}", params or {})
        return self.get(key)

    def set_inference(self, image_path: str, task_type: str, value: Any, params: dict | None = None):
        img_hash = self.get_file_hash(image_path)
        key = self._generate_key(f"inf_{task_type}_{img_hash}", params or {})
        self.set(key, value)

    def set_latents(self, key: str, latents: Any):
        self.set(f"latents_{key}", latents, persistent=False)

    def get_latents(self, key: str) -> Any | None:
        return self.get(f"latents_{key}")
