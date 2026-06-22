from abc import ABC, abstractmethod
from typing import Any


class BaseGenerationProvider(ABC):
    @property
    def supports_inpaint(self) -> bool:
        return True

    @property
    def supports_controlnet(self) -> bool:
        return False

    @property
    def supports_img2img(self) -> bool:
        return True

    @property
    def supports_low_vram(self) -> bool:
        return False

    @abstractmethod
    async def generate_image(
        self,
        prompt: str,
        negative_prompt: str | None = None,
        width: int = 512,
        height: int = 512,
        num_inference_steps: int = 30,
        **kwargs: Any
    ) -> str:
        """Generate image and return path or base64."""
        pass

    @abstractmethod
    async def image_to_image(
        self,
        image_path: str,
        prompt: str,
        strength: float = 0.8,
        **kwargs: Any
    ) -> str:
        """Perform image-to-image transformation."""
        pass
