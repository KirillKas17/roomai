import os
import time
from typing import Any
from api.dto.models import TaskDTO
from core.config.loader import get_config
from core.exceptions.base import RoomAIException
from core.generation.session_manager import EditingSessionManager
from core.generation.provider_selector import ProviderSelector
from core.logging.logger import get_logger

logger = get_logger()

class GenerationOrchestrator:
    """
    Coordinates individual generation executions (variants), check stale tasks,
    and calls provider selector to validate constraints.
    """

    def __init__(self):
        self.config = get_config()
        self.selector = ProviderSelector()

    async def check_stale(self, task: TaskDTO) -> None:
        """Checks if the current task is stale before commencing heavy inference."""
        pid_str = str(task.project_id)

        # 1. Preview generation epoch validation
        if task.payload.fast_mode:
            client_epoch = task.payload.preview_generation_epoch
            session = await EditingSessionManager.get_instance().get_session_by_project(task.project_id)
            if session:
                current_epoch = session.preview_generation_epoch
                if client_epoch is not None and client_epoch < current_epoch:
                    raise RoomAIException(
                        f"Stale preview epoch. Task: {client_epoch}, Session: {current_epoch}",
                        code="stale_rejected"
                    )

        # 2. Scene state hash consistency check
        if task.payload.scene_state_hash:
            session = await EditingSessionManager.get_instance().get_session_by_project(task.project_id)
            if session and session.scene_state_hash != task.payload.scene_state_hash:
                raise RoomAIException(
                    f"Stale scene state hash. Task: {task.payload.scene_state_hash}, Session: {session.scene_state_hash}",
                    code="stale_rejected"
                )

        # 3. Generation epoch check
        requested_epoch = task.payload.generation_epoch
        if requested_epoch is not None:
            session = await EditingSessionManager.get_instance().get_session_by_project(task.project_id)
            if session and session.generation_epoch != requested_epoch:
                logger.warning(
                    f"[STALE_JOB_CANCELLED] requested_epoch: {requested_epoch}, "
                    f"session.generation_epoch: {session.generation_epoch}"
                )
                raise RoomAIException(
                    f"[STALE_JOB_CANCELLED] requested_epoch: {requested_epoch}, current: {session.generation_epoch}",
                    code="stale_rejected"
                )

    async def run_variant(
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
        """Executes a single image generation variant with the chosen provider."""
        provider_name = gen_provider.__class__.__name__ if gen_provider else "unknown"
        self.selector.validate_generation_constraints(task, provider_name, task.payload.fast_mode, mask_path, extra_kwargs)

        logger.info(
            f"\n"
            f"========================================\n"
            f"FINAL PROVIDER PROMPT:\n"
            f"PROVIDER: {provider_name}\n"
            f"PROMPT: {prompt}\n"
            f"NEGATIVE PROMPT: {task.payload.negative_prompt}\n"
            f"RESOLUTION: {variant_kwargs.get('resolution', 512)}\n"
            f"STEPS: {variant_kwargs.get('steps', 30)}\n"
            f"CFG: {variant_kwargs.get('cfg', 6.5) or variant_kwargs.get('guidance_scale', 7.5)}\n"
            f"STRENGTH: {variant_kwargs.get('strength', 0.8)}\n"
            f"SEED: {variant_kwargs.get('seed', -1)}\n"
            f"SAMPLER: {variant_kwargs.get('sampler_name', 'Euler a') or variant_kwargs.get('scheduler', 'DPM++ 2M SDE Karras')}\n"
            f"========================================"
        )

        logger.info(f"[INFERENCE_STARTED] Provider: {provider_name}, txt2img: {use_txt2img}, Prompt: {prompt[:50]}")

        # --- SPONSORED VISUAL CONDITIONING ---
        # If injected products have images, we pass them as reference signals
        injected = task.result.get("metadata", {}).get("injected_products", [])
        if injected:
            reference_images = [p["image_url"] for p in injected if p.get("image_url")]
            if reference_images:
                # Add to extra_kwargs for IP-Adapter/ControlNet supported providers
                extra_kwargs["injected_reference_images"] = reference_images
                logger.info(f"[Sponsored] Added {len(reference_images)} visual references to inference.")
        # -------------------------------------

        start_t = time.time()
        try:
            merged_kwargs = {**variant_kwargs, **extra_kwargs}
            if use_txt2img:
                res = await gen_provider.generate_image(
                    prompt=prompt,
                    negative_prompt=task.payload.negative_prompt,
                    width=variant_kwargs.get("resolution", 512),
                    height=variant_kwargs.get("resolution", 512),
                    num_inference_steps=variant_kwargs.get("steps", 30),
                    **merged_kwargs,
                )
            else:
                if hasattr(gen_provider, "image_to_image"):
                    res = await gen_provider.image_to_image(
                        source_image_path,
                        prompt,
                        mask_path=mask_path,
                        **merged_kwargs,
                    )
                else:
                    raise ValueError("Resolved generation provider has no image_to_image capability.")

            logger.info(f"[INFERENCE_FINISHED] Provider: {provider_name} completed in {time.time() - start_t:.2f}s")
            return res
        except Exception as e:
            logger.error(f"[INFERENCE_FAILED] Provider: {provider_name} failed: {e}")
            raise e
