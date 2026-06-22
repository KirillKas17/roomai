import os
from typing import Any

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from core.logging.logger import get_logger
from providers.generation.base import BaseGenerationProvider

logger = get_logger()

class LocalBasicProvider(BaseGenerationProvider):
    """
    A lightweight provider for mock editing using PIL/OpenCV.
    Simulates AI edits like removal, recoloring, etc.
    """
    def __init__(self, storage_root: str):
        self.storage_root = storage_root

    async def generate_image(self, prompt: str, **kwargs: Any) -> str:
        # Mock generation: just create a colored block with text
        img = Image.new('RGB', (512, 512), color=(73, 109, 137))
        path = os.path.join(self.storage_root, f"gen_{os.urandom(4).hex()}.png")
        img.save(path)
        return path

    async def image_to_image(
        self, 
        image_path: str, 
        prompt: str, 
        mask_path: str | None = None,
        edit_mode: str = "replace",
        **kwargs: Any
    ) -> str:
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Source image not found: {image_path}")

        base_img = Image.open(image_path).convert("RGBA")
        
        if mask_path and os.path.exists(mask_path):
            mask = Image.open(mask_path).convert("L")
            mask = mask.resize(base_img.size)
            
            from core.generation.image_processing.mask_processor import MaskProcessor
            if edit_mode == "remove":
                # Simulate removal by blurring
                blurred = base_img.filter(ImageFilter.GaussianBlur(radius=20)).convert("RGB")
                result = MaskProcessor.unified_blending_pipeline(
                    base_img.convert("RGB"), blurred, mask, sigma=3.0
                ).convert("RGBA")
            elif edit_mode == "recolor":
                # Simple hue shift simulation
                hsv = base_img.convert("HSV")
                data = np.array(hsv)
                data[..., 0] = (data[..., 0] + 50) % 255
                recolored = Image.fromarray(data, mode="HSV").convert("RGB")
                result = MaskProcessor.unified_blending_pipeline(
                    base_img.convert("RGB"), recolored, mask, sigma=3.0
                ).convert("RGBA")
            else: # replace or default
                # Just draw a mock overlay
                overlay = Image.new("RGBA", base_img.size, (255, 0, 0, 100))
                overlay_composed = Image.alpha_composite(base_img, overlay).convert("RGB")
                result = MaskProcessor.unified_blending_pipeline(
                    base_img.convert("RGB"), overlay_composed, mask, sigma=3.0
                ).convert("RGBA")
        else:
            # No mask, just apply global mock edit
            result = ImageOps.grayscale(base_img).convert("RGBA")

        output_path = os.path.join(os.path.dirname(image_path), f"edit_{os.urandom(4).hex()}.png")
        result.save(output_path)
        return output_path
