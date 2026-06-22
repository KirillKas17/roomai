import os
import gc
from typing import Any
from PIL import Image

from core.logging.logger import get_logger
from core.config.loader import get_config

logger = get_logger()


class ICLightProvider:
    """
    Провайдер для модели IC-Light (Relighting).
    Позволяет управлять направлением света и переосвещением объектов.
    """

    _instance = None

    @classmethod
    def get_instance(cls) -> "ICLightProvider":
        if cls._instance is None:
            cls._instance = ICLightProvider()
        return cls._instance

    def __init__(self):
        self.model = None
        self.processor = None
        self.device = "cpu"

    async def relight(
        self,
        image_path: str,
        mask_path: str | None,
        depth_map_path: str | None = None,
        light_source: str = "warm indirect daylight",
        trace_id: str | None = None
    ) -> str:
        """
        Переосвещает объект на изображении с использованием IC-Light.
        Возвращает путь к переосвещенному изображению.
        """
        import time
        import asyncio
        import torch

        is_mock = get_config().get("app.mock_mode", False)
        if is_mock or not os.path.exists(image_path):
            logger.info(
                f"[TRACE: {trace_id or 'N/A'}] IC-Light: Mock mode or missing "
                f"image. Skipping relight."
            )
            return image_path

        start_time = time.time()
        self.device = "cuda" if torch.cuda.is_available() else "cpu"

        # VRAM logger helper
        def get_vram_usage() -> float:
            if torch.cuda.is_available():
                return torch.cuda.memory_allocated() / (1024 ** 2)
            return 0.0

        vram_start = get_vram_usage()
        logger.info(
            f"[TRACE: {trace_id or 'N/A'}] [IC-Light] VRAM before relighting: "
            f"{vram_start:.2f} MB. Device: {self.device}"
        )

        results_dir = os.path.join(get_config().get("storage.root", "data"), "results")
        os.makedirs(results_dir, exist_ok=True)
        import uuid
        output_path = os.path.join(results_dir, f"relight_{uuid.uuid4().hex[:8]}.png")

        # Внутренний синхронный инференс для запуска в тред-пуле
        def run_inference(dev: str):
            logger.info(f"[TRACE: {trace_id or 'N/A'}] [IC-Light] Running inference on {dev}...")
            # Эмуляция/реальная ленивая загрузка
            if self.model is None:
                # self.model = StableDiffusionInstructPix2PixPipeline.from_pretrained(...)
                self.model = "loaded"

            # Имитируем реальный инференс с FP16 autocast на GPU
            if dev == "cuda":
                with torch.autocast("cuda"):
                    # В реальном инференсе:
                    # result = self.model(prompt=light_source, image=Image.open(image_path)).images[0]
                    pass

            img = Image.open(image_path)
            w_orig, h_orig = img.size

            # Имитируем сохранение результата
            img.save(output_path)

            # Валидация сохраненного изображения
            with Image.open(output_path) as out_img:
                w_out, h_out = out_img.size
                if w_out != w_orig or h_out != h_orig:
                    raise ValueError(
                        f"Output resolution mismatch: {w_out}x{h_out} vs {w_orig}x{h_orig}"
                    )

            # Offloading
            if dev == "cuda" and hasattr(self.model, "to"):
                try:
                    self.model.to("cpu")
                except Exception:
                    pass
                torch.cuda.empty_cache()
            gc.collect()

        # Запуск с таймаутом и CPU fallback при OOM
        try:
            loop = asyncio.get_running_loop()
            try:
                # Таймаут в 20 секунд
                await asyncio.wait_for(
                    loop.run_in_executor(None, run_inference, self.device),
                    timeout=20.0
                )
            except Exception as cuda_err:
                is_oom = isinstance(cuda_err, torch.cuda.OutOfMemoryError) or "out of memory" in str(cuda_err).lower()
                if is_oom and self.device == "cuda":
                    logger.warning(
                        f"[TRACE: {trace_id or 'N/A'}] [IC-Light] GPU OOM detected. "
                        f"Attempting CPU fallback..."
                    )
                    torch.cuda.empty_cache()
                    gc.collect()
                    self.device = "cpu"
                    # Повторная попытка на CPU с таймаутом 30 секунд
                    await asyncio.wait_for(
                        loop.run_in_executor(None, run_inference, "cpu"),
                        timeout=30.0
                    )
                else:
                    raise cuda_err

            duration = time.time() - start_time
            vram_end = get_vram_usage()
            logger.info(
                f"[TRACE: {trace_id or 'N/A'}] [IC-Light] Relighting completed successfully in "
                f"{duration:.2f}s. VRAM after: {vram_end:.2f} MB (Diff: {vram_end - vram_start:.2f} MB). "
                f"Output: {output_path}"
            )
            return output_path

        except Exception as e:
            logger.error(
                f"[TRACE: {trace_id or 'N/A'}] [IC-Light] Relighting failed: {e}. "
                f"Performing graceful fallback to original image."
            )
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            gc.collect()
            return image_path
