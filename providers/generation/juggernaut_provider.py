from typing import Any
from providers.generation.diffusers_provider import DiffusersProvider


class JuggernautProvider(DiffusersProvider):
    @property
    def supports_inpaint(self) -> bool:
        # Primarily for full redesign / style transfer
        return False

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
        model_id = self.config.get("generation.juggernaut_model", "Lykon/juggernaut-xl-v8")
        kwargs.setdefault("model_id", model_id)
        return await super().generate_image(prompt, **kwargs)

    async def image_to_image(self, image_path: str, prompt: str, **kwargs: Any) -> str:
        model_id = self.config.get("generation.juggernaut_model", "Lykon/juggernaut-xl-v8")
        kwargs.setdefault("model_id", model_id)
        return await super().image_to_image(image_path, prompt, **kwargs)
