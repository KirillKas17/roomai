import gc
import time
import torch
from core.logging.logger import get_logger
from core.config.loader import get_config

logger = get_logger()


class VRAMStabilizationController:
    _instance = None

    def __init__(self):
        config = get_config()
        self.soft_threshold_mb = config.get("vram.soft_threshold_mb", 4800.0)
        self.hard_threshold_mb = config.get("vram.hard_threshold_mb", 5400.0)
        self.emergency_threshold_mb = config.get("vram.emergency_threshold_mb", 5700.0)
        self.compact_mode_active = False
        self.telemetry_history: list[dict] = []
        self.preview_count_since_cleanup = 0

    @classmethod
    def get_instance(cls) -> 'VRAMStabilizationController':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def get_vram_info(self) -> tuple[float, float]:
        if not torch.cuda.is_available():
            return 0.0, 0.0
        allocated = torch.cuda.memory_allocated(0) / (1024 * 1024)
        reserved = torch.cuda.memory_reserved(0) / (1024 * 1024)
        return allocated, reserved

    def record_telemetry(self, allocated: float, reserved: float, peak: float, ratio: float):
        self.telemetry_history.append({
            "timestamp": time.time(),
            "allocated_mb": round(allocated, 2),
            "reserved_mb": round(reserved, 2),
            "peak_mb": round(peak, 2),
            "fragmentation_ratio": round(ratio, 2),
            "preview_count_since_cleanup": self.preview_count_since_cleanup
        })
        if len(self.telemetry_history) > 50:
            self.telemetry_history.pop(0)

    def check_fragmentation_and_clear(self) -> bool:
        """
        Проверяет разницу между резервируемой и выделенной памятью.
        Если разница (фрагментация) > 1.5 GB или ratio > 1.8, принудительно очищает кэш.
        """
        if not torch.cuda.is_available():
            return False
        allocated, reserved = self.get_vram_info()
        peak = torch.cuda.max_memory_allocated(0) / (1024 * 1024)
        
        ratio = reserved / allocated if allocated > 0 else 1.0
        self.record_telemetry(allocated, reserved, peak, ratio)
        
        fragmentation = reserved - allocated
        # Если фрагментация > 1.5 GB или ratio > 1.8 (при условии, что выделено хотя бы 100 MB)
        if fragmentation > 1536.0 or (ratio > 1.8 and allocated > 100.0):
            logger.warning(
                f"[VRAM Monitor] High fragmentation detected: {fragmentation:.1f}MB, ratio: {ratio:.2f} "
                f"(Reserved: {reserved:.1f}MB, Allocated: {allocated:.1f}MB). "
                f"Forcing empty_cache() and evicting models."
            )
            from core.generation.lifecycle_manager import ModelLifecycleManager
            try:
                ModelLifecycleManager.get_instance().evict_all_except(None)
            except Exception as e:
                logger.error(f"[VRAM Monitor] Model eviction failed: {e}")
                
            gc.collect()
            torch.cuda.empty_cache()
            self.preview_count_since_cleanup = 0
            return True
        return False

    def monitor_and_stabilize(self, current_stage_name: str = "") -> dict:
        """
        Проверяет VRAM перед генерацией и выполняет дефрагментацию/выселение моделей.
        Возвращает параметры адаптации: {"resolution_limit": int | None, "force_cpu": bool}
        """
        if not torch.cuda.is_available():
            return {"resolution_limit": None, "force_cpu": True}

        if "generation" in current_stage_name:
            self.preview_count_since_cleanup += 1

        # Сначала проверяем фрагментацию
        self.check_fragmentation_and_clear()

        allocated, reserved = self.get_vram_info()
        logger.info(
            f"[VRAM Monitor] Stage: {current_stage_name}. "
            f"Allocated: {allocated:.1f}MB, Reserved: {reserved:.1f}MB"
        )

        adaptation = {"resolution_limit": None, "force_cpu": False}

        # 1. Soft threshold - принудительный сбор мусора и очистка кеша
        if allocated > self.soft_threshold_mb:
            logger.info("[VRAM Monitor] Soft threshold exceeded. Cleaning CUDA cache.")
            gc.collect()
            torch.cuda.empty_cache()
            allocated, reserved = self.get_vram_info()

        # 2. Hard threshold - агрессивное выселение неиспользуемых моделей и лимит разрешения
        if allocated > self.hard_threshold_mb:
            logger.warning("[VRAM Monitor] Hard threshold exceeded. Evicting inactive models and limiting resolution to 512px.")
            adaptation["resolution_limit"] = 512
            from core.generation.lifecycle_manager import ModelLifecycleManager
            try:
                active_model = "sd" if "generation" in current_stage_name else None
                if active_model:
                    ModelLifecycleManager.get_instance().evict_all_except(active_model)
                else:
                    ModelLifecycleManager.get_instance().evict_all_except(None)
            except Exception as e:
                logger.error(f"[VRAM Monitor] Eviction failed: {e}")
            
            gc.collect()
            torch.cuda.empty_cache()
            allocated, reserved = self.get_vram_info()

        # 3. Emergency threshold - активация Compact Mode и переход на CPU
        if allocated > self.emergency_threshold_mb:
            logger.error("[VRAM Monitor] EMERGENCY threshold exceeded! Activating Compact Mode.")
            self.compact_mode_active = True
            adaptation["resolution_limit"] = 256
            adaptation["force_cpu"] = True
        else:
            self.compact_mode_active = False

        return adaptation
