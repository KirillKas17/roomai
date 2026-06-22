import os
from typing import Any
from PIL import Image

from core.config.loader import get_config
from core.logging.logger import get_logger
from providers.vision.base import BaseVisionProvider

logger = get_logger()


class SceneClassifierProvider(BaseVisionProvider):
    def __init__(self):
        self.config = get_config()
        self._initialized = True

    async def classify_scene(self, image_path: str) -> dict[str, Any]:
        from core.scene_analysis.scene_inference import _load_image_stats, detect_finish_state, infer_room_type, infer_style, infer_lighting
        from providers.vision.object_detection.yolo_provider import YOLOProvider

        try:
            yolo_objects = await YOLOProvider.get_instance().detect(image_path)
            labels = [obj["label"].lower() for obj in yolo_objects]
        except Exception as e:
            logger.warning(f"SceneClassifier: YOLO detection failed: {e}")
            labels = []

        exterior_signals = {"car", "truck", "traffic light", "fire hydrant", "stop sign", "bicycle", "bench", "tree", "plant"}
        labels_set = set(labels)

        # Infer room type from YOLO
        room_type, room_conf = infer_room_type(labels)

        filename = os.path.basename(image_path).lower()
        if "ext" in filename or "facade" in filename or (len(labels_set & exterior_signals) > len(labels_set - exterior_signals) and len(labels_set & exterior_signals) > 0):
            scene_type = "exterior"
            room_type = "facade"
            space_category = "commercial"
        else:
            scene_type = "interior"
            if room_type in ("office", "dining_room") and len(labels) > 6:
                space_category = "commercial"
            else:
                space_category = "residential"

        # Image statistics for style and lighting
        try:
            stats = _load_image_stats(image_path)
            lighting_quality, _ = infer_lighting(stats)
            style, _ = infer_style(stats, room_type)
        except Exception as e:
            logger.warning(f"SceneClassifier: Stats inference failed: {e}")
            lighting_quality = "balanced"
            style = "modern"

        finish_info = detect_finish_state(image_path)
        finish_state = finish_info["finish_state"]
        finish_score = finish_info["finish_score"]

        # In heuristic mode we act conservatively if confidence is low or we have few detections
        conservative_mode = len(labels) < 2
        confidence_scores = {"heuristic": 0.90 if len(labels) >= 2 else 0.50}

        result = {
            "scene_type": scene_type,
            "space_category": space_category,
            "occupancy_type": space_category,
            "room_type": room_type,
            "finish_state": finish_state,
            "finish_score": finish_score,
            "lighting_quality": lighting_quality,
            "style": style,
            "confidence_scores": confidence_scores,
            "dinov2_features": [],
            "conservative_mode": conservative_mode,
            "preserve_geometry": True if conservative_mode else False,
            "method": "heuristic"
        }

        logger.info(f"SceneClassifier final result: {result}")
        return result

    async def analyze_image(self, image_path: str, **kwargs: Any) -> dict[str, Any]:
        return await self.classify_scene(image_path)

    async def remove_background(self, image_path: str, **kwargs: Any) -> str:
        return ""

    def unload(self):
        pass
