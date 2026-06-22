from typing import Any
from providers.generation.huggingface_provider import HuggingFaceProvider


class FluxProvider(HuggingFaceProvider):
    @property
    def supports_inpaint(self) -> bool:
        return False

    @property
    def supports_controlnet(self) -> bool:
        return False

    @property
    def supports_img2img(self) -> bool:
        return False

    @property
    def supports_low_vram(self) -> bool:
        # Runs via cloud API so it is friendly to low local VRAM
        return True

    async def generate_image(self, prompt: str, **kwargs: Any) -> str:
        model_id = self.config.get("generation.huggingface.model_id", "black-forest-labs/FLUX.1-schnell")
        kwargs.setdefault("model_id", model_id)
        return await super().generate_image(prompt, **kwargs)

    async def image_to_image(self, image_path: str, prompt: str, **kwargs: Any) -> str:
        # FLUX.1-schnell through HF Inference usually doesn't support img2img, 
        # so we disable or raise appropriate error.
        raise NotImplementedError("FluxProvider does not support image_to_image in this mode.")
