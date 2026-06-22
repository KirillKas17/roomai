import json
from typing import Any

import httpx

from core.logging.logger import get_logger
from providers.llm.base import BaseLLMProvider

logger = get_logger()

class OllamaProvider(BaseLLMProvider):
    def __init__(self, base_url: str, model: str):
        self.base_url = base_url
        self.model = model

    async def generate_text(self, prompt: str, system_prompt: str | None = None, **kwargs: Any) -> str:
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False,
            "format": "json"
        }
        
        try:
            async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                return data.get("response", "")
        except Exception as e:
            logger.error(f"Ollama provider error: {e}")
            raise RuntimeError(f"Ollama model execution failed: {e}") from e

    async def get_model_info(self) -> dict[str, Any]:
        return {"provider": "ollama", "model": self.model}
