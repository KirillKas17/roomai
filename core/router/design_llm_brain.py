from typing import Any

from core.logging.logger import get_logger
from core.providers.design_reasoner_provider import DesignReasonerProvider, DesignIntentProfile
from core.providers.registry import ProviderRegistry, ProviderType
from core.providers.ollama_design_reasoner import OllamaDesignReasoner

logger = get_logger()


class DesignLLMBrain:
    _instance: "DesignLLMBrain | None" = None

    def __init__(self):
        self._provider = self._get_provider()

    @classmethod
    def get_instance(cls) -> "DesignLLMBrain":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _get_provider(self) -> DesignReasonerProvider | None:
        try:
            provider = ProviderRegistry.get_instance().get(ProviderType.LLM, "ollama_design_reasoner")
            if isinstance(provider, DesignReasonerProvider):
                return provider
        except Exception:
            pass

        try:
            provider = ProviderRegistry.get_instance().get(ProviderType.LLM, "ollama")
            if isinstance(provider, DesignReasonerProvider):
                return provider
        except Exception:
            pass

        try:
            base_url = "http://127.0.0.1:11434"
            from core.config.loader import get_config
            cfg = get_config()
            if cfg:
                base_url = cfg.get("llm.ollama.url", base_url)
            fallback = OllamaDesignReasoner(base_url=base_url, model="qwen3.5:9b")
            return fallback
        except Exception:
            return None

    async def analyze(self, user_prompt: str, context: dict[str, Any] | None = None) -> DesignIntentProfile:
        if self._provider is None:
            logger.warning("[DesignLLMBrain] No LLM provider available, returning empty profile")
            return self._empty_profile()

        profile = await self._provider.analyze(user_prompt, context)
        logger.info(f"[DesignLLMBrain] Analyzed prompt: room_type='{profile.room_type}', style_hint='{profile.style_hint}', "
                    f"lifestyle={profile.lifestyle}, emotion={profile.emotion}, luxury_level='{profile.luxury_level}'")
        return profile

    def _empty_profile(self) -> DesignIntentProfile:
        return DesignIntentProfile(
            room_type="",
            style_hint="",
            lifestyle=[],
            emotion=[],
            hospitality_inspiration=[],
            luxury_level="medium",
            materials=[],
            atmosphere=[],
            design_goal="",
            confidence={"lifestyle": 0.0, "emotion": 0.0, "materials": 0.0, "hospitality": 0.0}
        )