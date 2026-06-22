from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

class BaseCLIPProvider(ABC):
    @abstractmethod
    async def encode_image(self, image_input: Any) -> List[float]:
        """
        Encode an image (path, URL, PIL Image, or base64 string) into a vector.
        """
        pass

    @abstractmethod
    async def encode_text(self, text: str) -> List[float]:
        """
        Encode text into a vector.
        """
        pass

class BaseAttributeExtractor(ABC):
    @abstractmethod
    async def extract_attributes(self, image_input: Any, title: Optional[str] = None) -> Dict[str, Any]:
        """
        Extract key attributes (type, color, material, style_hint) from an image and/or title.
        """
        pass
