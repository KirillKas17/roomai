import os

from PIL import Image, ImageEnhance

from api.dto.models import PipelineStage, TaskDTO
from core.logging.logger import get_logger
from core.pipeline.context import PipelineContext
from core.pipeline.stages.base import BaseStageHandler

logger = get_logger()


class PostprocessStage(BaseStageHandler):
    """Лёгкая пост-обработка для «вау»-качества: резкость и микроконтраст."""

    stage = PipelineStage.POSTPROCESS

    async def run(self, ctx: PipelineContext, task: TaskDTO) -> None:
        image_url = task.result.get("image_url")
        if not image_url:
            return

        local_path = ctx.asset_manager.get_local_path(image_url)
        if not os.path.exists(local_path):
            return

        try:
            img = Image.open(local_path).convert("RGB")
            img = ImageEnhance.Contrast(img).enhance(1.06)
            img = ImageEnhance.Color(img).enhance(1.04)
            img = ImageEnhance.Sharpness(img).enhance(1.12)
            img.save(local_path, quality=95)
            task.result["metadata"]["postprocess"] = {
                "applied": ["contrast", "color", "sharpness"],
            }
            logger.info(f"Postprocess applied: {local_path}")
        except Exception as e:
            logger.warning(f"Postprocess skipped: {e}")
