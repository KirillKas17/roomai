import os
from typing import Any

import torch
from PIL import Image

from core.config.loader import get_config
from core.generation.model_manager import ModelManager
from core.logging.logger import get_logger
from core.storage.asset_manager import AssetManager
from providers.generation.base import BaseGenerationProvider

logger = get_logger()


class DiffusersProvider(BaseGenerationProvider):
    def __init__(self):
        self.config = get_config()
        self.model_manager = ModelManager.get_instance()
        self.storage_root = self.config.get("storage.root", "./data")

    def _get_generator(self, seed: int) -> torch.Generator | None:
        if seed != -1:
            return torch.Generator(device=self.model_manager.device).manual_seed(seed)
        return None

    def _preprocess_image(self, image: Image.Image, target_resolution: int) -> Image.Image:
        """Resizes image maintaining aspect ratio, ensuring dimensions are multiples of 8."""
        w, h = image.size
        aspect_ratio = w / h

        if w > h:
            new_w = target_resolution
            new_h = int(target_resolution / aspect_ratio)
        else:
            new_h = target_resolution
            new_w = int(target_resolution * aspect_ratio)

        # SD needs multiples of 8
        new_w = (new_w // 8) * 8
        new_h = (new_h // 8) * 8

        return image.resize((new_w, new_h), resample=Image.LANCZOS)

    async def generate_image(self, prompt: str, **kwargs: Any) -> str:
        import asyncio
        model_id = self.config.get("generation.default_model")
        pipe = await asyncio.to_thread(self.model_manager.load_pipeline, model_id, "txt2img")

        steps = kwargs.get("steps", 20)
        guidance_scale = kwargs.get("cfg", 7.5)
        seed = kwargs.get("seed", -1)
        generator = self._get_generator(seed)

        resolution = kwargs.get("resolution", 512)
        # For txt2img we use resolution as width/height or maintain 1:1 if not specified
        width = (resolution // 8) * 8
        height = (resolution // 8) * 8

        logger.info(f"Generating image with prompt: {prompt}")

        def _run():
            return pipe(
                prompt=prompt,
                negative_prompt=kwargs.get("negative_prompt", ""),
                num_inference_steps=steps,
                guidance_scale=guidance_scale,
                generator=generator,
                width=width,
                height=height,
            ).images[0]

        result = await asyncio.to_thread(_run)

        output_path = os.path.join(self.storage_root, "assets", f"gen_{os.urandom(4).hex()}.png")
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        result.save(output_path)
        return output_path

    async def image_to_image(
        self,
        image_path: str,
        prompt: str,
        mask_path: str | None = None,
        edit_mode: str = "replace",
        **kwargs: Any,
    ) -> str:
        logger.info(f"Starting image_to_image. Image: {image_path}, Mask: {mask_path}")
        if mask_path:
            return await self._inpaint(image_path, mask_path, prompt, **kwargs)

        import asyncio
        model_id = self.config.get("generation.default_model")
        pipe = await asyncio.to_thread(self.model_manager.load_pipeline, model_id, "img2img")

        resolution = kwargs.get("resolution", 512)
        raw_image = AssetManager.get_instance().load_image(image_path).convert("RGB")
        init_image = self._preprocess_image(raw_image, resolution)

        seed = kwargs.get("seed", -1)
        generator = self._get_generator(seed)

        def _run():
            return pipe(
                prompt=prompt,
                image=init_image,
                strength=kwargs.get("strength", 0.75),
                num_inference_steps=kwargs.get("steps", 20),
                guidance_scale=kwargs.get("cfg", 7.5),
                generator=generator,
            ).images[0]

        result = await asyncio.to_thread(_run)

        output_path = os.path.join(self.storage_root, "assets", f"edit_{os.urandom(4).hex()}.png")
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        result.save(output_path)
        return output_path

    def load(self):
        # We don't load a specific model until generate is called
        # but we can ensure model manager is ready
        pass

    def unload(self):
        logger.info("DiffusersProvider: triggering global ModelManager unload.")
        self.model_manager.unload_model()

    async def _inpaint(self, image_path: str, mask_path: str, prompt: str, **kwargs: Any) -> str:
        import asyncio
        model_id = self.config.get("generation.inpaint_model")
        pipe = await asyncio.to_thread(self.model_manager.load_pipeline, model_id, "inpaint")

        resolution = kwargs.get("resolution", 512)
        raw_image = AssetManager.get_instance().load_image(image_path).convert("RGB")
        init_image = self._preprocess_image(raw_image, resolution)

        # Resize mask to MATCH the preprocessed init_image
        new_w, new_h = init_image.size
        mask_image = AssetManager.get_instance().load_image(mask_path).convert("L").resize((new_w, new_h), resample=Image.NEAREST)

        # Debug mask statistics
        mask_data = list(mask_image.getdata())
        mask_max = max(mask_data)
        mask_avg = sum(mask_data) / len(mask_data)
        logger.info(f"Mask stats: max={mask_max}, avg={mask_avg:.2f}")

        if mask_max == 0:
            logger.warning("Mask is completely black! Generation might not change anything.")

        seed = kwargs.get("seed", -1)
        generator = self._get_generator(seed)

        logger.info(f"Inpainting with prompt: {prompt}")

        # Explicitly set strength to 1.0 for full repaint in masked area
        def _run():
            return pipe(
                prompt=prompt,
                image=init_image,
                mask_image=mask_image,
                height=new_h,
                width=new_w,
                strength=kwargs.get("strength", 1.0),
                num_inference_steps=kwargs.get("steps", 20),
                guidance_scale=kwargs.get("cfg", 7.5),
                generator=generator,
            ).images[0]

        result = await asyncio.to_thread(_run)

        output_path = os.path.join(
            self.storage_root, "assets", f"inpaint_{os.urandom(4).hex()}.png"
        )
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        result.save(output_path)
        return output_path
