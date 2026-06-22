from abc import ABC, abstractmethod
from typing import Any


class BaseLLMProvider(ABC):
    @abstractmethod
    async def generate_text(self, prompt: str, system_prompt: str | None = None, **kwargs: Any) -> str:
        """Generate text based on prompt."""
        pass

    @abstractmethod
    async def get_model_info(self) -> dict[str, Any]:
        """Return information about the current model."""
        pass
