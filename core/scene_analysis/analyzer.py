from typing import Any

from api.dto.models import SceneAnalysisDTO
from core.logging.logger import get_logger
from core.scene_analysis.scene_graph import SceneGraphBuilder

logger = get_logger()

ROOM_LABELS_RU = {
    "living_room": "гостиная",
    "bedroom": "спальня",
    "kitchen": "кухня",
    "bathroom": "ванная",
    "dining_room": "столовая",
    "office": "кабинет",
}

LIGHTING_LABELS_RU = {
    "bright_natural": "яркий естественный свет",
    "well_lit": "хорошее освещение",
    "moody_dim": "приглушённый свет",
    "dramatic_contrast": "контрастное освещение",
    "balanced": "сбалансированный свет",
}

STYLE_TIPS_RU: dict[str, str] = {
    "scandinavian": "Добавьте светлое дерево, текстиль нейтральных тонов и мягкий рассеянный свет.",
    "modern": "Используйте чёткие линии мебели, монохромную палитру и акцентное LED-освещение.",
    "minimal": "Уберите лишние предметы с поверхностей — пространство станет визуально больше.",
    "loft": "Металл, кирпичные акценты и открытая планировка усилят индустриальный характер.",
    "luxury": "Мрамор, латунь и слои текстиля создадут ощущение премиального интерьера.",
    "japandi": "Натуральные материалы и спокойная палитра подчеркнут японско-скандинавский баланс.",
    "boho": "Слои текстиля, растения и тёплые оттенки добавят уют без перегруза.",
}


class SceneAnalyzer:
    def __init__(self):
        self.builder = SceneGraphBuilder()

    async def analyze_scene(self, image_path: str) -> SceneAnalysisDTO:
        logger.info(f"Analyzing scene for {image_path}")

        graph = await self.builder.build(image_path)
        recommendations = self._generate_recommendations(graph)

        balance = "balanced"
        stats = graph.metadata.get("image_stats", {})
        if stats.get("contrast", 0) > 0.18:
            balance = "high_contrast"
        elif stats.get("brightness", 0.5) > 0.6:
            balance = "bright_open"

        return SceneAnalysisDTO(
            room_type=graph.room_type,
            style=graph.dominant_style,
            scene_type=graph.scene_type,
            occupancy_type=graph.occupancy_type,
            detected_objects=[obj.model_dump(exclude_none=True) for obj in graph.objects],
            dominant_colors=graph.metadata.get("dominant_colors", []),
            dominant_colors_rgb=graph.metadata.get("dominant_colors_rgb", []),
            lighting_type=graph.lighting,
            composition_balance=balance,
            recommendations=recommendations,
            finish_score=graph.metadata.get("finish_score", 1.0),
            finish_state=graph.metadata.get("finish_state", "empty_finished_room"),
        )

    def _generate_recommendations(self, graph: Any) -> list[str]:
        recs: list[str] = []
        room_ru = ROOM_LABELS_RU.get(graph.room_type, graph.room_type)
        light_ru = LIGHTING_LABELS_RU.get(graph.lighting, graph.lighting)

        recs.append(
            f"Определена {room_ru} в стиле «{graph.dominant_style}» при {light_ru}."
        )

        if graph.editable_objects:
            top = graph.editable_objects[:3]
            recs.append(
                f"Можно точечно заменить: {', '.join(top)} — выделите объект и задайте intent replace_object."
            )

        style_tip = STYLE_TIPS_RU.get(graph.dominant_style)
        if style_tip:
            recs.append(style_tip)

        if graph.lighting in ("moody_dim", "dramatic_contrast"):
            recs.append(
                "Для «вау»-эффекта попробуйте intent full_redesign с preserve_geometry — сохранится планировка."
            )
        elif graph.lighting == "bright_natural":
            recs.append(
                "Свет уже хороший — для мягкого апгрейда хватит replace_object без полного редизайна."
            )

        colors = graph.metadata.get("dominant_colors", [])
        if colors:
            recs.append(f"Палитра комнаты: {', '.join(colors[:3])} — учитывайте при выборе мебели.")

        return recs[:5]
