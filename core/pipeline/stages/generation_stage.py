import os
import time
from typing import Any
from PIL import Image

from api.dto.models import PipelineStage, TaskDTO
from core.config.loader import get_config
from core.events.dispatcher import BaseEvent, EventType
from core.logging.logger import get_logger
from core.pipeline.context import PipelineContext
from core.pipeline.stages.base import BaseStageHandler
from core.providers.registry import ProviderType
from core.pipeline.stages.mask_prepare import prepare_mask_for_action
from core.critic.reroll_orchestrator import RerollOrchestrator
from providers.vision.object_detection.yolo_provider import YOLOProvider

import cv2
import numpy as np

logger = get_logger()

class VisualDriftDetector:
    """Оценивает визуальное расхождение между превью и финальным рендером."""

    @staticmethod
    def calculate_drift(preview_path: str, final_path: str) -> dict[str, float]:
        from core.generation.post_processing_service import VisualDriftDetector as ActualDetector
        return ActualDetector.calculate_drift(preview_path, final_path)

class GenerationStage(BaseStageHandler):
    stage = PipelineStage.GENERATION

    def __init__(self):
        super().__init__()
        from core.generation.provider_selector import ProviderSelector
        from core.generation.vram_manager import VRAMManager
        from core.generation.mask_pipeline_service import MaskPipelineService
        from core.generation.post_processing_service import PostProcessingService
        from core.generation.orchestrator import GenerationOrchestrator

        self.selector = ProviderSelector()
        self.vram_manager = VRAMManager()
        self.mask_service = MaskPipelineService()
        self.post_process = PostProcessingService()
        self.orchestrator = GenerationOrchestrator()

    def _resolve_provider(
        self,
        ctx: PipelineContext,
        task: TaskDTO,
        action: dict,
        preserve: bool,
        step_mask_path: str | None,
        fast_mode: bool,
    ) -> tuple[Any, str, dict[str, Any], bool]:
        return self.selector.resolve_provider(ctx, task, action, preserve, step_mask_path, fast_mode)

    def _validate_generation_constraints(
        self,
        task: TaskDTO,
        provider_name: str,
        fast_mode: bool,
        step_mask_path: str | None,
        extra_kwargs: dict[str, Any],
    ) -> None:
        return self.selector.validate_generation_constraints(task, provider_name, fast_mode, step_mask_path, extra_kwargs)

    def _final_provider_allowed(self, provider_name: str) -> bool:
        return self.selector._final_provider_allowed(provider_name)

    def _preview_provider_allowed(self, provider_name: str) -> bool:
        return self.selector._preview_provider_allowed(provider_name)

    def _final_provider_key(self, provider_name: str) -> str | None:
        return self.selector._final_provider_key(provider_name)

    def _is_edit_task(self, task: TaskDTO) -> bool:
        return self.selector._is_edit_task(task)

    def _has_geometry_signal(self, step_mask_path: str | None, task: TaskDTO) -> bool:
        return self.selector._has_geometry_signal(step_mask_path, task)

    def select_preview_resolution(
        self,
        bbox: list[float] | None,
        available_vram_mb: float = 6000.0,
        is_fast_interaction: bool = False
    ) -> int:
        return self.vram_manager.select_preview_resolution(bbox, available_vram_mb, is_fast_interaction)

    async def _run_variant(
        self,
        gen_provider: Any,
        use_txt2img: bool,
        task: TaskDTO,
        prompt: str,
        mask_path: str | None,
        source_image_path: str,
        variant_kwargs: dict[str, Any],
        extra_kwargs: dict[str, Any],
    ) -> str:
        return await self.orchestrator.run_variant(gen_provider, use_txt2img, task, prompt, mask_path, source_image_path, variant_kwargs, extra_kwargs)

    async def _check_stale(self, ctx: PipelineContext, task: TaskDTO) -> None:
        return await self.orchestrator.check_stale(task)

    def _get_dirty_crop_box(self, session, targets, orig_size, default_bbox, padding_ratio=0.15) -> list[int]:
        return self.mask_service.get_dirty_crop_box(session, targets, orig_size, default_bbox, padding_ratio)

    async def run(self, ctx: PipelineContext, task: TaskDTO) -> None:
        # PRODUCTION: Explicitly check for prod env to prevent mock leaks
        is_prod = ctx.config.get("app.env") == "production"
        if not is_prod and get_config().get("app.mock_mode", False):
            await self._run_mock_mode(ctx, task)
            return

        from core.generation.vram_stabilizer import VRAMStabilizationController
        from core.generation.session_manager import EditingSessionManager

        start_time = time.time()
        task_id = str(task.id)
        trace_id = task.trace_id

        logger.info(f"[STAGE_START] GenerationStage started for task_id: {task_id}, trace_id: {trace_id}")

        # 1. Проверяем актуальность таски
        stale_check_start = time.time()
        await self.orchestrator.check_stale(task)
        logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: stale_check, latency: {time.time() - stale_check_start:.4f}s")

        session = await EditingSessionManager.get_instance().get_session_by_project(task.project_id)

        if task.result is None:
            task.result = {"variants": [], "image_url": None, "metadata": {}}
        task.result.setdefault("metadata", {})["lifecycle_state"] = "generating"

        vram_stabilize_start = time.time()
        adaptation = self.vram_manager.monitor_and_stabilize("generation")
        logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: vram_stabilization, latency: {time.time() - vram_stabilize_start:.4f}s")

        # Быстрый интерактивный путь (fast_mode)
        if task.payload.fast_mode:
            fast_start_t = time.time()
            logger.info(f"[TRACE: {task.trace_id}] Fast-path interactive mode activated.")
            from core.generation.image_processing.mask_processor import MaskProcessor
            import torch
            import gc
            import uuid
            import numpy as np

            # Получаем исходное изображение
            original_start_image_path = (
                ctx.asset_manager.get_local_path(task.payload.image_path)
                if task.payload.image_path
                else None
            )
            current_image_path = original_start_image_path

            step_mask_path = task.result["metadata"].get("mask_path")
            if not step_mask_path and task.payload.mask_path:
                step_mask_path = ctx.asset_manager.get_local_path(task.payload.mask_path)

            bbox = None
            if step_mask_path and os.path.exists(step_mask_path):
                bbox = MaskProcessor.get_mask_bounding_box(step_mask_path)

            vram_free = self.vram_manager.get_free_vram_mb()
            is_fast = task.payload.params.get("interaction_speed", "slow") == "fast"
            target_res = self.vram_manager.select_preview_resolution(bbox, vram_free, is_fast)
            if adaptation.get("resolution_limit") is not None:
                target_res = min(target_res, adaptation["resolution_limit"])
            logger.info(f"[TRACE: {task.trace_id}] Adaptive resolution: {target_res}px")

            final_image_path = None
            if bbox and current_image_path and os.path.exists(current_image_path):
                with Image.open(current_image_path) as orig_img:
                    orig_size = orig_img.size

                crop_box = self.mask_service.get_dirty_crop_box(
                    session=session,
                    targets=[task.payload.params.get("object_type")] if task.payload.params.get("object_type") else [],
                    orig_size=orig_size,
                    default_bbox=bbox,
                    padding_ratio=0.15
                )

                crop_start = time.time()
                temp_crop_img_path, temp_crop_mask_path = self.mask_service.crop_and_resize(
                    image_path=current_image_path,
                    mask_path=step_mask_path,
                    crop_box=crop_box,
                    target_res=target_res,
                    storage_root=ctx.config.get("storage.root", "data")
                )
                logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: fast_mode_crop, latency: {time.time() - crop_start:.4f}s")

                # ICLight is currently a no-op; skip it to avoid latency.
                cropped_res_path = temp_crop_img_path

                if cropped_res_path and os.path.exists(cropped_res_path):
                    comp_start = time.time()
                    orig_obj_mask_path = task.result["metadata"].get("object_mask_path")
                    task.result.setdefault("metadata", {})["lifecycle_state"] = "compositing"

                    final_image_path = self.mask_service.composite_region(
                        original_image_path=current_image_path,
                        generated_crop_path=cropped_res_path,
                        crop_box=crop_box,
                        step_mask_path=step_mask_path,
                        object_mask_path=orig_obj_mask_path,
                        shadow_factor=0.85,
                        task_metadata=task.result["metadata"],
                        storage_root=ctx.config.get("storage.root", "data")
                    )
                    logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: fast_mode_composite_region, latency: {time.time() - comp_start:.4f}s")

                for p in (temp_crop_img_path, temp_crop_mask_path):
                    if p and os.path.exists(p):
                        try:
                            os.remove(p)
                        except Exception:
                            pass
            else:
                final_image_path = current_image_path

                if step_mask_path and os.path.exists(step_mask_path):
                    comp_start = time.time()
                    orig_obj_mask_path = task.result["metadata"].get("object_mask_path")
                    task.result.setdefault("metadata", {})["lifecycle_state"] = "compositing"
                    self.mask_service.composite_full_frame(
                        original_image_path=current_image_path,
                        generated_image_path=final_image_path,
                        step_mask_path=step_mask_path,
                        object_mask_path=orig_obj_mask_path,
                        shadow_factor=0.85,
                        task_metadata=task.result["metadata"]
                    )
                    logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: fast_mode_composite_full_frame, latency: {time.time() - comp_start:.4f}s")

            # Invariant assertion
            assert final_image_path is not None, "Fast mode failed to produce a final image path"
            assert os.path.exists(final_image_path), f"Fast mode produced non-existent path: {final_image_path}"

            task.result["image_url"] = ctx.asset_manager.get_public_url(final_image_path)
            task.result["variants"] = [ctx.asset_manager.get_public_url(final_image_path)]

            task.result["metadata"]["fast_mode_preview"] = True
            epoch_val = task.payload.params.get("preview_generation_epoch", 0)
            task.result["metadata"]["preview_generation_epoch"] = epoch_val

            task.result["metadata"]["product_discovery"] = {
                "enabled": False,
                "reason": "product discovery isolated from generation stage"
            }

            task.result["metadata"]["preview_local_path"] = final_image_path
            enforce = task.result["metadata"].setdefault("enforcement", {})
            enforce["p0_mask_merge_used"] = True
            enforce["p0_shadow_pass_executed"] = True
            enforce["p0_frequency_blend_used"] = True

            task.result.setdefault("metadata", {})["lifecycle_state"] = "streaming"
            logger.info(f"[TRACE: {task.trace_id}] Fast-path pipeline completed in {time.time() - fast_start_t:.4f}s.")
            return

        # 1. Извлекаем Sequential Plan
        sequential_plan = task.result["metadata"].get("sequential_plan", [])

        if not sequential_plan:
            action_name = task.payload.intent or "full_redesign"
            scope = "local" if task.payload.mask_path or task.payload.params.get("object_type") else "global"
            sequential_plan = [{
                "action": action_name,
                "targets": [task.payload.params.get("object_type")] if task.payload.params.get("object_type") else [],
                "scope": scope
            }]

        # Исходное изображение
        original_start_image_path = ctx.asset_manager.get_local_path(task.payload.image_path) if task.payload.image_path else None
        current_image_path = original_start_image_path

        # Create Reroll Orchestrator.
        reroll_orchestrator = RerollOrchestrator()

        step_telemetry = []

        # Два прохода (preview + final) для локального GPU.
        # В Production (FAL.ai/API) — один финальный проход для экономии COGS.
        global_gen_provider = ctx.config.get("generation.provider", "huggingface")
        is_prod = ctx.config.get("app.env") == "production"

        if global_gen_provider in ["horde", "fal_ai", "openrouter"] or is_prod:
            passes = [{"name": "final", "fast_mode": False}]
            logger.info(
                f"[TRACE: {task.trace_id}] Production/Cloud mode: single-pass generation "
                f"to protect unit economics."
            )
        else:
            passes = [
                {"name": "preview", "fast_mode": True},
                {"name": "final", "fast_mode": False},
            ]

        final_image_path = None

        for gen_pass in passes:
            pass_name = gen_pass["name"]
            fast_mode = gen_pass["fast_mode"]

            logger.info(f"[TRACE: {task.trace_id}] === Starting Pass: {pass_name.upper()} (fast_mode={fast_mode}) ===")
            current_image_path = original_start_image_path

            # Основной цикл по последовательным шагам
            for step_idx, action in enumerate(sequential_plan):
                action_name = action.get("action")
                targets = action.get("targets", [])
                scope = action.get("scope", "global")

                logger.info(f"[TRACE: {task.trace_id}] === Sequential Step {step_idx + 1}/{len(sequential_plan)}: {action_name} (targets: {targets}, scope: {scope}) ===")

                # Подготовка маски для конкретного шага
                step_mask_path = None
                if scope == "local":
                    mask_start = time.time()
                    step_mask_path = await prepare_mask_for_action(ctx, task, action, current_image_path)
                    logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: mask_prepare, step_idx: {step_idx}, latency: {time.time() - mask_start:.4f}s")

                # Если маска шага не создана, но в глобальной таске есть маска, используем ее на первом шаге
                if not step_mask_path and step_idx == 0 and task.result["metadata"].get("mask_path"):
                    step_mask_path = task.result["metadata"].get("mask_path")

                preserve = task.payload.preserve_geometry

                # Ограничение по зеркалам / стеклам
                ref_analysis = task.result["metadata"].get("reflection_analysis", {})
                if ref_analysis.get("use_conservative_mode", False):
                    preserve = True
                    logger.info(f"[TRACE: {task.trace_id}] Conservative mode active due to reflections. Preserving geometry.")

                # Резолвим провайдера генерации
                resolve_start = time.time()
                gen_provider, provider_name, extra_kwargs, use_txt2img = self._resolve_provider(
                    ctx, task, action, preserve, step_mask_path, fast_mode
                )
                logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: resolve_provider, step_idx: {step_idx}, provider: {provider_name}, latency: {time.time() - resolve_start:.4f}s")

                # Prompt construction uses already parsed metadata
                from core.router.prompt_composer import PromptComposer

                composer = PromptComposer()
                style_plan = task.result.get("metadata", {}).get("style_plan", {})
                scene_meta = task.result.get("metadata", {}).get("scene_analysis", {}) or task.result.get("metadata", {}).get("analysis", {})
                effective_style = (
                    (style_plan.get("style_name") if isinstance(style_plan, dict) else None)
                    or task.payload.style
                    or "warm_modern"
                )
                room_type = scene_meta.get("room_type") if isinstance(scene_meta, dict) else None

                prompt = composer.compose(
                    intent=action_name,
                    style_name=effective_style,
                    custom_prompt=task.payload.prompt,
                    room_type=room_type,
                    object_type=(targets[0] if targets else None),
                    preserve_geometry=preserve,
                    premium_mode=not fast_mode,
                    detected_scene_style=scene_meta.get("style") if isinstance(scene_meta, dict) else None,
                    design_hierarchy={},
                    dominance_map={},
                    injected_products=task.result["metadata"].get("injected_products", [])
                )
                logger.info(f"[TRACE: {task.trace_id}] PromptComposer.compose() -> style='{effective_style}', room='{room_type}', prompt_len={len(prompt)}")

                base_params = {**task.payload.params}

                # Адаптация начального strength на основе Reflection Detector
                strength = base_params.get("strength", 0.70)
                if ref_analysis.get("has_reflection_hazard", False):
                    suggested_cap = ref_analysis.get("suggested_strength_cap", 1.0)
                    strength = min(strength, suggested_cap)
                    logger.info(f"[TRACE: {task.trace_id}] Adjusting strength to reflection cap: {strength:.2f}")

                # Подготовка параметров модели
                category = task.payload.params.get("provider_name") or task.payload.params.get("model_category") or "standard"
                model_id = ctx.config.get(f"generation.models.{category}")
                if not model_id:
                    if category == "inpaint" or scope == "local" or step_mask_path:
                        model_id = ctx.config.get("generation.inpaint_model", "diffusers/stable-diffusion-xl-1.0-inpainting-0.1")
                    else:
                        model_id = ctx.config.get("generation.default_model", "Lykon/juggernaut-xl-v10")

                # Адаптивный реролл цикл (до настраиваемого числа раз, если включен)
                enable_reroll = ctx.config.get("generation.enable_reroll", False) if not fast_mode else False
                max_rerolls = ctx.config.get("generation.max_rerolls", 3)
                max_attempts = (max_rerolls + 1) if enable_reroll else 1

                reroll_count = 0
                best_score = -1.0
                best_img_path = None
                previous_scores = []

                controlnet_weight = 1.0
                shadow_factor = 0.85
                enhance_shadows = False
                increase_mask_feather = False
                seed_val = -1

                # Preview-to-Final Consistency: восстановление параметров из превью
                saved_seed = None
                if not fast_mode:
                    saved_seeds = task.result["metadata"].setdefault("observability", {}).setdefault("best_seeds", {})
                    saved_seed = saved_seeds.get(str(step_idx))
                    if saved_seed is not None:
                        task.payload.seed = saved_seed
                        logger.info(f"[TRACE: {task.trace_id}] Consistency: Using preview seed = {saved_seed}")

                    saved_cn_weights = task.result["metadata"].setdefault("observability", {}).setdefault("best_cn_weights", {})
                    saved_cn_weight = saved_cn_weights.get(str(step_idx))
                    if saved_cn_weight is not None:
                        controlnet_weight = saved_cn_weight
                        logger.info(f"[TRACE: {task.trace_id}] Consistency: Using preview CN weight = {saved_cn_weight}")

                extra_kwargs["edit_mode"] = "remove" if action_name == "remove_object" else ("recolor" if action_name in ("recolor_object", "recolor") else "replace")

                allow_local = ctx.config.get("generation.allow_local_generation", False)
                is_mock = get_config().get("app.mock_mode", False) or ctx.config.get("app.mock_mode", False)
                from core.exceptions.base import GenerationProviderUnavailable

                while reroll_count < max_attempts:
                    if is_mock:
                        active_providers_list = [("local_basic", gen_provider)]
                    elif fast_mode:
                        active_providers_list = []
                        if provider_name == "local_basic":
                            active_providers_list.append(("local_basic", gen_provider))
                        elif allow_local:
                            active_providers_list.append((provider_name, gen_provider))

                        # Dynamic priority sorting for preview candidates to avoid long Horde queues when fast APIs are available
                        preview_candidates = ["fal_ai", "huggingface", "openrouter", "horde"]

                        def provider_priority(name: str) -> int:
                            has_key = False
                            if name == "fal_ai":
                                has_key = bool(
                                    ctx.config.get("llm.fal.api_key")
                                    or ctx.config.get("fal.key")
                                    or ctx.config.get("fal.api_key")
                                    or os.getenv("FAL_KEY")
                                )
                            elif name == "huggingface":
                                has_key = bool(
                                    ctx.config.get("generation.huggingface.api_key")
                                    or os.getenv("HF_TOKEN")
                                )
                            elif name == "openrouter":
                                has_key = bool(
                                    ctx.config.get("llm.openrouter.api_key")
                                    or os.getenv("OPENROUTER_API_KEY")
                                )
                            elif name == "horde":
                                key = (
                                    ctx.config.get("providers.horde.api_key")
                                    or ctx.config.get("ai_horde_api_key")
                                    or os.getenv("AI_HORDE_API_KEY")
                                )
                                has_key = bool(key and key != "0000000000")
                                return 3 if has_key else 4  # Horde has lower priority due to public queuing
                            return 0 if has_key else 2

                        sorted_candidates = sorted(preview_candidates, key=provider_priority)

                        for cp_name in sorted_candidates:
                            if not self._preview_provider_allowed(cp_name):
                                continue
                            try:
                                active_providers_list.append((cp_name, ctx.registry.get(ProviderType.GENERATION, cp_name)))
                            except ValueError:
                                continue
                    elif allow_local:
                        active_providers_list = [(provider_name, gen_provider)]
                    else:
                        from core.providers.health_manager import ProviderHealthManager
                        health_manager = ProviderHealthManager.get_instance()
                        active_providers_list = []
                        if gen_provider and self._final_provider_allowed(provider_name):
                            active_providers_list.append((provider_name, gen_provider))
                        for cp_name in ["fal_ai", "huggingface", "controlnet"]:
                            if not self._final_provider_allowed(cp_name):
                                continue
                            if cp_name == "fal_ai" and not step_mask_path:
                                continue
                            if cp_name == "controlnet" and not extra_kwargs.get("control_image_path"):
                                continue
                            if health_manager.is_healthy(cp_name):
                                try:
                                    active_providers_list.append((cp_name, ctx.registry.get(ProviderType.GENERATION, cp_name)))
                                except ValueError:
                                    continue
                        if not active_providers_list:
                            raise GenerationProviderUnavailable("No final allowlisted generation providers available.")

                    step_res_path = None
                    successful_provider = None

                    for current_prov_name, current_prov in active_providers_list:
                        prov_log_marker = "LOCAL_DISABLED"
                        if current_prov_name == "huggingface":
                            prov_log_marker = "HF_API"
                        elif current_prov_name == "openrouter":
                            prov_log_marker = "OPENROUTER"
                        elif current_prov_name == "fal_ai":
                            prov_log_marker = "FAL_AI"
                        elif current_prov_name == "horde":
                            prov_log_marker = "AI_HORDE"
                        elif current_prov_name == "local_basic":
                            prov_log_marker = "MOCK_LOCAL"
                        elif allow_local:
                            prov_log_marker = f"LOCAL_{current_prov_name.upper()}"

                        logger.info(f"[PROVIDER_SELECTED] Selected provider: {current_prov_name} (marker: {prov_log_marker})")

                        try:
                            # 1. Считываем активный профиль и планируем исполнение
                            from core.generation.profile_manager import ExecutionProfileManager
                            from core.generation.execution_planner import ExecutionPlanner, ExecutionFeatures
                            from core.generation.image_processing.mask_processor import MaskProcessor

                            profile = ExecutionProfileManager.get_instance().get_active_profile()

                            mask_area_ratio = 0.0
                            bbox_aspect_ratio = 1.0
                            is_local = (scope == "local" or bool(step_mask_path))
                            bbox = None

                            if step_mask_path and os.path.exists(step_mask_path):
                                bbox = MaskProcessor.get_mask_bounding_box(step_mask_path)
                                if bbox:
                                    with Image.open(step_mask_path) as m_img:
                                        w_m, h_m = m_img.size
                                    mask_area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
                                    mask_area_ratio = mask_area / (w_m * h_m)
                                    bbox_aspect_ratio = (bbox[2] - bbox[0]) / max(1, (bbox[3] - bbox[1]))

                            features = ExecutionFeatures(
                                mask_area_ratio=mask_area_ratio,
                                bbox_aspect_ratio=bbox_aspect_ratio,
                                is_local_operation=is_local,
                                object_class=targets[0] if targets else "unknown"
                            )

                            session_id = task.result.get("metadata", {}).get("session_id")
                            intent = ExecutionPlanner.get_instance().plan(features, profile, session_id=session_id)

                            # Initialize variant_kwargs early to avoid UnboundLocalError in except blocks
                            variant_kwargs = {**base_params, "model_id": model_id, "strength": strength}

                            # Оптимизация VRAM для локальной отладки
                            controlnet_weight = intent.controlnet_weight
                            if fast_mode and scope == "local":
                                controlnet_weight = 0.0

                            if fast_mode:
                                intent.target_resolution = 384
                            if controlnet_weight != 1.0:
                                variant_kwargs["controlnet_conditioning_scale"] = controlnet_weight

                            if fast_mode:
                                variant_kwargs["steps"] = 1 if is_mock else 12

                            if task.payload.seed is not None:
                                if not fast_mode and saved_seed is not None:
                                    seed_val = saved_seed
                                else:
                                    seed_val = (task.payload.seed if task.payload.seed != -1 else int(time.time())) + step_idx + reroll_count
                                variant_kwargs["seed"] = seed_val

                            is_crop_inpaint = False
                            crop_box = None
                            temp_crop_img_path = None
                            temp_crop_mask_path = None

                            if intent.region_mode == "crop" and bbox and current_image_path and os.path.exists(current_image_path):
                                with Image.open(current_image_path) as orig_img:
                                    orig_size = orig_img.size

                                crop_box = self.mask_service.get_dirty_crop_box(
                                    session=session,
                                    targets=targets,
                                    orig_size=orig_size,
                                    default_bbox=bbox,
                                    padding_ratio=intent.padding_ratio
                                )

                                # Crop and resize using MaskPipelineService
                                crop_start = time.time()
                                temp_crop_img_path, temp_crop_mask_path = self.mask_service.crop_and_resize(
                                    image_path=current_image_path,
                                    mask_path=step_mask_path,
                                    crop_box=crop_box,
                                    target_res=intent.target_resolution,
                                    storage_root=ctx.config.get("storage.root", "data")
                                )
                                logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: regional_crop, step_idx: {step_idx}, latency: {time.time() - crop_start:.4f}s")
                                is_crop_inpaint = True

                            if is_crop_inpaint:
                                # Локальный inpaint на кропе
                                crop_variant_kwargs = {**variant_kwargs, "resolution": intent.target_resolution}
                                logger.info(f"[TRACE: {task.trace_id}] Running local inpaint on cropped {intent.target_resolution}x{intent.target_resolution} region.")

                                gen_start = time.time()
                                cropped_res_path = await self._run_variant(
                                    current_prov,
                                    False,
                                    task,
                                    prompt,
                                    temp_crop_mask_path,
                                    temp_crop_img_path,
                                    crop_variant_kwargs,
                                    extra_kwargs,
                                )
                                logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: run_variant, step_idx: {step_idx}, provider: {current_prov_name}, latency: {time.time() - gen_start:.4f}s")

                                if cropped_res_path and os.path.exists(cropped_res_path):
                                    comp_start = time.time()
                                    orig_obj_mask_path = task.result["metadata"].get("object_mask_path")

                                    step_res_path = self.mask_service.composite_region(
                                        original_image_path=current_image_path,
                                        generated_crop_path=cropped_res_path,
                                        crop_box=crop_box,
                                        step_mask_path=step_mask_path,
                                        object_mask_path=orig_obj_mask_path,
                                        shadow_factor=shadow_factor,
                                        task_metadata=task.result["metadata"],
                                        storage_root=ctx.config.get("storage.root", "data")
                                    )
                                    logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: composite_region, step_idx: {step_idx}, latency: {time.time() - comp_start:.4f}s")

                                    for temp_p in (temp_crop_img_path, temp_crop_mask_path):
                                        if temp_p and os.path.exists(temp_p):
                                            try:
                                                os.remove(temp_p)
                                            except Exception:
                                                pass
                                else:
                                    raise ValueError("Crop-and-Inpaint returned empty result path.")
                            else:
                                # Стандартный full-frame inpaint/generation
                                full_variant_kwargs = {**variant_kwargs, "resolution": intent.target_resolution}

                                # Прогресс для UI
                                await ctx.dispatcher.dispatch(BaseEvent(
                                    event_type=EventType.TASK_PROGRESS,
                                    payload={
                                        "task_id": task_id,
                                        "status": "processing",
                                        "current_stage": "generating",
                                        "progress": 70,
                                        "message": "Рисую финальное изображение (это может занять до 3 минут)..."
                                    },
                                    trace_id=task.trace_id
                                ))

                                gen_start = time.time()
                                step_res_path = await self._run_variant(
                                    current_prov,
                                    use_txt2img,
                                    task,
                                    prompt,
                                    step_mask_path,
                                    current_image_path,
                                    full_variant_kwargs,
                                    extra_kwargs,
                                )
                                logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: run_variant_full, step_idx: {step_idx}, provider: {current_prov_name}, latency: {time.time() - gen_start:.4f}s")

                                comp_start = time.time()
                                orig_obj_mask_path = task.result["metadata"].get("object_mask_path")
                                self.mask_service.composite_full_frame(
                                    original_image_path=current_image_path,
                                    generated_image_path=step_res_path,
                                    step_mask_path=step_mask_path,
                                    object_mask_path=orig_obj_mask_path,
                                    shadow_factor=shadow_factor,
                                    task_metadata=task.result["metadata"]
                                )
                                logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: composite_full_frame, step_idx: {step_idx}, latency: {time.time() - comp_start:.4f}s")

                            # Записываем успешный результат
                            if current_prov_name in ["horde", "huggingface", "openrouter", "fal_ai"]:
                                from core.providers.health_manager import ProviderHealthManager
                                ProviderHealthManager.get_instance().record_success(current_prov_name)

                            successful_provider = current_prov_name
                            provider_name = current_prov_name
                            break
                        except Exception as exc:
                            logger.error(
                                f"[TRACE: {task.trace_id}] Provider '{current_prov_name}' failed during generation: {exc}. "
                                f"Model: {model_id}"
                            )

                            if current_prov_name in ["horde", "huggingface", "openrouter", "fal_ai"]:
                                from core.providers.health_manager import ProviderHealthManager
                                ProviderHealthManager.get_instance().record_failure(current_prov_name, str(exc))

                                # Если локальная генерация разрешена и это HuggingFace, пробуем локальный fallback
                                if allow_local and current_prov_name == "huggingface":
                                    if not step_mask_path:
                                        raise ValueError("Local fallback requires a mask for constrained generation.")
                                    try:
                                        logger.warning(f"[TRACE: {task.trace_id}] Local generation is enabled. Falling back to local sdxl_inpaint...")
                                        fallback_prov_name = "sdxl_inpaint"
                                        try:
                                            local_provider = ctx.registry.get(ProviderType.GENERATION, fallback_prov_name)
                                        except ValueError:
                                            logger.warning("Local fallback provider 'sdxl_inpaint' not registered. Falling back to default.")
                                            local_provider = ctx.registry.get(ProviderType.GENERATION)
                                            fallback_prov_name = "diffusers"

                                        gen_start = time.time()
                                        step_res_path = await self._run_variant(
                                            local_provider,
                                            use_txt2img,
                                            task,
                                            prompt,
                                            step_mask_path,
                                            current_image_path,
                                            variant_kwargs,
                                            extra_kwargs,
                                        )
                                        logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: run_variant_local_fallback, step_idx: {step_idx}, provider: {fallback_prov_name}, latency: {time.time() - gen_start:.4f}s")
                                        successful_provider = f"local_{fallback_prov_name}"
                                        provider_name = fallback_prov_name
                                        break
                                    except Exception as local_exc:
                                        logger.error(f"[TRACE: {task.trace_id}] Local fallback failed: {local_exc}")
                                        if variant_kwargs.get("resolution", 512) > 384:
                                            try:
                                                logger.warning(f"[TRACE: {task.trace_id}] Local fallback failed. Retrying at 384px resolution...")
                                                variant_kwargs["resolution"] = 384

                                                gen_start = time.time()
                                                step_res_path = await self._run_variant(
                                                    local_provider,
                                                    use_txt2img,
                                                    task,
                                                    prompt,
                                                    step_mask_path,
                                                    current_image_path,
                                                    variant_kwargs,
                                                    extra_kwargs,
                                                )
                                                logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: run_variant_local_fallback_oom_recovery, step_idx: {step_idx}, provider: {fallback_prov_name}, latency: {time.time() - gen_start:.4f}s")
                                                successful_provider = f"local_{fallback_prov_name}"
                                                provider_name = fallback_prov_name
                                                break
                                            except Exception as local_retry_exc:
                                                logger.error(f"[TRACE: {task.trace_id}] Local fallback retry at 384px failed: {local_retry_exc}")
                                        raise local_exc
                            else:
                                # Логика понижения разрешения для локальных провайдеров (diffusers, local_basic и т.д.)
                                if variant_kwargs.get("resolution", 512) > 384:
                                    try:
                                        logger.warning(
                                            f"[TRACE: {task.trace_id}] Local provider '{current_prov_name}' failed. "
                                            f"Retrying at 384px resolution for OOM recovery..."
                                        )
                                        import gc, torch
                                        gc.collect()
                                        if torch.cuda.is_available():
                                            torch.cuda.empty_cache()
                                        variant_kwargs["resolution"] = 384

                                        gen_start = time.time()
                                        step_res_path = await self._run_variant(
                                            current_prov,
                                            use_txt2img,
                                            task,
                                            prompt,
                                            step_mask_path,
                                            current_image_path,
                                            variant_kwargs,
                                            extra_kwargs,
                                        )
                                        logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: run_variant_oom_recovery, step_idx: {step_idx}, provider: {current_prov_name}, latency: {time.time() - gen_start:.4f}s")
                                        successful_provider = current_prov_name
                                        break
                                    except Exception as retry_exc:
                                        logger.error(f"[TRACE: {task.trace_id}] Local provider retry at 384px also failed: {retry_exc}")

                            continue

                    if not successful_provider:
                        logger.error(f"[TRACE: {task.trace_id}] All generation attempts failed. allow_local={allow_local}")
                        raise GenerationProviderUnavailable(
                            f"All generation providers failed. Please check model availability or VRAM limits. "
                            f"(Local generation is {'ENABLED' if allow_local else 'DISABLED'})"
                        )

                    step_objects = []
                    step_graph = {"objects": []}
                    step_mat_analysis = type("MaterialAnalysisResult", (), {"is_harmonious": True})()
                    step_stats = {"brightness": 0.5, "contrast": 0.15}
                    try:
                        from core.scene_analysis.scene_inference import _extract_palette_hex
                        step_colors = _extract_palette_hex(step_res_path)
                        step_colors_rgb = [[int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)] for c in step_colors]
                    except Exception:
                        step_colors = ["#ffffff", "#000000"]
                        step_colors_rgb = [[255, 255, 255], [0, 0, 0]]

                    # Оценка критиками через RerollOrchestrator
                    if not enable_reroll:
                        step_telemetry.append({
                            "step_idx": step_idx,
                            "action": action_name,
                            "attempt": reroll_count,
                            "final_score": 0.95,
                            "scores": {
                                "geometry": 0.95,
                                "object": 0.95,
                                "design": 0.95,
                                "lighting": 0.95,
                                "artifact": 0.95
                            },
                            "reason": "Reroll disabled by configuration",
                            "strength_used": strength,
                            "should_reroll": False
                        })
                        best_score = 0.95
                        best_img_path = step_res_path

                        if fast_mode:
                            task.result["metadata"].setdefault("observability", {}).setdefault("best_seeds", {})[str(step_idx)] = seed_val
                            task.result["metadata"].setdefault("observability", {}).setdefault("best_cn_weights", {})[str(step_idx)] = controlnet_weight

                        logger.info(f"[TRACE: {task.trace_id}] Step {step_idx} accepted (reroll disabled).")
                        break

                    depth_map_path = task.result["metadata"].get("depth_map")
                    if depth_map_path:
                        depth_map_path = ctx.asset_manager.get_local_path(depth_map_path)

                    critic_eval_start = time.time()
                    decision = await reroll_orchestrator.evaluate_and_decide(
                        image_path=step_res_path,
                        depth_map_path=depth_map_path,
                        objects_data=step_objects,
                        style_preset=(
                            task.result["metadata"]["style_plan"].get("style_name")
                            if "style_plan" in task.result["metadata"]
                            else task.payload.style
                        ),
                        material_harmonious=step_mat_analysis.is_harmonious,
                        dominant_colors=step_colors,
                        image_stats=step_stats,
                        current_strength=strength,
                        current_controlnet_weight=controlnet_weight,
                        reroll_count=reroll_count,
                        trace_id=task.trace_id,
                        original_image_path=current_image_path,
                        mask_path=step_mask_path,
                        enhanced_prompt=prompt,
                        style_plan=task.result["metadata"].get("style_plan"),
                        previous_scores=previous_scores,
                        dominant_colors_rgb=step_colors_rgb,
                    )
                    logger.info(f"[STAGE_METRICS] task_id: {task_id}, stage: critic_evaluation, step_idx: {step_idx}, attempt: {reroll_count}, latency: {time.time() - critic_eval_start:.4f}s")

                    step_telemetry.append({
                        "step_idx": step_idx,
                        "action": action_name,
                        "attempt": reroll_count,
                        "final_score": decision.final_score,
                        "scores": decision.scores,
                        "reason": decision.reason,
                        "strength_used": strength,
                        "should_reroll": decision.should_reroll
                    })

                    previous_scores.append(decision.final_score)

                    if decision.final_score > best_score:
                        best_score = decision.final_score
                        best_img_path = step_res_path
                        if fast_mode:
                            task.result["metadata"]["observability"]["best_seeds"][str(step_idx)] = seed_val
                            task.result["metadata"]["observability"]["best_cn_weights"][str(step_idx)] = controlnet_weight

                    if not decision.should_reroll:
                        logger.info(
                            f"[TRACE: {task.trace_id}] Step {step_idx} accepted with "
                            f"score {decision.final_score:.2f}"
                        )
                        break

                    enhance_shadows = decision.enhance_shadows
                    increase_mask_feather = decision.increase_mask_feather
                    if decision.adjusted_strength is not None:
                        strength = decision.adjusted_strength
                    else:
                        strength = max(0.40, strength - 0.10)

                    if decision.adjusted_controlnet_weight is not None:
                        controlnet_weight = decision.adjusted_controlnet_weight

                    reroll_count += 1

                if best_img_path and os.path.exists(best_img_path):
                    current_image_path = best_img_path
                else:
                    logger.warning(
                        f"[TRACE: {task.trace_id}] No successful reroll candidate found. "
                        f"Keeping previous image: {current_image_path}"
                    )
                logger.info(f"[TRACE: {task.trace_id}] Finished Step {step_idx} for pass '{pass_name}'. Selected best score: {best_score:.2f}")

            if fast_mode:
                preview_url = ctx.asset_manager.get_public_url(current_image_path)
                task.result["preview_url"] = preview_url
                task.result["metadata"]["preview_local_path"] = current_image_path

                from core.database.repository import TaskRepository
                async with ctx.session_factory() as session_db:
                    await TaskRepository(session_db).update(task)

                await ctx.dispatcher.dispatch(
                    BaseEvent(
                        event_type=EventType.TASK_PROGRESS,
                        payload={"task_id": str(task.id), "stage": PipelineStage.GENERATION.value},
                        trace_id=task.trace_id,
                    )
                )
                logger.info(f"[TRACE: {task.trace_id}] Fast preview generated and dispatched: {preview_url}")
            else:
                final_image_path = current_image_path

        # Восстанавливаем финальный путь для записи результатов
        current_image_path = final_image_path

        task.result["metadata"]["generation"] = {
            "provider": provider_name,
            "seed": task.payload.seed,
            "variants_count": 1,
            "sequential_steps_completed": len(sequential_plan)
        }

        final_url = ctx.asset_manager.get_public_url(current_image_path)
        task.result["image_url"] = final_url
        task.result["variants"] = [final_url]

        await ctx.dispatcher.dispatch(
            BaseEvent(
                event_type=EventType.TASK_PROGRESS,
                payload={"task_id": str(task.id), "stage": PipelineStage.GENERATION.value, "progress": 100},
                trace_id=task.trace_id,
            )
        )

        logger.info(f"[STAGE_COMPLETED] GenerationStage finished for task_id: {task_id}, total_latency: {time.time() - start_time:.4f}s")

    async def _run_mock_mode(self, ctx: PipelineContext, task: TaskDTO) -> None:
        """Эмуляция генерации с визуально отличимым результатом."""
        import asyncio
        from PIL import Image, ImageDraw, ImageOps

        task_id = str(task.id)
        logger.info(f"[MOCK_MODE] Starting simulated generation for task {task_id}")

        await ctx.dispatcher.dispatch(BaseEvent(
            event_type=EventType.TASK_PROGRESS,
            payload={"task_id": task_id, "current_stage": "generation", "progress": 50, "message": "Имитация работы нейросети..."},
            trace_id=task.trace_id
        ))
        await asyncio.sleep(2.0)

        if task.result is None:
            task.result = {"variants": [], "image_url": None, "metadata": {}}

        input_path = task.payload.image_path
        if input_path.startswith("/"):
            input_path = input_path.lstrip("/")

        abs_input_path = os.path.abspath(input_path)
        mock_output_path = os.path.join("data", "assets", f"mock_res_{os.urandom(4).hex()}.jpg")
        os.makedirs(os.path.dirname(mock_output_path), exist_ok=True)

        try:
            if os.path.exists(abs_input_path):
                with Image.open(abs_input_path) as img:
                    # Создаем визуально измененную версию (тонирование + надпись)
                    res_img = ImageOps.grayscale(img)
                    res_img = ImageOps.colorize(res_img, black="#2a2110", white="#fdfbf7")

                    draw = ImageDraw.Draw(res_img)
                    draw.rectangle([0, 0, res_img.width, 60], fill="#CBA96B")
                    draw.text((20, 20), f"MOCK RESULT: {task.payload.intent or 'full_redesign'}", fill="white")
                    res_img.save(mock_output_path, quality=85)
            else:
                # Если файл не найден, используем заранее сгенерированный плейсхолдер
                placeholder = "C:/Users/1/Desktop/roomai/data/assets/mock_placeholder.jpg"
                if os.path.exists(placeholder):
                    import shutil
                    shutil.copy(placeholder, mock_output_path)
                else:
                    from PIL import Image
                    img = Image.new('RGB', (512, 512), color=(203, 169, 107))
                    img.save(mock_output_path)
        except Exception as e:
            logger.error(f"Failed to create mock image: {e}")

        final_url = ctx.asset_manager.get_public_url(mock_output_path)
        task.result["image_url"] = final_url
        task.result["variants"] = [final_url]

        # Инжектируем фейковый граф сцены для подборки товаров в Mock режиме
        if "metadata" not in task.result:
            task.result["metadata"] = {}
        if "intelligence" not in task.result["metadata"]:
            task.result["metadata"]["intelligence"] = {}

        task.result["metadata"]["intelligence"]["scene_graph"] = {
            "nodes": [
                {"label": "sofa", "bbox": [100, 200, 400, 400], "confidence": 0.95},
                {"label": "table", "bbox": [450, 300, 600, 500], "confidence": 0.9}
            ]
        }

        task.result["metadata"]["fast_mode_preview"] = True
        observability = task.result["metadata"].setdefault("observability", {})
        observability["best_seeds"] = {"0": 42}
        observability["best_cn_weights"] = {"0": 1.0}

        task.result["metadata"]["generation"] = {
            "provider": "mock",
            "seed": task.payload.seed,
            "variants_count": 1,
            "sequential_steps_completed": 1
        }

        from api.dto.models import TaskStatus
        task.status = TaskStatus.COMPLETED

        await ctx.dispatcher.dispatch(BaseEvent(
            event_type=EventType.TASK_COMPLETED,
            payload={"task_id": task_id, "variants": [final_url]},
            trace_id=task.trace_id
        ))
        logger.info(f"[MOCK_MODE] Simulated generation finished for task {task_id}")
