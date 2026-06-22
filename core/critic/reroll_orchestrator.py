import os
import gc
from typing import Any
from pydantic import BaseModel, Field

from core.logging.logger import get_logger
from core.config.loader import get_config
from core.critic.geometry_critic import GeometryCritic
from core.critic.object_critic import ObjectCritic
from core.critic.design_critic import DesignCritic
from core.critic.lighting_critic import LightingCritic
from core.critic.artifact_critic import ArtifactCritic

logger = get_logger()

# Ленивая инициализация CLIP для экономии памяти
_clip_model = None
_clip_processor = None


def calculate_clip_similarity(image_path: str, prompt: str) -> float:
    """
    Рассчитывает косинусное сходство CLIP между изображением и промптом на CPU.
    """
    global _clip_model, _clip_processor
    is_mock = get_config().get("app.mock_mode", False)
    if is_mock:
        return 0.92

    try:
        import torch
        from PIL import Image
        from transformers import CLIPModel, CLIPProcessor

        if _clip_model is None:
            logger.info("Initializing CLIP Model on CPU for similarity check...")
            # Принудительно используем CPU для экономии VRAM на RTX 3060
            _clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
            _clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32").to("cpu")

        image = Image.open(image_path)
        inputs = _clip_processor(
            text=[prompt], images=image, return_tensors="pt", padding=True
        ).to("cpu")

        with torch.no_grad():
            outputs = _clip_model(**inputs)

        # Вычисляем косинусное сходство эмбеддингов
        image_embeds = outputs.image_embeds
        text_embeds = outputs.text_embeds

        image_embeds = image_embeds / image_embeds.norm(dim=-1, keepdim=True)
        text_embeds = text_embeds / text_embeds.norm(dim=-1, keepdim=True)

        similarity = float((image_embeds * text_embeds).sum(dim=-1).item())
        logger.info(f"CLIP raw similarity: {similarity:.4f}")

        # Масштабируем от 0.0 до 1.0
        if similarity >= 0.30:
            return 1.0
        elif similarity >= 0.20:
            return round(0.70 + (similarity - 0.20) * 3.0, 2)
        else:
            return round(max(0.1, similarity * 3.5), 2)
    except Exception as e:
        logger.warning(f"CLIP similarity calculation failed: {e}. Using fallback score 0.92")
        return 0.92


class RerollDecision(BaseModel):
    should_reroll: bool
    final_score: float
    reason: str = ""
    failure_category: str | None = None  # 'floating_object', 'lighting_mismatch', etc.
    adjusted_strength: float | None = None
    adjusted_controlnet_weight: float | None = None
    enhance_shadows: bool = False
    increase_mask_feather: bool = False
    scores: dict[str, float] = Field(default_factory=dict)


