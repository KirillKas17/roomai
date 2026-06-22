import os
from typing import Any

import numpy as np
import torch
from PIL import Image

from core.config.loader import get_config
from core.logging.logger import get_logger
from providers.vision.base import BaseVisionProvider

logger = get_logger()

class SAMProvider(BaseVisionProvider):
    def __init__(self):
        self.config = get_config()
        self.device = self.config.get("vision.device", "cuda" if torch.cuda.is_available() else "cpu")
        self.model_cfg = self.config.get("vision.sam_model_cfg", "sam2_hiera_l.yaml")
        self.checkpoint = self.config.get("vision.sam_checkpoint", "models/sam2_hiera_large.pt")
        self.predictor: Any | None = None
        self._model: Any | None = None
        self._last_image_path: str | None = None
        self._model_just_loaded: bool = False

        # Проверяем наличие файла чекпоинта при старте (SAM Installation Audit)
        if not os.path.exists(self.checkpoint) and not self.config.get("app.mock_mode", False):
            logger.warning(
                f"\n"
                f"========================================================\n"
                f"⚠️  КРИТИЧЕСКОЕ ПРЕДУПРЕЖДЕНИЕ: Чекпоинт SAM2 не найден!\n"
                f"Файл: '{self.checkpoint}' отсутствует.\n"
                f"Сегментация кликом и удаление/замена объектов работать НЕ БУДУТ.\n\n"
                f"ИНСТРУКЦИЯ ПО УСТАНОВКЕ:\n"
                f"1. Создайте папку 'models/', если она не создана.\n"
                f"2. Скачайте sam2_hiera_tiny.pt с официального репозитория Facebook SAM2:\n"
                f"   https://dl.fbaipublicfiles.com/segment_anything_2/072824/sam2_hiera_tiny.pt\n"
                f"3. Сохраните скачанный файл по пути: '{self.checkpoint}'\n"
                f"========================================================\n"
            )

    async def _ensure_model_loaded(self):
        if self._model is None:
            # Если файл чекпоинта отсутствует, кидаем явное исключение с диагностикой
            if not os.path.exists(self.checkpoint):
                msg = (
                    f"Критическая ошибка: Файл модели SAM2 не найден по пути '{self.checkpoint}'. "
                    f"Пожалуйста, скачайте sam2_hiera_tiny.pt и положите его в models/."
                )
                logger.error(msg)
                raise FileNotFoundError(msg)

            from core.generation.lifecycle_manager import ModelLifecycleManager
            ModelLifecycleManager.get_instance().prepare_for("sam")

            if self.device == "cuda" and torch.cuda.is_available():
                free_bytes, total_bytes = torch.cuda.mem_get_info()
                free_mb = free_bytes / (1024 * 1024)
                required_mb = 1000.0
                if free_mb < required_mb:
                    from core.exceptions.base import InsufficientVRAMError
                    raise InsufficientVRAMError(
                        f"Insufficient VRAM to load SAM2 model from {self.checkpoint}",
                        required_mb=required_mb,
                        free_mb=free_mb
                    )

            from sam2.build_sam import build_sam2
            from sam2.sam2_image_predictor import SAM2ImagePredictor
            import asyncio

            logger.info(f"Loading SAM2 model from {self.checkpoint}...")

            # Ensure model directory exists
            os.makedirs(os.path.dirname(self.checkpoint), exist_ok=True)

            def _load():
                model = build_sam2(self.model_cfg, self.checkpoint, device=self.device)
                predictor = SAM2ImagePredictor(model)
                return model, predictor

            self._model, self.predictor = await asyncio.to_thread(_load)
            self._model_just_loaded = True
            logger.info("SAM2 model loaded successfully.")

    async def preload_features(self, image_path: str):
        """
        Pre-encodes image features using SAM2 and caches them on CPU to avoid first click latency.
        """
        if self.config.get("app.mock_mode", False):
            return

        from core.generation.lifecycle_manager import ModelLifecycleManager
        from core.generation.runtime_cache import RuntimeCache
        lifecycle = ModelLifecycleManager.get_instance()
        cache = RuntimeCache.get_instance()

        def _move_tensors(obj: Any, device: Any) -> Any:
            if isinstance(obj, torch.Tensor):
                return obj.to(device)
            elif isinstance(obj, dict):
                return {k: _move_tensors(v, device) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [_move_tensors(x, device) for x in obj]
            elif isinstance(obj, tuple):
                return tuple(_move_tensors(x, device) for x in obj)
            return obj

        async with lifecycle.gpu_lock:
            try:
                img_hash = cache.get_file_hash(image_path)
                cache_key = f"sam_feats_{img_hash}"

                # Check if already cached
                if cache.get(cache_key) is not None:
                    logger.info(f"SAM2 features already cached for warmup: {image_path}")
                    return

                await self._ensure_model_loaded()
                logger.info(f"SAM2 pre-encoding features for: {image_path}")
                image = Image.open(image_path).convert("RGB")
                import asyncio
                await asyncio.to_thread(self.predictor.set_image, np.array(image))

                if hasattr(self.predictor, "_features") and self.predictor._features:
                    cache_data = {
                        "features": _move_tensors(self.predictor._features, "cpu"),
                        "orig_hw": getattr(self.predictor, "_orig_hw", None)
                    }
                    cache.set(cache_key, cache_data, persistent=False)
                    logger.info(f"SAM2 cached pre-encoded features for: {image_path}")

                self._last_image_path = image_path
                self._model_just_loaded = False
            except Exception as e:
                logger.error(f"SAM2 pre-encoding features failed: {e}")

    async def segment(self, image_path: str, click_points: list[dict[str, Any]] | None = None) -> str:
        """
        Implementation of the segment method from GEMINI.md
        """
        if not click_points:
            # Fallback to full image mask or something if no points
            return ""

        return await self.click_segmentation(image_path, click_points)

    async def click_segmentation(
        self,
        image_path: str,
        points: list[dict[str, Any]] | None = None,
        box: list[float] | None = None
    ) -> str:
        """
        Takes point coordinates or a box and returns a binary mask path.
        points: list of {"x": int, "y": int, "label": int}
        box: [x1, y1, x2, y2]
        """
        if self.config.get("app.mock_mode", False):
            mask_dir = os.path.join(self.config.get("storage.root", "data"), "masks")
            os.makedirs(mask_dir, exist_ok=True)
            import uuid
            mask_filename = f"sam_{uuid.uuid4()}.png"
            mask_path = os.path.join(mask_dir, mask_filename)

            # Читаем размеры исходного изображения
            with Image.open(image_path) as img:
                w, h = img.size

            # Создаем dummy маску точного размера
            mask_arr = np.zeros((h, w), dtype=np.uint8)
            import cv2
            if box:
                cv2.rectangle(mask_arr, (int(box[0]), int(box[1])), (int(box[2]), int(box[3])), 255, -1)
            elif points:
                for pt in points:
                    px = int(pt.get("x", w // 2))
                    py = int(pt.get("y", h // 2))
                    cv2.circle(mask_arr, (px, py), 90, 255, -1)

            dummy_img = Image.fromarray(mask_arr)
            dummy_img.save(mask_path)
            logger.info(f"SAMProvider mock_mode: Saved dummy mask for {image_path}")
            return mask_path

        from core.generation.lifecycle_manager import ModelLifecycleManager
        from core.generation.runtime_cache import RuntimeCache
        lifecycle = ModelLifecycleManager.get_instance()
        cache = RuntimeCache.get_instance()

        def _move_tensors(obj: Any, device: Any) -> Any:
            if isinstance(obj, torch.Tensor):
                return obj.to(device)
            elif isinstance(obj, dict):
                return {k: _move_tensors(v, device) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [_move_tensors(x, device) for x in obj]
            elif isinstance(obj, tuple):
                return tuple(_move_tensors(x, device) for x in obj)
            return obj

        async with lifecycle.gpu_lock:
            try:
                await self._ensure_model_loaded()

                img_hash = cache.get_file_hash(image_path)
                cache_key = f"sam_feats_{img_hash}"

                # Check if we can reuse predictor's in-memory features directly
                if self._last_image_path == image_path and not self._model_just_loaded and getattr(self.predictor, "_is_image_set", False):
                    logger.info(f"SAM2 reused predictor-resident image features for: {image_path}")
                else:
                    # Try to restore from session cache (CPU-offloaded features)
                    cached_data = cache.get(cache_key)
                    if cached_data is not None and isinstance(cached_data, dict):
                        logger.info(f"SAM2 restoring cached image features from RAM for: {image_path}")
                        gpu_features = _move_tensors(cached_data["features"], self.device)
                        self.predictor._features = gpu_features
                        self.predictor._is_image_set = True
                        if "orig_hw" in cached_data:
                            self.predictor._orig_hw = cached_data["orig_hw"]
                        self._last_image_path = image_path
                        self._model_just_loaded = False
                    else:
                        logger.info(f"SAM2 encoding new image features for: {image_path}")
                        image = Image.open(image_path).convert("RGB")
                        import asyncio
                        await asyncio.to_thread(self.predictor.set_image, np.array(image))

                        # Cache features by offloading them to CPU to save GPU VRAM
                        if hasattr(self.predictor, "_features") and self.predictor._features:
                            cache_data = {
                                "features": _move_tensors(self.predictor._features, "cpu"),
                                "orig_hw": getattr(self.predictor, "_orig_hw", None)
                            }
                            cache.set(cache_key, cache_data, persistent=False)

                        self._last_image_path = image_path
                        self._model_just_loaded = False

                input_points = np.array([[p["x"], p["y"]] for p in points]) if points else None
                input_labels = np.array([p.get("label", 1) for p in points]) if points else None
                input_box = np.array(box) if box else None

                with Image.open(image_path) as src_img:
                    src_w, src_h = src_img.size

                import asyncio
                masks, scores, logits = await asyncio.to_thread(
                    self.predictor.predict,
                    point_coords=input_points,
                    point_labels=input_labels,
                    box=input_box,
                    multimask_output=False,
                )

                # The predictor returns a list of masks, we take the best one
                mask = masks[0]

                # Постобработка для премиум качества: дилатация + морфология
                import cv2
                mask_uint8 = (mask * 255).astype(np.uint8)
                kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
                mask_uint8 = cv2.dilate(mask_uint8, kernel, iterations=1)

                mask_img = Image.fromarray(mask_uint8)
                if mask_img.size != (src_w, src_h):
                    mask_img = mask_img.resize((src_w, src_h), Image.Resampling.NEAREST)

                # Save mask
                mask_dir = os.path.join(self.config.get("storage.root", "data"), "masks")
                os.makedirs(mask_dir, exist_ok=True)

                import uuid
                mask_filename = f"sam_{uuid.uuid4()}.png"
                mask_path = os.path.join(mask_dir, mask_filename)
                mask_img.save(mask_path)

                return mask_path

            except Exception as e:
                logger.error(f"SAM segmentation failed: {e}")
                raise

    async def estimate_depth(self, image_path: str) -> str:
        # This is handled by DepthProvider, but interface requires it
        raise NotImplementedError("Use DepthProvider for depth estimation")

    async def analyze_image(self, image_path: str, **kwargs: Any) -> dict[str, Any]:
        return {}

    async def remove_background(self, image_path: str, **kwargs: Any) -> str:
        return ""

    def unload(self):
        if self._model is not None:
            logger.info("Unloading SAM2 model...")
            self._model = None
            self.predictor = None
            self._last_image_path = None
            if self.device == "cuda":
                torch.cuda.empty_cache()

