import re
from typing import Any

from core.logging.logger import get_logger
from core.router.prompt_composer import PromptComposer

logger = get_logger()

# Премиальное соответствие материалов для аугментации
MATERIAL_TOKENS = {
    "oak": "oiled wide-plank oak flooring",
    "walnut": "matte walnut wood finish",
    "travertine": "honed travertine stone top",
    "marble": "polished classic marble surface",
    "boucle": "premium boucle fabric upholstery",
    "linen": "soft floor-to-ceiling linen curtains",
    "concrete": "matte microcement concrete finish",
    "exposed_brick": "textured warm exposed brick wall",
    "chrome": "brushed chrome accents",
    "velvet": "rich velvet textile details",
    "brass": "brushed gold brass fixtures",
}

LIGHTING_TOKENS = {
    "soft warm natural light": "warm indirect daylight, soft ambient lighting",
    "integrated cove lighting": "hidden LED strip profile profiles, warm accent spotlights",
    "track lighting": "minimalist track lighting, warm Edison bulbs",
    "designer floor lamps": "sculptural designer floor lamps, warm indirect glow",
}


class SceneAwarePromptAugmenter:
    """
    Автоматически дополняет и обогащает промпт пользователя на основе анализа сцены,
    извлекая информацию о материалах, освещении и стиле, предотвращая over-conditioning.
    """

    def augment(
        self,
        original_prompt: str,
        scene_graph: dict[str, Any],
        material_analysis: dict[str, Any],
        style_plan: dict[str, Any],
        trace_id: str | None = None
    ) -> str:
        logger.info(f"[TRACE: {trace_id or 'N/A'}] Augmenting prompt with scene intelligence...")

        # 1. Извлечение материалов
        detected_mats = material_analysis.get("detected_materials", {})
        material_tokens = []
        for region, mat in detected_mats.items():
            if mat in MATERIAL_TOKENS:
                token = f"({MATERIAL_TOKENS[mat]}:1.1)"
                material_tokens.append(token)

        # Ограничим до 3 наиболее выраженных токенов материалов для предотвращения over-conditioning
        material_tokens = material_tokens[:3]

        # 2. Извлечение профиля освещения
        style_name = style_plan.get("style_name", "modern").lower()
        lighting_profile = style_plan.get("lighting_profile", "")
        lighting_token = ""
        if lighting_profile in LIGHTING_TOKENS:
            lighting_token = f"({LIGHTING_TOKENS[lighting_profile]}:1.0)"
        elif lighting_profile:
            lighting_token = f"({lighting_profile}:1.0)"

        # 3. Стиль комнаты
        style_desc = ""
        if style_name:
            style_desc = f"({style_name} interior style:1.0)"

        # 4. Сборка дополнительных слоев
        augment_layers = []
        if style_desc:
            augment_layers.append(style_desc)
        if lighting_token:
            augment_layers.append(lighting_token)
        if material_tokens:
            augment_layers.extend(material_tokens)

        # 5. Склеивание с оригинальным промптом
        if not original_prompt:
            original_prompt = "beautiful interior space"

        # Удаление дубликатов и конфликтующих стилей
        resolved_style, exclusions, _ = PromptComposer.resolve_style_intelligence(
            style_name, original_prompt
        )

        cleaned_prompt = original_prompt
        for word in exclusions:
            cleaned_prompt = re.sub(rf"\b{word}\w*\b", "", cleaned_prompt, flags=re.IGNORECASE)
        cleaned_prompt = re.sub(r"\s+", " ", cleaned_prompt).strip()
        cleaned_prompt = re.sub(r",\s*,", ",", cleaned_prompt).strip(" ,")

        # Объединяем промпт с аугментированными токенами
        # Сначала идет очищенный оригинальный промпт, затем новые токены сцены
        final_tokens = [cleaned_prompt]
        for token in augment_layers:
            # Убедимся, что слова из токена еще нет в промпте (простая дедупликация)
            raw_words = re.findall(r"\b\w+\b", token.lower())
            prompt_lower = cleaned_prompt.lower()
            if not any(w in prompt_lower for w in raw_words if len(w) > 4):
                final_tokens.append(token)

        final_prompt = ", ".join(final_tokens)
        logger.info(f"[TRACE: {trace_id or 'N/A'}] Augmentation completed. Final prompt: {final_prompt}")
        return final_prompt
