import os
import json
from typing import Any
import httpx
from core.logging.logger import get_logger
from core.config.loader import get_config
from providers.llm.base import BaseLLMProvider

logger = get_logger()

class OpenRouterProvider(BaseLLMProvider):
    """
    OpenRouter LLM provider.
    Aggregates many AI models with a single API.
    """
    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.config = get_config()
        self.api_key = api_key or self.config.get("llm.openrouter.api_key")
        self.model = model or self.config.get("llm.openrouter.model", "openai/gpt-3.5-turbo")
        self.base_url = "https://openrouter.ai/api/v1"
        self.site_url = self.config.get("app.url", "http://localhost:8000")
        self.site_name = self.config.get("app.name", "RoomAI")

    async def generate_text(self, prompt: str, system_prompt: str | None = None, **kwargs: Any) -> str:
        if not self.api_key:
            raise ValueError("OpenRouter API Key is not configured")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": self.site_url,
            "X-Title": self.site_name,
            "Content-Type": "application/json"
        }

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model,
            "messages": messages,
            **kwargs
        }

        # If project requires JSON output, some models might need explicit format
        if kwargs.get("response_format") == "json_object":
             payload["response_format"] = {"type": "json_object"}

        try:
            async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
                response = await client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()

                # Extract usage and cost
                usage_data = data.get("usage", {})
                input_tokens = usage_data.get("prompt_tokens", 0)
                output_tokens = usage_data.get("completion_tokens", 0)

                # OpenRouter sometimes provides cost directly, or we can use generic pricing
                # For more accuracy, we use the reported metadata if available
                cost = 0.0
                # OpenRouter usage metadata is often available in a separate header or property
                # but for simplicity, we'll log tokens. Advanced: fetch model prices periodically.

                from core.utils.usage_tracker import record_usage
                import asyncio
                asyncio.create_task(record_usage(
                    provider="openrouter",
                    category="llm",
                    model=self.model,
                    input_units=input_tokens,
                    output_units=output_tokens,
                    cost_usd=0.0, # Will be filled by price-ref system later if needed
                    trace_id=kwargs.get("trace_id")
                ))

                return data["choices"][0]["message"]["content"]
        except Exception as e:
            logger.error(f"OpenRouter provider error: {e}")
            raise

    async def get_model_info(self) -> dict[str, Any]:
        return {"provider": "openrouter", "model": self.model}
