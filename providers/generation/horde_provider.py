"""
AI Horde Generation Provider
Бесплатный облачный провайдер для генерации через aihorde.net
Поддерживает img2img, inpainting через source_processing=inpainting.
"""
import asyncio
import base64
import io
import os
import time
from typing import Any

import httpx
from PIL import Image

from core.config.loader import get_config
from core.logging.logger import get_logger
from providers.generation.base import BaseGenerationProvider

logger = get_logger()

HORDE_API_BASE = "https://aihorde.net/api/v2"
HORDE_CLIENT_AGENT = "roomai:2.0:antigravity"


class AIHordeProvider(BaseGenerationProvider):
    """
    Провайдер генерации через AI Horde API.
    Полностью бесплатен при наличии Kudos на аккаунте.
    Анонимный ключ работает с пониженным приоритетом.
    """

    def __init__(self):
        self.config = get_config()
        # Ключ из .env или анонимный (более медленный приоритет)
        self.api_key: str = self.config.get("ai_horde_api_key", "0000000000")
        self.storage_root: str = self.config.get("storage.root", "./data")
        # Модели доступны на https://aihorde.net/api/v2/workers
        self.default_model: str = self.config.get(
            "generation.horde.model", "Juggernaut XL"
        )
        self.timeout_poll: int = int(self.config.get("generation.horde.timeout_sec", 180))

    @property
    def supports_inpaint(self) -> bool:
        return True

    @property
    def supports_img2img(self) -> bool:
        return True

    @property
    def supports_controlnet(self) -> bool:
        return False

    @property
    def supports_low_vram(self) -> bool:
        return True  # Облако, VRAM не расходуется локально

    def _headers(self) -> dict:
        return {
            "apikey": self.api_key,
            "Client-Agent": HORDE_CLIENT_AGENT,
            "Content-Type": "application/json",
        }

    def _image_to_base64(self, image_path: str, max_size: int = 1024) -> tuple[str, int, int]:
        """Загружает изображение и конвертирует в base64 строку."""
        img = Image.open(image_path).convert("RGB")
        # AI Horde принимает максимум 3072x3072 пикселей
        w, h = img.size
        if max(w, h) > max_size:
            ratio = max_size / max(w, h)
            img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
        # Округляем до кратного 64 (требование Stable Diffusion)
        w, h = img.size
        w = (w // 64) * 64 or 64
        h = (h // 64) * 64 or 64
        img = img.resize((w, h), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="WEBP", quality=92)
        return base64.b64encode(buf.getvalue()).decode("utf-8"), w, h

    def _mask_to_base64(self, mask_path: str, size: tuple[int, int]) -> str:
        """Загружает маску и конвертирует в base64."""
        mask = Image.open(mask_path).convert("L")
        mask = mask.resize(size, Image.NEAREST)
        buf = io.BytesIO()
        mask.save(buf, format="WEBP", quality=90)
        return base64.b64encode(buf.getvalue()).decode("utf-8")

    async def _submit_job(self, payload: dict) -> str | None:
        """Отправляет задачу на Horde. Возвращает job_id или None при ошибке."""
        url = f"{HORDE_API_BASE}/generate/async"
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(
                    trust_env=False, timeout=30.0
                ) as client:
                    res = await client.post(url, headers=self._headers(), json=payload)
                if res.status_code == 202:
                    job_id = res.json().get("id")
                    logger.info(f"[AIHorde] Job submitted: {job_id}")
                    return job_id
                logger.warning(
                    f"[AIHorde] Submit attempt {attempt+1} failed: "
                    f"HTTP {res.status_code} — {res.text[:200]}"
                )
            except Exception as e:
                logger.warning(f"[AIHorde] Submit attempt {attempt+1} exception: {e}")
            if attempt < 2:
                await asyncio.sleep(3.0)
        return None

    async def _wait_for_result(self, job_id: str) -> str | None:
        """Пулинг статуса задачи. Возвращает base64 результата или None."""
        check_url = f"{HORDE_API_BASE}/generate/check/{job_id}"
        status_url = f"{HORDE_API_BASE}/generate/status/{job_id}"
        deadline = time.time() + self.timeout_poll

        while time.time() < deadline:
            await asyncio.sleep(3.0)
            try:
                async with httpx.AsyncClient(trust_env=False, timeout=15.0) as client:
                    check_res = await client.get(check_url, headers=self._headers())
                if check_res.status_code != 200:
                    continue
                check_data = check_res.json()
                wait_time = check_data.get("wait_time", 999)
                queue_pos = check_data.get("queue_position", "?")
                logger.info(
                    f"[AIHorde] Job {job_id} — wait: {wait_time}s, queue: {queue_pos}"
                )
                if check_data.get("done", False):
                    # Получаем финальный результат
                    async with httpx.AsyncClient(
                        trust_env=False, timeout=30.0
                    ) as client:
                        result_res = await client.get(
                            status_url, headers=self._headers()
                        )
                    if result_res.status_code == 200:
                        gens = result_res.json().get("generations", [])
                        if gens:
                            return gens[0].get("img")
                    logger.error("[AIHorde] Job done but result is empty.")
                    return None
                if check_data.get("faulted", False):
                    logger.error(f"[AIHorde] Job {job_id} faulted.")
                    return None
            except Exception as e:
                logger.warning(f"[AIHorde] Poll error: {e}")

        logger.error(f"[AIHorde] Job {job_id} timed out after {self.timeout_poll}s.")
        return None

    async def _download_or_decode(self, img_ref: str, output_path: str) -> str:
        """Скачивает изображение по URL или декодирует base64 и сохраняет на диск."""
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        if img_ref.startswith("http"):
            async with httpx.AsyncClient(trust_env=False, timeout=30.0) as client:
                resp = await client.get(img_ref)
            img_bytes = resp.content
        else:
            img_bytes = base64.b64decode(img_ref)

        # Конвертируем в PNG
        img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        img.save(output_path, format="PNG")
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
        """Генерация по тексту (txt2img) через AI Horde."""
        # Округляем размеры до кратного 64
        width = (width // 64) * 64 or 512
        height = (height // 64) * 64 or 512

        payload = {
            "prompt": f"{prompt}###{negative_prompt}" if negative_prompt else prompt,
            "params": {
                "sampler_name": kwargs.get("sampler_name", "k_euler_a"),
                "cfg_scale": float(kwargs.get("cfg", 7.0)),
                "seed": str(kwargs.get("seed", "")),
                "steps": min(int(num_inference_steps), 50),
                "width": width,
                "height": height,
                "karras": True,
                "n": 1,
            },
            "models": [kwargs.get("model", self.default_model)],
            "nsfw": False,
            "censor_nsfw": True,
            "trusted_workers": False,
        }

        job_id = await self._submit_job(payload)
        if not job_id:
            raise RuntimeError("[AIHorde] Failed to submit txt2img job")

        img_ref = await self._wait_for_result(job_id)
        if not img_ref:
            raise RuntimeError(f"[AIHorde] txt2img job {job_id} produced no result")

        out_path = os.path.join(
            self.storage_root, "assets", f"horde_txt2img_{os.urandom(4).hex()}.png"
        )
        return await self._download_or_decode(img_ref, out_path)

    async def image_to_image(
        self,
        image_path: str,
        prompt: str,
        strength: float = 0.75,
        **kwargs: Any,
    ) -> str:
        """img2img (и inpainting если передана mask_path) через AI Horde."""
        mask_path: str | None = kwargs.get("mask_path")

        img_b64, width, height = self._image_to_base64(
            image_path, max_size=int(self.config.get("generation.max_resolution", 768))
        )

        source_processing = "img2img"
        source_mask_b64 = None
        if mask_path and os.path.exists(mask_path):
            source_mask_b64 = self._mask_to_base64(mask_path, (width, height))
            source_processing = "inpainting"

        payload = {
            "prompt": f"{prompt}###{kwargs.get('negative_prompt', '')}"
            if kwargs.get("negative_prompt")
            else prompt,
            "params": {
                "sampler_name": kwargs.get("sampler_name", "k_euler_a"),
                "cfg_scale": float(kwargs.get("cfg", 7.0)),
                "denoising_strength": float(strength),
                "seed": str(kwargs.get("seed", "")),
                "steps": min(int(kwargs.get("steps", 30)), 50),
                "width": width,
                "height": height,
                "karras": True,
                "n": 1,
            },
            "source_image": img_b64,
            "source_processing": source_processing,
            "models": [kwargs.get("model", self.default_model)],
            "nsfw": False,
            "censor_nsfw": True,
            "trusted_workers": False,
        }
        if source_mask_b64:
            payload["source_mask"] = source_mask_b64

        logger.info(
            f"[AIHorde] Submitting {source_processing} job: "
            f"model={payload['models'][0]}, size={width}x{height}, strength={strength:.2f}"
        )

        job_id = await self._submit_job(payload)
        if not job_id:
            raise RuntimeError("[AIHorde] Failed to submit img2img job")

        img_ref = await self._wait_for_result(job_id)
        if not img_ref:
            raise RuntimeError(f"[AIHorde] img2img job {job_id} produced no result")

        out_path = os.path.join(
            self.storage_root, "assets", f"horde_img2img_{os.urandom(4).hex()}.png"
        )
        return await self._download_or_decode(img_ref, out_path)
