from typing import Any
from providers.generation.diffusers_provider import DiffusersProvider


class SDXLInpaintProvider(DiffusersProvider):
    @property
    def supports_inpaint(self) -> bool:
        return True

    @property
    def supports_controlnet(self) -> bool:
        return True

    @property
    def supports_img2img(self) -> bool:
        return True

    @property
    def supports_low_vram(self) -> bool:
        return True

    async def generate_image(self, prompt: str, **kwargs: Any) -> str:
        model_id = self.config.get("generation.inpaint_model", "diffusers/stable-diffusion-xl-1.0-inpainting-0.1")
        kwargs.setdefault("model_id", model_id)
        return await super().generate_image(prompt, **kwargs)

    async def image_to_image(self, image_path: str, prompt: str, **kwargs: Any) -> str:
        model_id = self.config.get("generation.inpaint_model", "diffusers/stable-diffusion-xl-1.0-inpainting-0.1")
        kwargs.setdefault("model_id", model_id)
        return await super().image_to_image(image_path, prompt, **kwargs)