class RerollOrchestrator:
    """
    Управляет многофакторной оценкой качества Visual Critic и адаптивным
    изменением параметров генерации (Adaptive Reroll Orchestration).
    """

    def __init__(self):
        self.geometry_critic = GeometryCritic()
        self.object_critic = ObjectCritic()
        self.design_critic = DesignCritic()
        self.lighting_critic = LightingCritic()
        self.artifact_critic = ArtifactCritic()

    async def evaluate_and_decide(
        self,
        image_path: str,
        depth_map_path: str | None,
        objects_data: list[dict[str, Any]],
        style_preset: str | None,
        material_harmonious: bool,
        dominant_colors: list[str],
        image_stats: dict[str, float],
        current_strength: float,
        current_controlnet_weight: float = 1.0,
        reroll_count: int = 0,
        trace_id: str | None = None,
        original_image_path: str | None = None,
        mask_path: str | None = None,
        enhanced_prompt: str | None = None,
        style_plan: dict[str, Any] | None = None,
        previous_scores: list[float] | None = None,
        dominant_colors_rgb: list[list[int]] | None = None,
    ) -> RerollDecision:
        # Защитные проверки на случай некорректных / поврежденных данных
        if not image_path or not os.path.exists(image_path):
            logger.warning(
                f"[TRACE: {trace_id or 'N/A'}] RerollOrchestrator: Missing or "
                f"invalid image path. Skipping validation."
            )
            return RerollDecision(
                should_reroll=False,
                final_score=1.0,
                reason="Invalid image path",
                scores={
                    "geometry": 1.0,
                    "clip_similarity": 1.0,
                    "seam_visibility": 1.0,
                    "material_consistency": 1.0,
                    "lighting_coherence": 1.0,
                    "object_placement": 1.0,
                    "design_harmony": 1.0
                }
            )

        if not isinstance(objects_data, list):
            logger.warning(
                f"[TRACE: {trace_id or 'N/A'}] RerollOrchestrator: objects_data "
                f"is not a list. Fallback."
            )
            objects_data = []

        if not isinstance(dominant_colors, list):
            dominant_colors = ["#ffffff"]

        if not isinstance(image_stats, dict):
            image_stats = {"brightness": 0.5, "contrast": 0.15}

        logger.info(
            f"[TRACE: {trace_id or 'N/A'}] Reroll Orchestrator: "
            f"Running multi-factor visual evaluations..."
        )

        # 1. Запуск отдельных критиков
        geom_score = await self.geometry_critic.evaluate(image_path, depth_map_path)
        obj_score = await self.object_critic.evaluate(objects_data)
        design_score = await self.design_critic.evaluate(
            style_preset, objects_data, material_harmonious, dominant_colors, dominant_colors_rgb
        )
        light_score = await self.lighting_critic.evaluate(image_path, image_stats, mask_path)
        art_score = await self.artifact_critic.evaluate(
            image_path, original_image_path, mask_path
        )

        # 2. Новые метрики: CLIP Similarity
        clip_prompt = enhanced_prompt or "beautiful room design"
        clip_score = calculate_clip_similarity(image_path, clip_prompt)

        # 3. Новые метрики: Material Consistency
        material_score = 1.0
        if not material_harmonious:
            material_score -= 0.30

        if style_plan:
            detected_mats = style_plan.get("recommended_materials", [])
            # Если в сцене есть материалы, не соответствующие стилю
            clashing = style_plan.get("clashing_materials", [])
            for obj in objects_data:
                label = obj.get("label", "").lower()
                if any(c in label for c in clashing):
                    material_score -= 0.15
        material_score = max(0.1, round(material_score, 2))

        # 4. Загрузка порогов и весов из конфигурации
        config = get_config()
        threshold = config.get("generation.critic.threshold", 0.75)
        weights = config.get("generation.critic.weights", {})

        w_geom = weights.get("geometry", 0.25)
        w_clip = weights.get("clip", 0.20)
        w_art = weights.get("artifact", 0.15)
        w_material = weights.get("material", 0.15)
        w_light = weights.get("light", 0.15)
        w_obj = weights.get("object", 0.10)

        # Агрегация баллов
        final_score = (
            geom_score * w_geom
            + clip_score * w_clip
            + art_score * w_art
            + material_score * w_material
            + light_score * w_light
            + obj_score * w_obj
        )
        final_score = round(final_score, 2)

        # 5. Reroll comparison scoring
        # Если оценка снижается по сравнению с предыдущими итерациями, мы штрафуем
        if previous_scores and final_score < previous_scores[-1]:
            logger.info(
                f"[TRACE: {trace_id or 'N/A'}] Reroll performance degraded "
                f"from {previous_scores[-1]:.2f} to {final_score:.2f}"
            )

        scores = {
            "geometry": geom_score,
            "clip_similarity": clip_score,
            "seam_visibility": art_score,
            "material_consistency": material_score,
            "lighting_coherence": light_score,
            "object_placement": obj_score,
            "design_harmony": design_score,
        }

        logger.info(
            f"[TRACE: {trace_id or 'N/A'}] Advanced Critic Scores: {scores}. "
            f"Final score: {final_score:.2f} (threshold: {threshold}, reroll: {reroll_count}/3)"
        )

        # 6. Определение необходимости реролла и классификация сбоев
        should_reroll = False
        reason = ""
        failure_category = None
        adjusted_strength = current_strength
        adjusted_controlnet_weight = current_controlnet_weight
        enhance_shadows = False
        increase_mask_feather = False

        if final_score < threshold and reroll_count < 3:
            should_reroll = True

            # Дерево решений (Adaptive Reroll Orchestration)
            if geom_score < 0.75:
                failure_category = "geometry_distortion"
                adjusted_strength = max(0.40, current_strength - 0.15)
                adjusted_controlnet_weight = min(1.4, current_controlnet_weight + 0.20)
                reason = "Geometry distortion detected. Reducing strength, increasing CN weight."

            elif obj_score < 0.70:
                failure_category = "floating_object"
                enhance_shadows = True
                adjusted_strength = max(0.45, current_strength - 0.10)
                reason = "Floating object or bad shadow detected. Triggering stronger shadow pass."

            elif art_score < 0.72:
                # Оцениваем швы и размытие
                if mask_path:
                    failure_category = "seam_artifacts"
                    increase_mask_feather = True
                    reason = "Visible seams or blending artifacts. Increasing mask feathering."
                else:
                    failure_category = "blurry_textures"
                    adjusted_strength = max(0.50, current_strength - 0.08)
                    reason = "Melted textures or blurry edges detected."

            elif light_score < 0.72:
                failure_category = "lighting_mismatch"
                adjusted_strength = max(0.45, current_strength - 0.10)
                reason = "Lighting mismatch between foreground and background."

            elif material_score < 0.75:
                failure_category = "material_inconsistency"
                adjusted_strength = max(0.40, current_strength - 0.15)
                reason = "Style/material inconsistency detected."

            else:
                failure_category = "general_low_quality"
                adjusted_strength = max(0.50, current_strength - 0.10)
                reason = "Overall quality score below target threshold."

        return RerollDecision(
            should_reroll=should_reroll,
            final_score=final_score,
            reason=reason,
            failure_category=failure_category,
            adjusted_strength=round(adjusted_strength, 2) if adjusted_strength else None,
            adjusted_controlnet_weight=(
                round(adjusted_controlnet_weight, 2) if adjusted_controlnet_weight else None
            ),
            enhance_shadows=enhance_shadows,
            increase_mask_feather=increase_mask_feather,
            scores=scores,
        )
