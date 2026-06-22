import os
from typing import Any

import numpy as np
import torch
from PIL import Image
from transformers import pipeline

from core.config.loader import get_config
from core.logging.logger import get_logger
from providers.vision.base import BaseVisionProvider

logger = get_logger()

class DepthProvider(BaseVisionProvider):
    def __init__(self):
        self.config = get_config()
        self.device = self.config.get("vision.device", "cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = self.config.get("vision.depth_model", "depth-anything/Depth-Anything-V2-Large")
        self.pipe: Any | None = None

    async def _ensure_model_loaded(self):
        if self.pipe is None:
            import asyncio
            from core.generation.lifecycle_manager import ModelLifecycleManager
            ModelLifecycleManager.get_instance().prepare_for("depth")

            if self.device == "cuda" and torch.cuda.is_available():
                free_bytes, total_bytes = torch.cuda.mem_get_info()
                free_mb = free_bytes / (1024 * 1024)
                required_mb = 1200.0
                if free_mb < required_mb:
                    from core.exceptions.base import InsufficientVRAMError
                    raise InsufficientVRAMError(
                        f"Insufficient VRAM to load Depth Anything V2 model {self.model_id}",
                        required_mb=required_mb,
                        free_mb=free_mb
                    )

            logger.info(f"Loading Depth model {self.model_id}...")
            
            def _load():
                return pipeline(
                    "depth-estimation", 
                    model=self.model_id, 
                    device=0 if self.device == "cuda" else -1
                )
            
            self.pipe = await asyncio.to_thread(_load)
            logger.info("Depth model loaded successfully.")

    async def estimate_depth(self, image_path: str) -> str:
        """
        Implementation of estimate_depth from GEMINI.md.
        Returns a normalized depth map path (grayscale PNG).
        """
        if self.config.get("app.mock_mode", False):
            storage_root = self.config.get("storage.root", "data")
            depth_dir = os.path.join(storage_root, "depth")
            os.makedirs(depth_dir, exist_ok=True)
            import uuid
            depth_filename = f"depth_{uuid.uuid4()}.png"
            depth_path = os.path.join(depth_dir, depth_filename)
            dummy_img = Image.fromarray(np.zeros((384, 384), dtype=np.uint8))
            dummy_img.save(depth_path)
            logger.info(f"DepthProvider mock_mode: Saved dummy depth map to {depth_path}")
            return depth_path

        from core.generation.lifecycle_manager import ModelLifecycleManager
        lifecycle = ModelLifecycleManager.get_instance()

        async with lifecycle.gpu_lock:
            try:
                await self._ensure_model_loaded()
                
                image = Image.open(image_path).convert("RGB")
                import asyncio
                res = await asyncio.to_thread(self.pipe, image)
                depth = res["depth"]
                
                # depth is a PIL image, but let's ensure it's normalized 0-255 grayscale
                depth_np = np.array(depth)
                
                # Normalize to 0-255 if not already
                if depth_np.max() > 0:
                    depth_np = (depth_np - depth_np.min()) / (depth_np.max() - depth_np.min()) * 255.0
                depth_img = Image.fromarray(depth_np.astype(np.uint8))
                
                # Save depth map
                storage_root = self.config.get("storage.root", "data")
                depth_dir = os.path.join(storage_root, "depth")
                os.makedirs(depth_dir, exist_ok=True)
                
                import uuid
                depth_filename = f"depth_{uuid.uuid4()}.png"
                depth_path = os.path.join(depth_dir, depth_filename)
                depth_img.save(depth_path)
                
                # VRAM Safety
                if self.config.get("vision.low_vram", True):
                    self.unload()
                    
                return depth_path
                
            except Exception as e:
                logger.error(f"Depth estimation failed: {e}")
                raise

    async def segment(self, image_path: str, click_points: list[dict[str, Any]] | None = None) -> str:
        raise NotImplementedError("Use SAMProvider for segmentation")

    async def analyze_image(self, image_path: str, **kwargs: Any) -> dict[str, Any]:
        return {}

    async def remove_background(self, image_path: str, **kwargs: Any) -> str:
        return ""

    def unload(self):
        if self.pipe is not None:
            logger.info("Unloading Depth model...")
            self.pipe = None
            if self.device == "cuda":
                torch.cuda.empty_cache()
