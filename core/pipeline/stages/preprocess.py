from api.dto.models import PipelineStage, TaskDTO
from core.pipeline.context import PipelineContext
from core.pipeline.stages.base import BaseStageHandler


class PreprocessStage(BaseStageHandler):
    stage = PipelineStage.PREPROCESS

    async def run(self, ctx: PipelineContext, task: TaskDTO) -> None:
        if not task.result:
            task.result = {"variants": [], "image_url": None, "metadata": {}}
        else:
            task.result.setdefault("variants", [])
            task.result.setdefault("metadata", {})

        if task.payload.image_path:
            task.payload.image_path = await ctx.asset_manager.ensure_local(task.payload.image_path)
        if task.payload.mask_path:
            task.payload.mask_path = await ctx.asset_manager.ensure_local(task.payload.mask_path)

        # Translate prompt to English if it contains Russian letters
        if task.payload.prompt:
            from core.utils.translator import OfflineTranslator
            original_prompt = task.payload.prompt
            translated_prompt = await OfflineTranslator.translate_ru_to_en(original_prompt)
            if translated_prompt != original_prompt:
                ctx.logger_for(str(task.id), task.trace_id).info(
                    f"[Translator] Translated Russian prompt: '{original_prompt}' -> '{translated_prompt}'"
                )
                task.payload.prompt = translated_prompt

        # Run Transformation Intelligence if not already present (e.g. in tests)
        if "intelligence" not in task.result["metadata"] and task.payload.image_path:
            from core.scene_analysis.transformation_intelligence import TransformationIntelligence
            intelligence = TransformationIntelligence()
            obj_label = task.payload.params.get("object_type")
            try:
                intelligence_result = await intelligence.analyze(
                    image_path=task.payload.image_path,
                    user_prompt=task.payload.prompt,
                    intent=task.payload.intent,
                    selected_object_label=obj_label,
                    style_preset=task.payload.style,
                    trace_id=task.trace_id,
                    parent_version_id=task.payload.parent_version_id
                )
                task.result["metadata"]["intelligence"] = intelligence_result

                # Apply decisions to payload
                decision = intelligence_result["decision"]
                is_dev = task.payload.params.get("developer_mode", False)
                if not is_dev:
                    task.payload.intent = decision["intent"]
                    task.payload.preserve_geometry = decision["preserve_geometry"]
                    task.payload.params["strength"] = decision["strength"]
                    task.payload.params["steps"] = decision["steps"]
                    task.payload.params["cfg"] = decision["cfg"]
                    task.payload.params["provider_name"] = decision["provider_name"]
                else:
                    if task.payload.intent is None:
                        task.payload.intent = decision["intent"]
                    if "strength" not in task.payload.params:
                        task.payload.params["strength"] = decision["strength"]
                    if "steps" not in task.payload.params:
                        task.payload.params["steps"] = decision["steps"]
                    if "cfg" not in task.payload.params:
                        task.payload.params["cfg"] = decision["cfg"]
                    if "provider_name" not in task.payload.params:
                        task.payload.params["provider_name"] = decision["provider_name"]
            except Exception as e:
                ctx.logger_for(str(task.id), task.trace_id).error(
                    f"Transformation Intelligence analysis in preprocess failed: {e}"
                )
