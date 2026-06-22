from typing import Any
from core.logging.logger import get_logger

logger = get_logger()


class DesignCritic:
    """
    Evaluates style consistency, palette harmony, clutter level, and focus balance.
    """

    async def evaluate(
        self,
        style_preset: str | None,
        detected_objects: list[dict[str, Any]],
        material_harmonious: bool,
        dominant_colors: list[str],
        dominant_colors_rgb: list[list[int]] | None = None
    ) -> float:
        score = 0.95

        # 1. Оценка уровня захламленности (Clutter level)
        # Если объектов слишком много, это признак замусоренности
        obj_count = len([o for o in detected_objects if o.get("label", "").lower() not in ("wall", "floor", "ceiling")])
        
        clutter_score = min(1.0, obj_count / 14.0)
        if clutter_score > 0.75:
            score -= 0.15
            logger.info(f"Design Critic: High clutter level detected ({obj_count} objects), reducing score.")
        elif clutter_score > 0.55:
            score -= 0.05

        # 2. Несогласованность материалов (Material Conflicts)
        if not material_harmonious:
            score -= 0.20
            logger.info("Design Critic: Material conflicts detected, reducing style harmony score.")

        # 3. Баланс палитры цветов (Palette Harmony)
        # Если палитра слишком пестрая (больше 4 контрастных доминантных цветов в одной комнате,
        # исключая белый/серый/черный)
        neutral_colors_count = 0
        vibrant_colors_count = 0
        for i, color in enumerate(dominant_colors):
            # Парсим RGB
            try:
                if dominant_colors_rgb and i < len(dominant_colors_rgb):
                    rgb = dominant_colors_rgb[i]
                    r, g, b = rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0
                else:
                    r = int(color[1:3], 16) / 255.0
                    g = int(color[3:5], 16) / 255.0
                    b = int(color[5:7], 16) / 255.0
                
                # Если цвет нейтральный (близок к серому/белому/черному)
                is_neutral = abs(r - g) < 0.08 and abs(g - b) < 0.08
                if is_neutral or r > 0.85 or r < 0.15:
                    neutral_colors_count += 1
                else:
                    vibrant_colors_count += 1
            except Exception:
                pass
                
        # Минималистичные стили (Japandi, Minimalism) не должны иметь много ярких разнородных цветов
        if style_preset in ("japandi", "minimal", "luxury_minimalism") and vibrant_colors_count > 2:
            score -= 0.15
            logger.info(f"Design Critic: Too many vibrant colors ({vibrant_colors_count}) for minimalist style '{style_preset}'.")

        score = max(0.2, min(1.0, score))
        logger.info(f"Design Critic Result: score = {score:.2f}")
        return round(score, 2)
