import os
from typing import Any

import torch
from PIL import Image

from core.exceptions.base import ProviderException
from core.config.loader import get_config
from core.generation.model_manager import ModelManager
from core.logging.logger import get_logger
from core.storage.asset_manager import AssetManager
from providers.generation.base import BaseGenerationProvider

logger = get_logger()


class ControlNetProvider(BaseGenerationProvider):
    def __init__(self):
        self.config = get_config()
        self.model_manager = ModelManager.get_instance()
        self.storage_root = self.config.get("storage.root", "./data")

    def _get_generator(self, seed: int) -> torch.Generator | None:
        if seed != -1:
            return torch.Generator(device=self.model_manager.device).manual_seed(seed)
        return None

    async def generate_image(self, prompt: str, **kwargs: Any) -> str:
        raise ProviderException(
            "controlnet",
            "ControlNetProvider.generate_image requires image, mask, and depth/control signal. Use image_to_image for constrained edits."
        )

    async def image_to_image(
        self,
        image_path: str,
        prompt: str,
        mask_path: str | None = None,
        control_image_path: str | None = None,
        **kwargs: Any,
    ) -> str:
        if not control_image_path:
            raise ProviderException(
                "controlnet",
                "ControlNetProvider requires depth/control image for geometry-preserving generation."
            )
        if not mask_path:
            raise ProviderException(
                "controlnet",
                "ControlNetProvider requires a mask for geometry-preserving generation."
            )

        import asyncio
        model_id = self.config.get("generation.inpaint_model")
        controlnet_id = self.config.get(
            "generation.controlnet_depth_model", "lllyasviel/control_v11f1p_sd15_depth"
        )

        pipe = await asyncio.to_thread(
            self.model_manager.load_pipeline,
            model_id, pipeline_type="controlnet_inpaint", controlnet_id=controlnet_id
        )

        resolution = kwargs.get("resolution", 512)
        init_image = AssetManager.get_instance().load_image(image_path).convert("RGB").resize((resolution, resolution))
        control_image = (
            AssetManager.get_instance().load_image(control_image_path).convert("RGB").resize((resolution, resolution))
        )

        seed = kwargs.get("seed", -1)
        generator = self._get_generator(seed)

        if mask_path:
            mask_image = AssetManager.get_instance().load_image(mask_path).convert("RGB").resize((resolution, resolution))
        else:
            raise ProviderException("controlnet", "ControlNetProvider requires mask_image.")

        logger.info(f"ControlNet Inpainting with prompt: {prompt}")

        def _run():
            return pipe(
                prompt=prompt,
                image=init_image,
                mask_image=mask_image,
                control_image=control_image,
                height=resolution,
                width=resolution,
                num_inference_steps=kwargs.get("steps", 20),
                guidance_scale=kwargs.get("cfg", 7.5),
                generator=generator,
                controlnet_conditioning_scale=kwargs.get("controlnet_scale", 1.0),
            ).images[0]

        result = await asyncio.to_thread(_run)

        output_path = os.path.join(
            self.storage_root, "assets", f"control_inpaint_{os.urandom(4).hex()}.png"
        )
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        result.save(output_path)
        return output_path
