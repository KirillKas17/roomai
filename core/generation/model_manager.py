from typing import Optional, Any

import torch
from diffusers import (
    ControlNetModel,
    DPMSolverMultistepScheduler,
    EulerAncestralDiscreteScheduler,
    AutoPipelineForText2Image,
    AutoPipelineForImage2Image,
    AutoPipelineForInpainting,
    StableDiffusionXLControlNetInpaintPipeline,
    StableDiffusionControlNetInpaintPipeline,
)

from core.config.loader import get_config
from core.logging.logger import get_logger

logger = get_logger()


# Blacklist is evaluated dynamically based on xformers & safetensors availability
class ModelManager:
    _instance: Optional["ModelManager"] = None

    def __init__(self):
        self.config = get_config()
        self.requested_device = str(self.config.get("generation.device", "cuda"))
        self.device = self._resolve_device(self.requested_device)
        self.low_vram = self.config.get("generation.low_vram_mode", True)
        self._current_pipeline: Any = None
        self._current_model_id: str | None = None
        self._pipeline_type: str | None = None
        self._controlnet_models: dict[str, ControlNetModel] = {}

    @classmethod
    def get_instance(cls) -> "ModelManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _resolve_device(self, requested_device: str) -> str:
        device = (requested_device or "cuda").lower()
        if device.startswith("cuda") and not torch.cuda.is_available():
            logger.warning(
                "CUDA device requested but unavailable. Falling back to CPU float32 runtime."
            )
            return "cpu"
        return device

    def _is_cuda_runtime(self) -> bool:
        return str(self.device).startswith("cuda") and torch.cuda.is_available()

    def _cuda_device_index(self) -> int:
        _, _, raw_index = str(self.device).partition(":")
        if raw_index.isdigit():
            return int(raw_index)
        return 0

    def _is_fp16_blacklisted_gpu(self) -> bool:
        if not self._is_cuda_runtime():
            return False
        gpu_name = torch.cuda.get_device_name(self._cuda_device_index()).lower()
        is_gtx16 = any(marker in gpu_name for marker in ("gtx 16", "gtx 1650", "gtx 1660"))
        
        if is_gtx16:
            try:
                import xformers
                xformers_available = True
            except ImportError:
                xformers_available = False

            try:
                import safetensors
                safetensors_enabled = True
            except ImportError:
                safetensors_enabled = False

            if xformers_available and safetensors_enabled:
                logger.info(
                    f"[Precision] GTX 16xx GPU detected ({gpu_name}). "
                    f"xformers and safetensors are available. Enabling FP16 execution."
                )
                return False  # Allow FP16
            else:
                logger.warning(
                    f"[Precision] GTX 16xx GPU detected ({gpu_name}) but xformers/safetensors "
                    f"are not fully available (xformers: {xformers_available}, safetensors: {safetensors_enabled}). "
                    f"Falling back to float32 to prevent black images."
                )
                return True  # Force float32
        return False

    def _select_torch_dtype(self) -> torch.dtype:
        precision = str(self.config.get("generation.precision", "auto")).lower()

        if precision in {"fp32", "float32", "full", "no-half", "no_half"}:
            return torch.float32

        if precision in {"fp16", "float16", "half"}:
            if self._is_cuda_runtime():
                return torch.float16
            logger.warning("generation.precision=fp16 requested without CUDA. Using float32.")
            return torch.float32

        if not self._is_cuda_runtime():
            return torch.float32

        if self._is_fp16_blacklisted_gpu():
            return torch.float32

        return torch.float16

    def get_controlnet(self, controlnet_id: str) -> ControlNetModel:
        if controlnet_id in self._controlnet_models:
            return self._controlnet_models[controlnet_id]

        logger.info(f"Loading ControlNet model {controlnet_id}...")
        dtype = self._select_torch_dtype()
        controlnet = ControlNetModel.from_pretrained(controlnet_id, torch_dtype=dtype)

        if not self.low_vram:
            controlnet.to(self.device)

        self._controlnet_models[controlnet_id] = controlnet
        return controlnet

    def load_pipeline(
        self, model_id: str, pipeline_type: str = "txt2img", controlnet_id: str | None = None
    ) -> Any:
        # If same model and type and controlnet, return existing
        if (
            self._current_pipeline is not None
            and self._current_model_id == model_id
            and self._pipeline_type == pipeline_type
        ):
            return self._current_pipeline

        # Cleanup before loading new model
        self.unload_model()

        # Switch context to free VRAM from SAM/Depth
        from core.generation.lifecycle_manager import ModelLifecycleManager
        ModelLifecycleManager.get_instance().prepare_for("sd")

        logger.info(f"Loading pipeline {pipeline_type} for model {model_id}...")

        dtype = self._select_torch_dtype()
        logger.info(
            f"Generation runtime selected: device={self.device}, dtype={dtype}, "
            f"low_vram={self.low_vram}"
        )

        try:
            pipeline_kwargs = {"torch_dtype": dtype}
            # Only pass safety_checker=None if model is not SDXL or Flux (which don't accept it)
            is_xl_or_flux = "xl" in model_id.lower() or "flux" in model_id.lower()
            if not is_xl_or_flux:
                pipeline_kwargs["safety_checker"] = None

            if pipeline_type == "controlnet_inpaint":
                if not controlnet_id:
                    raise ValueError("controlnet_id is required for controlnet_inpaint pipeline")

                controlnet = self.get_controlnet(controlnet_id)
                pipeline_kwargs["controlnet"] = controlnet
                if "xl" in model_id.lower():
                    pipe = StableDiffusionXLControlNetInpaintPipeline.from_pretrained(
                        model_id, **pipeline_kwargs
                    )
                else:
                    pipe = StableDiffusionControlNetInpaintPipeline.from_pretrained(
                        model_id, **pipeline_kwargs
                    )
            elif pipeline_type == "inpaint":
                pipe = AutoPipelineForInpainting.from_pretrained(
                    model_id, **pipeline_kwargs
                )
            elif pipeline_type == "img2img":
                pipe = AutoPipelineForImage2Image.from_pretrained(
                    model_id, **pipeline_kwargs
                )
            else:
                pipe = AutoPipelineForText2Image.from_pretrained(
                    model_id, **pipeline_kwargs
                )

            # Optimizations
            if self.low_vram:
                if (
                    self.config.get("generation.enable_sequential_cpu_offload", True)
                    and self._is_cuda_runtime()
                ):
                    pipe.enable_sequential_cpu_offload(device=self.device)
                elif (
                    self.config.get("generation.enable_cpu_offload", True)
                    and self._is_cuda_runtime()
                ):
                    pipe.enable_model_cpu_offload(device=self.device)
                else:
                    pipe.to(self.device)
                if self.config.get("generation.attention_slicing", True):
                    pipe.enable_attention_slicing()
            else:
                pipe.to(self.device)

            # Configure scheduler
            scheduler_name = self.config.get("generation.scheduler", "dpm++_2m_karras").lower()
            if scheduler_name == "euler_a":
                pipe.scheduler = EulerAncestralDiscreteScheduler.from_config(pipe.scheduler.config)
            else:
                pipe.scheduler = DPMSolverMultistepScheduler.from_config(
                    pipe.scheduler.config, use_karras_sigmas=True
                )

            self._current_pipeline = pipe
            self._current_model_id = model_id
            self._pipeline_type = pipeline_type

            return pipe
        except Exception as e:
            logger.error(f"Failed to load model {model_id}: {e}")
            raise

    def unload_model(self):
        if self._current_pipeline is not None:
            logger.info("Unloading current model to free VRAM...")
            self._current_pipeline = None
            self._current_model_id = None
            self._pipeline_type = None

        # We might want to keep controlnet models cached but offloaded
        if self.device == "cuda":
            torch.cuda.empty_cache()
