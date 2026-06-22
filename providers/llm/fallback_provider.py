import asyncio
import time
import traceback
from typing import Any
from core.logging.logger import get_logger
from providers.llm.base import BaseLLMProvider

logger = get_logger()

class FallbackLLMProvider(BaseLLMProvider):
    """
    A composite provider that tries primary provider and falls back to secondary on failure.
    """
    def __init__(self, primary: BaseLLMProvider, secondary: BaseLLMProvider):
        self.primary = primary
        self.secondary = secondary

    async def generate_text(self, prompt: str, system_prompt: str | None = None, **kwargs: Any) -> str:
        trace_id = kwargs.get("trace_id", "N/A")
        
        # 1. Primary Attempt with Retries
        try:
            primary_info = await self.primary.get_model_info()
            primary_name = f"{primary_info.get('provider')}:{primary_info.get('model')}"
        except Exception:
            primary_name = "openrouter"

        max_primary_retries = 3
        primary_exc = None
        for attempt in range(1, max_primary_retries + 1):
            start_time = time.time()
            logger.info(f"[TRACE: {trace_id}] LLM: Attempting primary provider '{primary_name}' (attempt {attempt}/{max_primary_retries})...")
            try:
                res = await self.primary.generate_text(prompt, system_prompt, **kwargs)
                latency = time.time() - start_time
                logger.info(f"[TRACE: {trace_id}] Primary LLM '{primary_name}' succeeded in {latency:.3f}s (attempt {attempt})")
                return res
            except Exception as exc:
                latency = time.time() - start_time
                primary_exc = exc
                tb = traceback.format_exc()
                logger.warning(
                    f"[TRACE: {trace_id}] Primary LLM '{primary_name}' failed attempt {attempt}/{max_primary_retries} after {latency:.3f}s.\n"
                    f"Exception: {exc}\n"
                    f"Traceback:\n{tb}"
                )
                if attempt < max_primary_retries:
                    await asyncio.sleep(2.0 ** attempt)  # Exponential backoff

        # 2. Secondary Attempt (Fallback) with Retries
        try:
            secondary_info = await self.secondary.get_model_info()
            secondary_name = f"{secondary_info.get('provider')}:{secondary_info.get('model')}"
        except Exception:
            secondary_name = "ollama"

        max_secondary_retries = 2
        secondary_exc = None
        logger.warning(f"[TRACE: {trace_id}] Falling back to secondary provider '{secondary_name}'...")
        for attempt in range(1, max_secondary_retries + 1):
            start_time = time.time()
            logger.info(f"[TRACE: {trace_id}] LLM: Attempting fallback provider '{secondary_name}' (attempt {attempt}/{max_secondary_retries})...")
            try:
                res = await self.secondary.generate_text(prompt, system_prompt, **kwargs)
                latency = time.time() - start_time
                logger.info(f"[TRACE: {trace_id}] Fallback LLM '{secondary_name}' succeeded in {latency:.3f}s (attempt {attempt})")
                return res
            except Exception as exc:
                latency = time.time() - start_time
                secondary_exc = exc
                tb = traceback.format_exc()
                logger.error(
                    f"[TRACE: {trace_id}] Fallback LLM '{secondary_name}' failed attempt {attempt}/{max_secondary_retries} after {latency:.3f}s.\n"
                    f"Exception: {exc}\n"
                    f"Traceback:\n{tb}"
                )
                if attempt < max_secondary_retries:
                    await asyncio.sleep(2.0 ** attempt)  # Exponential backoff

        # Both failed
        logger.critical(
            f"[TRACE: {trace_id}] Both LLM providers failed.\n"
            f"Primary: '{primary_name}' exception: {primary_exc}\n"
            f"Fallback: '{secondary_name}' exception: {secondary_exc}"
        )
        raise secondary_exc or primary_exc

    async def get_model_info(self) -> dict[str, Any]:
        try:
            info = await self.primary.get_model_info()
            info["status"] = "primary"
            return info
        except:
            info = await self.secondary.get_model_info()
            info["status"] = "fallback"
            return info
