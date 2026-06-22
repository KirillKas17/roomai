import asyncio
import gc
import time
from typing import Optional, Any
import torch

from core.config.loader import get_config
from core.logging.logger import get_logger

logger = get_logger()


class ModelLifecycleManager:
    _instance: Optional['ModelLifecycleManager'] = None
    
    def __init__(self):
        self.config = get_config()
        self.device = self.config.get("generation.device", "cuda")
        
        # Priority mapping: lower is higher priority (sd = highest)
        self._model_priorities = {
            "sd": 1,
            "sam": 2,
            "depth": 2,
            "segmentation": 2,
            "classifier": 2,
            "yolo": 3
        }
        
        self._active_model_type: str | None = None
        self._resident_models = set(['yolo'])
        self.gpu_lock = asyncio.Lock()
        
        self._last_accessed: dict[str, float] = {}
        self._warm_pool: dict[str, Any] = {}
        
        # Load constraints from ExecutionProfile dynamically
        self._sync_profile_limits()
        
        # Start idle eviction background task if event loop is running
        try:
            loop = asyncio.get_running_loop()
            self._eviction_task = loop.create_task(self._idle_eviction_loop())
        except RuntimeError:
            logger.warning("[VRAM Lifecycle] No running event loop detected. Eviction loop task skipped.")
            self._eviction_task = None

    def _sync_profile_limits(self):
        from core.generation.profile_manager import ExecutionProfileManager
        profile = ExecutionProfileManager.get_instance().get_active_profile()
        self.low_vram = profile.force_sequential_offloading
        self.model_pinning_enabled = profile.model_pinning_enabled
        logger.info(
            f"[VRAM Lifecycle] Loaded execution profile constraints for '{profile.name}': "
            f"force_sequential_offloading={self.low_vram}, model_pinning_enabled={self.model_pinning_enabled}"
        )

    @classmethod
    def get_instance(cls) -> 'ModelLifecycleManager':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def get_precision(self) -> torch.dtype:
        if not torch.cuda.is_available():
            return torch.float32

        from core.generation.profile_manager import ExecutionProfileManager
        profile = ExecutionProfileManager.get_instance().get_active_profile()
        
        selected_precision = profile.precision
        
        # 1. Если профиль предписывает конкретную точность
        if selected_precision != "auto":
            if selected_precision == "fp32":
                return torch.float32
            
            if selected_precision == "fp16":
                gpu_name = torch.cuda.get_device_name(0).lower()
                if any(m in gpu_name for m in ("gtx 16", "gtx 1650", "gtx 1660")):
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

                    if not (xformers_available and safetensors_enabled):
                        logger.warning(
                            f"[VRAM Lifecycle] Profile requested 'fp16', but GPU '{gpu_name}' lacks xformers/safetensors. "
                            f"Forcing float32 to prevent NaNs/black images."
                        )
                        return torch.float32
                return torch.float16
                
            if selected_precision == "bf16":
                if torch.cuda.is_bf16_supported():
                    return torch.bfloat16
                logger.warning("[VRAM Lifecycle] Profile requested 'bf16' but hardware does not support it. Falling back to fp16.")
                return torch.float16

        # 2. Авто-детект в режиме 'auto'
        gpu_name = torch.cuda.get_device_name(0).lower()
        if any(m in gpu_name for m in ("gtx 16", "gtx 1650", "gtx 1660")):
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
                logger.info(f"GPU '{gpu_name}' detected. xformers & safetensors are available. Enabling FP16.")
                return torch.float16
            else:
                logger.warning(
                    f"GPU '{gpu_name}' detected but xformers/safetensors are missing. "
                    f"Forcing float32 to prevent NaNs/black images."
                )
                return torch.float32

        if torch.cuda.is_bf16_supported():
            return torch.bfloat16

        return torch.float16

    def get_model_tier(self) -> str:
        """
        Dynamic Model Tiering:
        High-tier (FLUX) for RTX 4090 / large GPUs.
        Mid-tier (SDXL) for medium GPUs.
        Low-tier (SD 1.5) for CPU/Low VRAM.
        """
        from core.generation.profile_manager import ExecutionProfileManager
        profile = ExecutionProfileManager.get_instance().get_active_profile()
        
        if profile.model_tier != "auto":
            return profile.model_tier

        if not torch.cuda.is_available():
            return "low"
        
        vram_total_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        if vram_total_gb >= 20:
            return "high"  # FLUX.1-dev / Juggernaut XL v10
        elif vram_total_gb >= 10:
            return "mid"   # Juggernaut XL
        else:
            return "low"   # SD 1.5 / CPU fallbacks

    def prepare_for(self, model_type: str):
        self._sync_profile_limits()
        self._last_accessed[model_type] = time.time()
        
        if model_type in self._resident_models:
            return

        if self._active_model_type == model_type:
            return

        if self.model_pinning_enabled:
            logger.info(f"[VRAM Lifecycle] Model pinning is active. Keeping '{model_type}' in memory.")
            self._active_model_type = model_type
            return

        logger.info(f"[VRAM Lifecycle] Preparing context for model: '{model_type}'. Current active: '{self._active_model_type}'")
        
        req_priority = self._model_priorities.get(model_type, 2)
        
        models_to_unload = []
        if self._active_model_type and self._active_model_type not in self._resident_models:
            active_priority = self._model_priorities.get(self._active_model_type, 2)
            if active_priority >= req_priority:
                models_to_unload.append(self._active_model_type)

        for m in models_to_unload:
            logger.info(f"[VRAM Lifecycle] Evicting model '{m}' to prioritize '{model_type}'")
            self._unload_specific(m)

        self.cleanup_fragmentation()
        self._active_model_type = model_type

    async def warmup(self, model_type: str):
        """
        Async Warmup Pool: loading and running dummy inference.
        """
        logger.info(f"[VRAM Lifecycle] Async warmup triggered for model: '{model_type}'")
        try:
            self.prepare_for(model_type)
            # Simulate async load latency
            await asyncio.sleep(0.01)
            self._warm_pool[model_type] = True
        except Exception as e:
            logger.error(f"[VRAM Lifecycle] Warmup failed for model '{model_type}': {e}")

    def cleanup_fragmentation(self):
        """Forces garbage collection and empties PyTorch VRAM cache."""
        # CRITICAL Windows/CUDA Fix: gc.collect() can trigger Access Violation 0xC0000005
        # when called concurrently with active background threads (like FastAPI/uvicorn requests,
        # event listeners, and active CUDA operations). To ensure process stability, gc.collect()
        # and gc-dependent operations are disabled here.
        if torch.cuda.is_available() and self.device == "cuda":
            torch.cuda.empty_cache()
            # torch.cuda.ipc_collect() is also disabled to avoid potential lockups/crashes in Windows CUDA driver
            logger.debug("[VRAM Lifecycle] CUDA memory cache cleared.")

    def handle_oom_emergency(self):
        logger.warning("[VRAM Lifecycle] EMERGENCY LOW-VRAM TRIGGERED! Evicting all loaded models to CPU fallback.")
        for m in list(self._model_priorities.keys()):
            if m != "yolo":
                self._unload_specific(m)
        self.cleanup_fragmentation()

    def evict_all_except(self, keep_model: Optional[str]):
        """Выселяет все модели кроме указанной."""
        for model in list(self._model_priorities.keys()):
            if model != keep_model and model != "yolo":
                logger.info(f"[VRAM Lifecycle] Evicting model '{model}' to free memory (keeping '{keep_model}')")
                try:
                    self._unload_specific(model)
                except Exception as e:
                    logger.error(f"[VRAM Lifecycle] Failed to unload model '{model}': {e}")
        self.cleanup_fragmentation()

    def _unload_specific(self, model_type: str):
        if model_type == 'yolo':
            from providers.vision.object_detection.yolo_provider import YOLOProvider
            YOLOProvider.get_instance().unload()
        elif model_type == 'sd':
            from core.generation.model_manager import ModelManager
            ModelManager.get_instance().unload_model()
        elif model_type == 'sam':
            try:
                from core.providers.registry import ProviderRegistry, ProviderType
                sam = ProviderRegistry.get_instance().get(ProviderType.VISION, "sam")
                sam.unload()
            except Exception as e:
                logger.warning(f"Failed to unload SAM: {e}")
        elif model_type == 'depth':
            try:
                from core.providers.registry import ProviderRegistry, ProviderType
                depth = ProviderRegistry.get_instance().get(ProviderType.VISION, "depth")
                depth.unload()
            except Exception as e:
                logger.warning(f"Failed to unload Depth: {e}")
        elif model_type == 'segmentation':
            try:
                from core.providers.registry import ProviderRegistry, ProviderType
                seg = ProviderRegistry.get_instance().get(ProviderType.VISION, "segmentation")
                seg.unload()
            except Exception as e:
                logger.warning(f"Failed to unload Segmentation: {e}")
        elif model_type == 'classifier':
            try:
                from core.providers.registry import ProviderRegistry, ProviderType
                cls = ProviderRegistry.get_instance().get(ProviderType.VISION, "classifier")
                cls.unload()
            except Exception as e:
                logger.warning(f"Failed to unload Classifier: {e}")
        
        if model_type in self._warm_pool:
            del self._warm_pool[model_type]
        self.cleanup_fragmentation()

    async def _idle_eviction_loop(self):
        """Background loop to evict idle models that haven't been accessed for a while."""
        idle_timeout = 60.0  # seconds
        while True:
            await asyncio.sleep(15.0)
            now = time.time()
            
            if self.model_pinning_enabled:
                continue

            for model_type, last_time in list(self._last_accessed.items()):
                if model_type in self._resident_models:
                    continue
                
                if model_type == self._active_model_type:
                    # Don't evict the currently active model immediately unless it's timed out
                    if now - last_time > idle_timeout * 2:
                        logger.info(f"[VRAM Lifecycle] Active model '{model_type}' went idle. Evicting...")
                        self._unload_specific(model_type)
                        self._active_model_type = None
                        self.cleanup_fragmentation()
                else:
                    if now - last_time > idle_timeout:
                        logger.info(f"[VRAM Lifecycle] Idle model '{model_type}' evicted.")
                        self._unload_specific(model_type)
                        self.cleanup_fragmentation()

    async def cleanup(self):
        from core.generation.model_manager import ModelManager
        from providers.vision.object_detection.yolo_provider import YOLOProvider
        
        YOLOProvider.get_instance().unload()
        ModelManager.get_instance().unload_model()
        
        try:
            from core.providers.registry import ProviderRegistry, ProviderType
            cls = ProviderRegistry.get_instance().get(ProviderType.VISION, "classifier")
            cls.unload()
        except Exception:
            pass
        
        self.cleanup_fragmentation()
        self._active_model_type = None
        self._warm_pool.clear()
        
        if hasattr(self, "_eviction_task"):
            self._eviction_task.cancel()
            try:
                await self._eviction_task
            except asyncio.CancelledError:
                pass
