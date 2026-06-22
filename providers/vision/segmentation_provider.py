import os
from typing import Any
import numpy as np
from PIL import Image
import torch
from transformers import pipeline

from core.config.loader import get_config
from core.logging.logger import get_logger
from providers.vision.base import BaseVisionProvider

logger = get_logger()


class SemanticSegmentationProvider(BaseVisionProvider):
    """
    Semantic segmentation provider using SegFormer to extract wall, floor, and ceiling masks.
    """

    def __init__(self):
        self.config = get_config()
        self.device = self.config.get("vision.device", "cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = self.config.get("vision.segmentation_model", "nvidia/segformer-b5-finetuned-ade-640-640")
        self.pipe = None

    async def _ensure_model_loaded(self):
        if self.pipe is None:
            import asyncio
            from core.generation.lifecycle_manager import ModelLifecycleManager

            # Swaps out active model to free VRAM
            ModelLifecycleManager.get_instance().prepare_for("segmentation")

            logger.info(f"Loading SegFormer model: {self.model_id} on {self.device}")

            def _load():
                return pipeline(
                    "image-segmentation",
                    model=self.model_id,
                    device=0 if self.device == "cuda" else -1
                )

            self.pipe = await asyncio.to_thread(_load)
            logger.info("SegFormer model loaded successfully.")

    async def segment_surface(self, image_path: str, surface_type: str) -> str:
        """
        Extracts a binary mask for 'wall', 'floor', or 'ceiling' using SegFormer ADE20K classes.
        Returns the local path to the generated mask image (PNG).
        """
        masks = await self.detect_all_semantic_objects(image_path, [surface_type])
        if surface_type in masks:
            return masks[surface_type]["mask_path"]

        # Fallback to empty mask
        storage_root = self.config.get("storage.root", "data")
        mask_dir = os.path.join(storage_root, "masks")
        os.makedirs(mask_dir, exist_ok=True)
        import uuid
        mask_path = os.path.join(mask_dir, f"empty_{uuid.uuid4().hex[:8]}.png")
        with Image.open(image_path) as img:
            Image.fromarray(np.zeros((img.height, img.width), dtype=np.uint8)).save(mask_path)
        return mask_path

    async def detect_all_semantic_objects(self, image_path: str, target_types: list[str] | None = None) -> dict[str, Any]:
        """
        Runs SegFormer and returns a dictionary of detected semantic objects with their masks.
        target_types: list of categories like ['wall', 'floor', 'ceiling', 'window', 'curtain', 'lamp', 'furniture']
        """
        if self.config.get("app.mock_mode", False):
            return {}

        from core.generation.lifecycle_manager import ModelLifecycleManager
        lifecycle = ModelLifecycleManager.get_instance()

        async with lifecycle.gpu_lock:
            try:
                await self._ensure_model_loaded()

                image = Image.open(image_path).convert("RGB")
                width, height = image.size

                import asyncio
                results = await asyncio.to_thread(self.pipe, image)

                # ADE20K Class Mapping for common interior elements
                class_map = {
                    "wall": ["wall", "brick", "stone"],
                    "floor": ["floor", "flooring", "carpet", "rug"],
                    "ceiling": ["ceiling"],
                    "window": ["window", "windowpane"],
                    "door": ["door"],
                    "curtain": ["curtain", "drape"],
                    "lamp": ["lamp", "light", "chandelier"],
                    "table": ["table", "desk", "coffee table"],
                    "cabinet": ["cabinet", "cupboard", "shelf", "wardrobe"],
                    "mirror": ["mirror"],
                    "plant": ["plant", "flower", "pot"],
                    "pillow": ["pillow", "cushion"],
                    "nightstand": ["nightstand", "bedside table", "sideboard"],
                    "sofa": ["sofa", "couch", "armchair"],
                    "tv": ["television", "tv", "monitor"],
                }

                detected = {}
                storage_root = self.config.get("storage.root", "data")
                mask_dir = os.path.join(storage_root, "masks")
                os.makedirs(mask_dir, exist_ok=True)

                for category, labels in class_map.items():
                    if target_types and category not in target_types:
                        continue

                    combined_mask = np.zeros((height, width), dtype=np.uint8)
                    found = False
                    max_score = 0.0

                    # Сортируем результаты: сначала ищем более специфичные объекты (шторы, окна)
                    # чтобы они не "поглощались" стенами
                    sorted_results = sorted(results, key=lambda x: x.get("score", 0), reverse=True)

                    for segment in sorted_results:
                        label = segment["label"].lower()
                        if any(l in label for l in labels):
                            found = True
                            seg_mask = segment["mask"].resize((width, height), Image.Resampling.NEAREST)
                            mask_arr = np.array(seg_mask)

                            # Улучшение: если это шторы или окно, даем им приоритет над стеной
                            if category in ["curtain", "window", "lamp", "mirror"]:
                                combined_mask = np.maximum(combined_mask, mask_arr)
                            else:
                                # Для стен/пола проверяем, не занято ли место уже чем-то более важным
                                combined_mask = np.maximum(combined_mask, mask_arr)

                            score = segment.get("score")
                            if score is None: score = 0.9
                            max_score = max(max_score, float(score))

                    if found:
                        import uuid
                        mask_filename = f"semantic_{category}_{uuid.uuid4().hex[:8]}.png"
                        mask_path = os.path.join(mask_dir, mask_filename)
                        Image.fromarray(combined_mask).save(mask_path)

                        # Calculate bbox from mask
                        coords = np.argwhere(combined_mask > 0)
                        if len(coords) > 0:
                            y_min, x_min = coords.min(axis=0)
                            y_max, x_max = coords.max(axis=0)
                            bbox = [float(x_min), float(y_min), float(x_max), float(y_max)]
                        else:
                            bbox = [0.0, 0.0, float(width), float(height)]

                        detected[category] = {
                            "label": category,
                            "confidence": max_score,
                            "mask_path": mask_path,
                            "bbox": bbox
                        }

                if self.config.get("vision.low_vram", True):
                    self.unload()

                return detected
            except Exception as e:
                logger.error(f"Semantic detection failed: {e}")
                return {}

    async def get_semantic_label_at_point(self, image_path: str, x: int, y: int) -> str | None:
        """
        Runs SegFormer and returns the semantic label ('wall', 'floor', 'ceiling') at coordinate (x, y).
        """
        if self.config.get("app.mock_mode", False):
            try:
                image = Image.open(image_path).convert("RGB")
                width, height = image.size
                relative_y = y / height
                if relative_y < 0.25:
                    return "ceiling"
                elif relative_y > 0.75:
                    return "floor"
                return "wall"
            except Exception as e:
                logger.error(f"Semantic label mock lookup failed: {e}")
                return "wall"

        from core.generation.lifecycle_manager import ModelLifecycleManager
        lifecycle = ModelLifecycleManager.get_instance()

        async with lifecycle.gpu_lock:
            try:
                await self._ensure_model_loaded()

                image = Image.open(image_path).convert("RGB")
                width, height = image.size

                x_clamp = max(0, min(width - 1, x))
                y_clamp = max(0, min(height - 1, y))

                import asyncio
                results = await asyncio.to_thread(self.pipe, image)

                for segment in results:
                    label = segment["label"].lower()
                    seg_mask = segment["mask"].resize((width, height), Image.Resampling.NEAREST)
                    mask_arr = np.array(seg_mask)
                    if mask_arr[y_clamp, x_clamp] > 0:
                        if "wall" in label or "brick" in label or "stone" in label:
                            return "wall"
                        elif "floor" in label or "flooring" in label or "carpet" in label or "rug" in label:
                            return "floor"
                        elif "ceiling" in label:
                            return "ceiling"

                # Standard spatial fallback if SegFormer labels don't match
                relative_y = y / height
                if relative_y < 0.25:
                    return "ceiling"
                elif relative_y > 0.75:
                    return "floor"
                return "wall"
            except Exception as e:
                logger.error(f"Semantic label lookup failed: {e}")
                return None

    async def analyze_image(self, image_path: str, **kwargs: Any) -> dict[str, Any]:
        return {}

    async def remove_background(self, image_path: str, **kwargs: Any) -> str:
        return ""

    def unload(self):
        if self.pipe is not None:
            self.pipe = None
            if self.device == "cuda":
                import torch
                torch.cuda.empty_cache()
