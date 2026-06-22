from abc import ABC, abstractmethod
from typing import Any


class BaseVisionProvider(ABC):
    @abstractmethod
    async def analyze_image(self, image_path: str, **kwargs: Any) -> dict[str, Any]:
        """Analyze image and return metadata/features."""
        pass

    @abstractmethod
    async def remove_background(self, image_path: str, **kwargs: Any) -> str:
        """Remove background from image and return path to result."""
        pass
