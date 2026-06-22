import os
import base64
import uuid
import httpx
import asyncio
import time
from typing import Any

from core.config.loader import get_config
from core.logging.logger import get_logger
from providers.generation.base import BaseGenerationProvider
from core.exceptions.base import ProviderException

logger = get_logger()

class FalAIProvider(BaseGenerationProvider):
    """
    Fal.ai Image Generation Provider for Cloud Inference (Flux Dev/Fill).
    """

    def __init__(self, api_key: str | None = None):
        self.config = get_config()
        self.api_key = api_key or self.config.get("generation.fal.api_key") or self.config.get("fal.key") or self.config.get("fal.api_key")
        self.storage_root = self.config.get("storage.root", "./data")

        # Default model settings
        self.default_model = "fal-ai/flux/dev"
        self.inpaint_model = "fal-ai/flux/fill"
        self.img2img_model = "fal-ai/flux/dev/image-to-image"

        if not self.api_key:
            logger.warning("[FalAIProvider] API key is missing. Set FAL_KEY in .env.")

    @property
    def supports_inpaint(self) -> bool:
        return True

    @property
    def supports_img2img(self) -> bool:
        return True

    def _get_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Key {self.api_key}",
            "Content-Type": "application/json",
        }

    async def _poll_task_completion(self, client: httpx.AsyncClient, status_url: str) -> dict[str, Any]:
        headers = self._get_headers()
        # Increased attempts for Flux models which can take longer in busy queues (up to 300 seconds)
        max_attempts = 150

        for attempt in range(max_attempts):
            response = await client.get(status_url, headers=headers)
            if response.status_code == 200:
                return response.json()
            elif response.status_code == 202:
                # Still processing
                await asyncio.sleep(2.0)
            else:
                raise ProviderException(
                    "fal_ai",
                    f"Fal.ai polling status returned {response.status_code}: {response.text}"
                )
        raise ProviderException("fal_ai", "Fal.ai generation timed out.")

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
        logger.info(f"[FalAIProvider] Cloud image saved to: {output_path}")
        return output_path

    async def generate_image(
        self,
        prompt: str,
        negative_prompt: str | None = None,
        width: int = 512,
        height: int = 512,
        num_inference_steps: int = 28,
        **kwargs: Any,
    ) -> str:
        if not self.api_key:
            raise ProviderException("fal_ai", "Fal.ai API key is not configured.")

        model_name = kwargs.get("model_id", self.default_model)
        logger.info(f"[FAL_REQUEST] Model: {model_name}, Prompt: {prompt[:50]}")

        payload = {
            "prompt": prompt,
            "image_size": f"{width}x{height}",
            "num_inference_steps": num_inference_steps,
            "guidance_scale": kwargs.get("cfg", 6.5),
            "sync_mode": False
        }

        if negative_prompt:
            payload["prompt"] = f"{prompt} | Negative prompt: {negative_prompt}"

        url = f"https://queue.fal.run/{model_name}"
        headers = self._get_headers()

        try:
            async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
                response = await client.post(url, headers=headers, json=payload)

                if response.status_code == 403:
                    raise ProviderException("fal_ai", f"Fal.ai Forbidden: {response.text}")
                elif response.status_code >= 400:
                    raise ProviderException("fal_ai", f"Fal.ai queue error {response.status_code}: {response.text}")

                job_info = response.json()
                request_id = job_info.get("request_id")
                status_url = f"https://queue.fal.run/{model_name}/requests/{request_id}"

                result = await self._poll_task_completion(client, status_url)
                images = result.get("images", [])
                if not images:
                    raise ProviderException("fal_ai", f"Fal.ai returned empty images list: {result}")

                path = await self._download_and_save_image(images[0]["url"], "fal_gen")
                logger.info(f"[FAL_RESPONSE] Model {model_name} success. Saved to {path}")

                from core.utils.usage_tracker import record_usage
                import asyncio
                asyncio.create_task(record_usage(
                    provider="fal",
                    category="generation",
                    model=model_name,
                    cost_usd=0.0, # Will be filled later
                    trace_id=kwargs.get("trace_id")
                ))

                return path
        except Exception as e:
            if isinstance(e, ProviderException):
                raise
            raise ProviderException("fal_ai", f"Fal.ai text-to-image failed: {e}") from e

    def _resize_if_needed(self, file_path: str, max_size: int = 1024) -> str:
        """
        Проверяет размер изображения. Если длинная сторона больше max_size,
        уменьшает изображение с сохранением пропорций во временный файл и возвращает его путь.
        Иначе возвращает исходный путь.
        """
        if not file_path or not os.path.exists(file_path):
            return file_path

        try:
            from PIL import Image
            with Image.open(file_path) as img:
                w, h = img.size
                if max(w, h) <= max_size:
                    return file_path

                if w > h:
                    new_w = max_size
                    new_h = int(h * (max_size / w))
                else:
                    new_h = max_size
                    new_w = int(w * (max_size / h))

                resampling = Image.Resampling.NEAREST if img.mode in ("L", "1") else Image.Resampling.LANCZOS
                resized_img = img.resize((new_w, new_h), resampling)

                # Сохраняем во временный файл
                import uuid
                temp_dir = os.path.join(self.storage_root, "cache")
                os.makedirs(temp_dir, exist_ok=True)
                temp_path = os.path.join(temp_dir, f"temp_resize_{uuid.uuid4().hex[:8]}.png")
                resized_img.save(temp_path)
                logger.info(f"[FalAIProvider] Resized {file_path} from {w}x{h} to {new_w}x{new_h} -> {temp_path}")
                return temp_path
        except Exception as e:
            logger.error(f"[FalAIProvider] Failed to resize image {file_path}: {e}")
            return file_path

    async def image_to_image(
        self,
        image_path: str,
        prompt: str,
        strength: float = 0.8,
        **kwargs: Any,
    ) -> str:
        if not self.api_key:
            raise ProviderException("fal_ai", "Fal.ai API key is not configured.")

        mask_path = kwargs.get("mask_path")

        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Source image not found: {image_path}")

        temp_files_to_delete = []
        try:
            # Предварительный ресайз до 1024px
            resized_image_path = self._resize_if_needed(image_path, max_size=1024)
            if resized_image_path != image_path:
                temp_files_to_delete.append(resized_image_path)

            resized_mask_path = None
            if mask_path:
                resized_mask_path = self._resize_if_needed(mask_path, max_size=1024)
                if resized_mask_path != mask_path:
                    temp_files_to_delete.append(resized_mask_path)

            # Load and convert image to base64 data URL
            with open(resized_image_path, "rb") as f:
                img_b64 = base64.b64encode(f.read()).decode("utf-8")
            image_url = f"data:image/png;base64,{img_b64}"

            control_image_path = kwargs.get("control_image_path")
            if control_image_path and os.path.exists(control_image_path):
                model_name = kwargs.get("model_id", "fal-ai/controlnet/sdxl/depth")
                with open(control_image_path, "rb") as f:
                    ctrl_b64 = base64.b64encode(f.read()).decode("utf-8")
                control_image_url = f"data:image/png;base64,{ctrl_b64}"

                payload = {
                    "image_url": image_url,
                    "control_image_url": control_image_url,
                    "prompt": prompt,
                    "controlnet_scale": kwargs.get("controlnet_scale", 0.95),
                    "num_inference_steps": kwargs.get("steps", 28),
                    "guidance_scale": kwargs.get("cfg", 6.5),
                    "sync_mode": False
                }
                prefix = "fal_controlnet"
            elif resized_mask_path and os.path.exists(resized_mask_path):
                # Inpainting mode using fal-ai/flux/fill
                model_name = self.inpaint_model
                with open(resized_mask_path, "rb") as f:
                    mask_b64 = base64.b64encode(f.read()).decode("utf-8")
                mask_url = f"data:image/png;base64,{mask_b64}"

                payload = {
                    "image_url": image_url,
                    "mask_url": mask_url,
                    "prompt": prompt,
                    "num_inference_steps": kwargs.get("steps", 28),
                    "guidance_scale": kwargs.get("cfg", 6.5),
                    "sync_mode": False
                }
                prefix = "fal_inpaint"
            else:
                # Standard img2img mode using fal-ai/flux/dev/image-to-image
                model_name = self.img2img_model
                payload = {
                    "image_url": image_url,
                    "prompt": prompt,
                    "strength": strength,
                    "num_inference_steps": kwargs.get("steps", 28),
                    "guidance_scale": kwargs.get("cfg", 6.5),
                    "sync_mode": False
                }
                prefix = "fal_img2img"

            url = f"https://queue.fal.run/{model_name}"
            headers = self._get_headers()
            logger.info(f"[FAL_REQUEST] Model: {model_name}, Mode: {prefix}, Prompt: {prompt[:50]}")

            async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
                response = await client.post(url, headers=headers, json=payload)

                if response.status_code == 403:
                    raise ProviderException("fal_ai", f"Fal.ai Forbidden: {response.text}")
                elif response.status_code >= 400:
                    raise ProviderException("fal_ai", f"Fal.ai queue error {response.status_code}: {response.text}")

                job_info = response.json()
                request_id = job_info.get("request_id")
                status_url = f"https://queue.fal.run/{model_name}/requests/{request_id}"

                result = await self._poll_task_completion(client, status_url)
                images = result.get("images", [])
                if not images:
                    raise ProviderException("fal_ai", f"Fal.ai returned empty images list: {result}")

                path = await self._download_and_save_image(images[0]["url"], prefix)
                logger.info(f"[FAL_RESPONSE] Model {model_name} success. Saved to {path}")
                return path
        except Exception as e:
            if isinstance(e, ProviderException):
                raise
            raise ProviderException("fal_ai", f"Fal.ai image-to-image failed: {e}") from e
        finally:
            for p in temp_files_to_delete:
                if p and os.path.exists(p):
                    try:
                        os.remove(p)
                        logger.info(f"[FalAIProvider] Cleaned up temporary resized file: {p}")
                    except Exception as e:
                        logger.error(f"[FalAIProvider] Failed to delete temporary file {p}: {e}")
