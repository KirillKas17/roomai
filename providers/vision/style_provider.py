from typing import Any

from core.logging.logger import get_logger
from core.scene_analysis.scene_inference import build_scene_insights
from providers.vision.base import BaseVisionProvider

logger = get_logger()


class StyleProvider(BaseVisionProvider):
    """
    Анализ стиля интерьера по палитре и статистике изображения.
    Без random/mock — детерминированные эвристики.
    """

    def __init__(self):
        self.device = "cpu"

    async def analyze_image(
        self,
        image_path: str,
        detected_objects: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        objects = detected_objects or []
        insights = build_scene_insights(image_path, objects)
        logger.info(
            f"Style analysis {image_path}: {insights['style']} "
            f"(conf={insights['style_confidence']})"
        )
        return {
            "style": insights["style"],
            "confidence": insights["style_confidence"],
            "dominant_colors": insights["dominant_colors"],
            "room_type": insights["room_type"],
            "lighting": insights["lighting"],
        }

    async def remove_background(self, image_path: str, **kwargs: Any) -> str:
        return ""

    async def segment(self, image_path: str, click_points: Any = None) -> str:
        return ""
