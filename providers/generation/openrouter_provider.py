import os
import base64
import uuid
import httpx
from typing import Any
from core.config.loader import get_config
from core.logging.logger import get_logger
from providers.generation.base import BaseGenerationProvider
from core.exceptions.base import ProviderException

logger = get_logger()


class OpenRouterGenerationProvider(BaseGenerationProvider):
    """
    OpenRouter Image Generation Provider for Cloud Inference Fallback.
    Uses /api/v1/images/generations endpoint of OpenRouter.
    """

    def __init__(self, api_key: str | None = None, model_id: str | None = None):
        self.config = get_config()
        self.api_key = api_key or self.config.get("llm.openrouter.api_key") or self.config.get("openrouter_api_key")
        self.model_id = model_id or self.config.get("generation.openrouter.image_model", "stabilityai/sdxl")
        self.base_url = "https://openrouter.ai/api/v1"
        self.storage_root = self.config.get("storage.root", "./data")

        if not self.api_key:
            logger.warning(
                "[OpenRouterGen] API key is missing. Set OPENROUTER_API_KEY or configuration key."
            )

    @property
    def supports_inpaint(self) -> bool:
        # Most models via OpenRouter images endpoint only support text2img
        return False

    @property
    def supports_controlnet(self) -> bool:
        return False

    @property
    def supports_img2img(self) -> bool:
        return False

    def _get_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _save_image_from_b64(self, b64_data: str, prefix: str) -> str:
        image_bytes = base64.b64decode(b64_data)
        output_path = os.path.join(
            self.storage_root, "assets", f"{prefix}_{uuid.uuid4().hex[:8]}.png"
        )
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(image_bytes)
        logger.info(f"[OpenRouterGen] Cloud image saved to: {output_path}")
        return output_path

    async def _download_and_save_image(self, url: str, prefix: str) -> str:
        async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
            response = await client.get(url)
            response.raise_for_status()
            image_bytes = response.content

        output_path = os.path.join(
            self.storage_root, "assets", f"{prefix}_{uuid.uuid4().hex[:8]}.png"
        )
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(image_bytes)
        logger.info(f"[OpenRouterGen] Cloud image downloaded and saved to: {output_path}")
        return output_path

    async def generate_image(
        self,
        prompt: str,
        negative_prompt: str | None = None,
        width: int = 512,
        height: int = 512,
        num_inference_steps: int = 30,
        **kwargs: Any,
    ) -> str:
        if not self.api_key:
            raise ProviderException(
                "openrouter",
                "OpenRouter API key is not configured for image generation."
            )


        model_name = kwargs.get("model_id", self.model_id)
        logger.info(f"[OPENROUTER_REQUEST] Model: {model_name}, Prompt: {prompt[:50]}")
        
        # Standard OpenAI-compatible images/generations payload
        payload = {
            "prompt": prompt,
            "model": model_name,
            "size": f"{width}x{height}",
            "response_format": "b64_json",
            "n": 1
        }

        # Check if negative prompt can be appended or handled
        if negative_prompt:
            payload["prompt"] = f"{prompt} | Negative prompt: {negative_prompt}"

        headers = self._get_headers()
        url = f"{self.base_url}/images/generations"

        try:
            async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
                response = await client.post(url, headers=headers, json=payload)
                
                if response.status_code >= 400:
                    error_detail = response.text
                    try:
                        error_detail = response.json().get("error", {}).get("message", response.text)
                    except Exception:
                        pass
                    raise ProviderException(
                        "openrouter",
                        f"OpenRouter Image API returned {response.status_code}: {error_detail}"
                    )

                data = response.json()
                img_data = data.get("data", [])
                if not img_data:
                    raise ProviderException(
                        "openrouter",
                        f"OpenRouter Image API returned empty data list: {data}"
                    )

                first_img = img_data[0]
                if "b64_json" in first_img:
                    path = self._save_image_from_b64(first_img["b64_json"], "or_gen")
                elif "url" in first_img:
                    path = await self._download_and_save_image(first_img["url"], "or_gen")
                else:
                    raise ProviderException(
                        "openrouter",
                        "OpenRouter API response missing b64_json or url fields."
                    )
                
                logger.info(f"[OPENROUTER_RESPONSE] Model {model_name} success. Saved to {path}")
                return path
        except Exception as e:
            if isinstance(e, ProviderException):
                raise
            raise ProviderException("openrouter", f"OpenRouter Image generation request failed: {e}") from e

    async def image_to_image(
        self,
        image_path: str,
        prompt: str,
        strength: float = 0.8,
        **kwargs: Any,
    ) -> str:
        raise ProviderException(
            "openrouter",
            "OpenRouter image provider does not support constrained image-to-image or inpainting. Use a mask-aware final provider."
        )
