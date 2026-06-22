import json
from pathlib import Path
from typing import Any
from core.logging.logger import get_logger

logger = get_logger()

class KnowledgeBase:
    _instance = None
    _data = {}

    def __init__(self):
        self._load_domains()

    @classmethod
    def get_instance(cls) -> "KnowledgeBase":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load_domains(self):
        kb_path = Path(__file__).parent
        for json_file in kb_path.glob("*.json"):
            domain = json_file.stem
            try:
                with open(json_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._validate_domain(domain, data)
                self._data[domain] = data
                logger.info(f"Loaded knowledge domain: {domain}")
            except Exception as e:
                logger.error(f"Failed to load knowledge domain {domain}: {e}")
                raise RuntimeError(f"Knowledge base validation failed for {domain}")

    def _validate_domain(self, domain: str, data: dict):
        if domain == "hospitality_archetypes":
            required = ["hotel", "boutique_hotel", "resort", "villa", "chalet", "spa", "penthouse"]
            for key in required:
                if key not in data:
                    raise ValueError(f"Missing archetype: {key}")
                if "materials" not in data[key]:
                    raise ValueError(f"Missing materials in {key}")
        elif domain == "geographic_profiles":
            for key, val in data.items():
                if "materials" not in val or "colors" not in val:
                    raise ValueError(f"Missing required fields in {key}")

    def get(self, domain: str, key: str | None = None) -> Any:
        if domain not in self._data:
            return None
        if key is None:
            return self._data[domain]
        return self._data[domain].get(key)

    def get_domains(self) -> list[str]:
        return list(self._data.keys())