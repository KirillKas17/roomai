import logging
import os
import sys
import time
import traceback
import uuid
from datetime import datetime
from typing import Any

import torch
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from PIL import Image

from core.config.loader import get_config
from core.generation.model_manager import ModelManager
from core.storage.asset_manager import AssetManager

# 1. Setup specialized debug logger
debug_logger = logging.getLogger("debug_generation")
debug_logger.setLevel(logging.DEBUG)
handler = logging.FileHandler("logs/debug_generation.log", encoding="utf-8")
formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
handler.setFormatter(formatter)
debug_logger.addHandler(handler)

router = APIRouter()
asset_manager = AssetManager.get_instance()
model_manager = ModelManager.get_instance()
config = get_config()


class SimpleInpaintRequest(BaseModel):
    image_path: str
    mask_path: str
    prompt: str
    negative_prompt: str = ""
    steps: int = 20
    guidance_scale: float = 7.5
    seed: int = -1
    resolution: int = 512


def get_vram_info():
    if torch.cuda.is_available():
        allocated = torch.cuda.memory_allocated() / 1024**2
        reserved = torch.cuda.memory_reserved() / 1024**2
        free = (
            torch.cuda.get_device_properties(0).total_memory - torch.cuda.memory_allocated()
        ) / 1024**2
        return f"Allocated: {allocated:.2f}MB, Reserved: {reserved:.2f}MB, Free: {free:.2f}MB"
    return "CUDA not available"


@router.post("/simple_inpaint")
async def simple_inpaint(request: SimpleInpaintRequest):
    debug_logger.info("=== START DEBUG GENERATION ===")
    debug_logger.info(f"Request: {request.model_dump()}")

    start_time = time.time()

    try:
        # 1. Validation
        if not torch.cuda.is_available():
            raise Exception("CUDA is not available. Local generation requires GPU.")

        debug_logger.info(f"VRAM Before: {get_vram_info()}")

        # 2. Path Resolution
        local_image = asset_manager.get_local_path(request.image_path)
        local_mask = asset_manager.get_local_path(request.mask_path)

        if not os.path.exists(local_image):
            raise Exception(f"Image not found: {local_image}")
        if not os.path.exists(local_mask):
            raise Exception(f"Mask not found: {local_mask}")

        # 3. Model Loading
        model_id = config.get("generation.inpaint_model", "runwayml/stable-diffusion-inpainting")
        debug_logger.info(f"Loading inpaint model: {model_id}")

        load_start = time.time()
        try:
            pipe = model_manager.load_pipeline(model_id, "inpaint")
        except Exception as model_err:
            debug_logger.error(f"FATAL: Model {model_id} could not be loaded. Error: {model_err}")
            debug_logger.info(
                "HINT: Try running 'python scripts/download_models.py' or check your internet connection."
            )
            raise model_err

        debug_logger.info(f"Model loaded in {time.time() - load_start:.2f}s")
        debug_logger.info(f"Scheduler: {type(pipe.scheduler).__name__}")
        debug_logger.info(f"Device: {pipe.device}, Dtype: {pipe.dtype}")

        # 4. Image Preparation
        res = request.resolution
        debug_logger.info(f"Preparing images with resolution: {res}")

        init_image = Image.open(local_image).convert("RGB").resize((res, res))
        mask_image = Image.open(local_mask).convert("L").resize((res, res))

        # Diagnostic: Check mask content
        import numpy as np

        mask_array = np.array(mask_image)
        debug_logger.info(
            f"Mask stats: min={mask_array.min()}, max={mask_array.max()}, mean={mask_array.mean():.2f}"
        )

        if mask_array.max() == 0:
            debug_logger.warning("WARNING: Mask is completely BLACK. Nothing will be inpainted.")
        if mask_array.min() == 255:
            debug_logger.warning(
                "WARNING: Mask is completely WHITE. Entire image will be replaced."
            )

        debug_logger.info(f"Init Image size: {init_image.size}, Mask size: {mask_image.size}")

        # 5. Generation
        gen_start = time.time()
        generator = None
        if request.seed != -1:
            generator = torch.Generator(device=model_manager.device).manual_seed(request.seed)
            debug_logger.info(f"Using fixed seed: {request.seed}")
        else:
            debug_logger.info("Using random seed")

        debug_logger.info(
            f"Running inference... steps={request.steps}, cfg={request.guidance_scale}"
        )

        try:
            # We can't easily get tensor shapes before the pipe runs internally,
            # but we can log that we are entering the __call__
            debug_logger.debug("Entering Diffusers __call__")

            result_wrapper = pipe(
                prompt=request.prompt,
                negative_prompt=request.negative_prompt,
                image=init_image,
                mask_image=mask_image,
                height=res,
                width=res,
                num_inference_steps=request.steps,
                guidance_scale=request.guidance_scale,
                generator=generator,
                strength=1.0,  # Full replace in mask
            )
            result = result_wrapper.images[0]
            debug_logger.debug("Diffusers __call__ completed successfully")

        except torch.cuda.OutOfMemoryError as oom:
            debug_logger.error("CUDA OOM detected! Attempting recovery...")
            torch.cuda.empty_cache()

            # Failsafe: Retry with lower resolution and attention slicing
            debug_logger.info("RETRYING with resolution 384 and lower steps")
            pipe.enable_attention_slicing()
            if hasattr(pipe, "enable_model_cpu_offload"):
                pipe.enable_model_cpu_offload()

            res_retry = 384
            init_image_retry = Image.open(local_image).convert("RGB").resize((res_retry, res_retry))
            mask_image_retry = Image.open(local_mask).convert("L").resize((res_retry, res_retry))

            result_wrapper = pipe(
                prompt=request.prompt,
                negative_prompt=request.negative_prompt,
                image=init_image_retry,
                mask_image=mask_image_retry,
                height=res_retry,
                width=res_retry,
                num_inference_steps=max(10, request.steps // 2),
                guidance_scale=request.guidance_scale,
                generator=generator,
                strength=1.0,
            )
            result = result_wrapper.images[0]
            debug_logger.info("Recovery generation successful!")

        # 6. Save & Return
        output_uri = asset_manager.create_uri(None, "debug_gen", "png")
        output_path = asset_manager.get_local_path(output_uri)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        result.save(output_path)

        public_url = asset_manager.get_public_url(output_uri)

        total_time = time.time() - start_time
        debug_logger.info(f"Generation COMPLETED in {total_time:.2f}s")
        debug_logger.info(f"VRAM After: {get_vram_info()}")
        debug_logger.info(f"Result URL: {public_url}")

        return {
            "success": True,
            "image_url": public_url,
            "metadata": {
                "time": total_time,
                "vram": get_vram_info(),
                "resolution": res if "res_retry" not in locals() else res_retry,
            },
        }

    except Exception as e:
        error_trace = traceback.format_exc()
        debug_logger.error(f"Generation FAILED: {str(e)}\n{error_trace}")

        return {
            "success": False,
            "error": str(e),
            "traceback": error_trace,
            "debug_hint": "Check logs/debug_generation.log for full details.",
        }
