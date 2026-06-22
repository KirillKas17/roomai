import asyncio
import base64
import json
import os
import time
import uuid
from typing import Any

import httpx

from core.config.loader import get_config
from core.logging.logger import get_logger
from providers.generation.base import BaseGenerationProvider

logger = get_logger()

# Legacy api-inference.huggingface.co was decommissioned; use Inference Providers router.
HF_INFERENCE_BASE_URL = "https://router.huggingface.co/hf-inference/models"


class HuggingFaceProvider(BaseGenerationProvider):
    """
    Hugging Face Inference Providers (HF Inference) for cloud image generation.
    """

    def __init__(self, api_key: str | None = None):
        self.config = get_config()
        self.api_key = api_key or self._resolve_api_key()
        self.base_url = self.config.get(
            "generation.huggingface.base_url", HF_INFERENCE_BASE_URL
        ).rstrip("/")
        self.storage_root = self.config.get("storage.root", "./data")
        self.proxy = (
            self.config.get("generation.huggingface.proxy")
            or self.config.get("hf_proxy")
            or self.config.get("https_proxy")
            or self.config.get("http_proxy")
        )

        self.default_model = self.config.get(
            "generation.huggingface.model_id",
            "black-forest-labs/FLUX.1-schnell",
        )
        self.inpaint_model = self.config.get(
            "generation.huggingface.inpaint_model_id",
            self.default_model,
        )

        if not self.api_key:
            logger.warning(
                "Hugging Face API key is missing. Set HF_TOKEN or generation.huggingface.api_key."
            )

    def _resolve_api_key(self) -> str | None:
        return (
            self.config.get("hf_token")
            or self.config.get("huggingfacehub_api_token")
            or self.config.get("generation.huggingface.api_key")
        )

    def _get_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _build_client(self) -> httpx.AsyncClient:
        kwargs: dict[str, Any] = {"timeout": 120.0, "trust_env": False}
        if self.proxy:
            kwargs["proxy"] = self.proxy
        return httpx.AsyncClient(**kwargs)

    def _parse_error_body(self, response: httpx.Response) -> str:
        try:
            data = response.json()
            if isinstance(data, dict):
                return data.get("error", response.text)
        except (json.JSONDecodeError, ValueError):
            pass
        return response.text[:500]

    def _extension_for_content_type(self, content_type: str | None) -> str:
        if content_type and "png" in content_type:
            return ".png"
        if content_type and ("jpeg" in content_type or "jpg" in content_type):
            return ".jpg"
        return ".png"

    async def _query_api(self, model_id: str, payload: dict) -> tuple[bytes, str | None]:
        url = f"{self.base_url}/{model_id}"
        headers = self._get_headers()

        start_time = time.time()
        max_retries = 3
        backoff_factor = 2.0

        async with self._build_client() as client:
            for attempt in range(max_retries):
                try:

                    logger.info(f"[HF_REQUEST] Target model: {model_id}, URL: {url}, Attempt: {attempt + 1}")
                    response = await client.post(url, headers=headers, json=payload)

                    if response.status_code == 503:
                        estimated_time = 20.0
                        try:
                            estimated_time = float(response.json().get("estimated_time", 20.0))
                        except (json.JSONDecodeError, TypeError, ValueError):
                            pass
                        logger.info(f"HF model is loading. Waiting {estimated_time:.0f}s before retry...")
                        await asyncio.sleep(min(estimated_time, 30.0))
                        continue

                    if response.status_code == 429:
                        delay = backoff_factor ** attempt
                        logger.warning(f"HF API Rate Limited (429). Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                        continue

                    if response.status_code >= 400:
                        detail = self._parse_error_body(response)
                        logger.error(f"[HF_RESPONSE] Error HTTP {response.status_code}: {detail}")
                        if response.status_code in (400, 404, 415):
                            raise httpx.HTTPStatusError(
                                f"HF API {response.status_code}: {detail}",
                                request=response.request,
                                response=response,
                            )
                        delay = backoff_factor ** attempt
                        logger.warning(f"HF API Temporary Error ({response.status_code}). Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                        continue

                    content_type = response.headers.get("content-type", "")
                    if "application/json" in content_type:
                        detail = self._parse_error_body(response)
                        if "loading" in detail.lower():
                            logger.info("HF model is loading (returned 200 JSON). Waiting 20s...")
                            await asyncio.sleep(20.0)
                            continue
                        raise RuntimeError(f"HF API returned JSON instead of image: {detail}")

                    duration = time.time() - start_time
                    logger.info(f"[HF_RESPONSE] Model {model_id} success in {duration:.2f}s. Bytes: {len(response.content)}")
                    return response.content, content_type

                except httpx.HTTPStatusError as e:
                    if attempt == max_retries - 1 or e.response.status_code in (400, 404):
                        raise
                except httpx.RequestError as e:
                    if attempt == max_retries - 1:
                        raise
                    delay = backoff_factor ** attempt
                    logger.warning(f"HF API Connection Error: {e}. Retrying in {delay:.1f}s...")
                    await asyncio.sleep(delay)

            raise RuntimeError(f"HF API execution failed after {max_retries} attempts.")

    def _save_image(self, image_bytes: bytes, prefix: str, content_type: str | None) -> str:
        ext = self._extension_for_content_type(content_type)
        output_path = os.path.join(
            self.storage_root, "assets", f"{prefix}_{uuid.uuid4().hex[:8]}{ext}"
        )
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(image_bytes)
        logger.info(f"HF image saved to: {output_path}")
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
        logger.info(f"HF generate_image: prompt='{prompt[:50]}...'")

        payload = {
            "inputs": prompt,
            "parameters": {
                "negative_prompt": negative_prompt or kwargs.get("negative_prompt", ""),
                "num_inference_steps": num_inference_steps,
                "guidance_scale": kwargs.get("cfg", 7.5),
                "width": width,
                "height": height,
            },
        }

        model_id = self.default_model
        image_bytes, content_type = await self._query_api(model_id, payload)
        return self._save_image(image_bytes, "hf_gen", content_type)

    async def image_to_image(
        self,
        image_path: str,
        prompt: str,
        strength: float = 0.8,
        **kwargs: Any,
    ) -> str:
        mask_path = kwargs.pop("mask_path", None)
        if mask_path:
            return await self._inpaint(image_path, mask_path, prompt, strength, **kwargs)

        logger.info(f"HF image_to_image: image={image_path}")

        with open(image_path, "rb") as f:
            encoded_image = base64.b64encode(f.read()).decode("utf-8")

        payload = {
            "inputs": {
                "image": encoded_image,
                "prompt": prompt,
            },
            "parameters": {
                "strength": strength,
                "negative_prompt": kwargs.get("negative_prompt", ""),
                "num_inference_steps": kwargs.get("steps", 30),
            },
        }

        model_id = self.default_model
        image_bytes, content_type = await self._query_api(model_id, payload)

        return self._save_image(image_bytes, "hf_img2img", content_type)

    async def _inpaint(
        self,
        image_path: str,
        mask_path: str,
        prompt: str,
        strength: float,
        **kwargs: Any,
    ) -> str:
        logger.info(f"HF inpaint: image={image_path}, mask={mask_path}")

        with open(image_path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode("utf-8")
        with open(mask_path, "rb") as f:
            mask_b64 = base64.b64encode(f.read()).decode("utf-8")

        payload = {
            "inputs": {
                "image": img_b64,
                "mask": mask_b64,
                "prompt": prompt,
            },
            "parameters": {
                "strength": strength,
                "num_inference_steps": kwargs.get("steps", 30),
            },
        }

        model_id = self.inpaint_model
        image_bytes, content_type = await self._query_api(model_id, payload)

        return self._save_image(image_bytes, "hf_inpaint", content_type)
