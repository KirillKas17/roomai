from typing import Any

import torch
from ultralytics import YOLO
from PIL import Image
import numpy as np
import os
import uuid
import io

from core.config.loader import get_config
from core.logging.logger import get_logger
from core.storage.asset_manager import AssetManager

logger = get_logger()

class YOLOProvider:
    _instance = None

    def __init__(self):
        self.config = get_config()
        self.model: YOLO | None = None
        self.model_name = self.config.get("vision.yolo_model", "yolov8n.pt")
        self.device = self.config.get("generation.device", "cuda")

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def load(self):
        if self.model is None:
            logger.info(f"Loading YOLO model: {self.model_name}")
            # YOLO(model_name) will download weights to current dir or cache if not exists
            self.model = YOLO(self.model_name)
            self.model.to(self.device)

    def unload(self):
        if self.model is not None:
            logger.info(f"Unloading YOLO model: {self.model_name}")
            # Move to CPU first to be sure
            self.model.to("cpu")
            del self.model
            self.model = None
            if self.device == "cuda":
                torch.cuda.empty_cache()

    async def detect(self, image_path: str) -> list[dict[str, Any]]:
        from core.generation.runtime_cache import RuntimeCache
        cache = RuntimeCache.get_instance()
        img_hash = cache.get_file_hash(image_path)
        cache_key = f"yolo_detect_{img_hash}"

        # Check cache first
        cached_result = cache.get(cache_key)
        if cached_result is not None:
            logger.info(f"YOLO reused cached detections for: {image_path}")
            return cached_result

        if self.config.get("app.mock_mode", False):
            mock_objects = [{"label": "chair", "confidence": 0.9, "bbox": [10.0, 20.0, 100.0, 200.0]}]
            cache.set(cache_key, mock_objects)
            return mock_objects

        try:
            # 1. Ensure model is loaded (synchronous load inside thread)
            def _sync_inference():
                self.load()
                # Run inference with lower threshold to detect more interior items
                return self.model(image_path, verbose=False, conf=0.15)[0]

            import asyncio
            results = await asyncio.to_thread(_sync_inference)

            detected_objects = []
            asset_mgr = AssetManager.get_instance()

            for i, box in enumerate(results.boxes):
                cls_id = int(box.cls[0])
                label = results.names[cls_id]
                conf = float(box.conf[0])
                bbox = box.xyxy[0].tolist() # [x1, y1, x2, y2]

                mask_path = None
                # Check if we have masks (YOLOv8-seg)
                if hasattr(results, 'masks') and results.masks is not None:
                    try:
                        # Extract mask for this box
                        mask_data = results.masks.data[i].cpu().numpy()
                        # Resize to original image size
                        mask_img = Image.fromarray((mask_data * 255).astype(np.uint8))
                        orig_h, orig_w = results.orig_shape
                        mask_img = mask_img.resize((orig_w, orig_h), Image.Resampling.NEAREST)

                        # PRODUCTION: Use AssetManager instead of direct OS paths to support Cloud Sync
                        uri = asset_mgr.create_uri(None, "masks", "png")
                        buffer = io.BytesIO()
                        mask_img.save(buffer, format="PNG")
                        buffer.seek(0)
                        mask_path = await asset_mgr.save_asset(uri, buffer)
                    except Exception as e:
                        logger.warning(f"Failed to extract YOLO mask via AssetManager: {e}")

                detected_objects.append({
                    "label": label,
                    "confidence": conf,
                    "bbox": [round(v, 2) for v in bbox],
                    "mask_path": mask_path
                })

            cache.set(cache_key, detected_objects)
            return detected_objects
        except Exception as e:
            logger.error(f"YOLO Detection failed: {e}")
            return []
        finally:
            # As per requirement Part 12, we should probably unload if memory is tight
            # But maybe we keep it for the duration of the request?
            # For now, let's keep it until explicitly unloaded or managed by a lifecycle manager.
            pass
