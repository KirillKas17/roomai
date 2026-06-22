import gc
import torch
import time
from typing import Dict, Optional, List
from core.logging.logger import get_logger
from core.config.loader import get_config

logger = get_logger()

class VRAMOrchestrator:
    _instance: Optional['VRAMOrchestrator'] = None

    def __init__(self):
        config = get_config()
        self.max_vram_mb = config.get("vram.hard_threshold_mb", 5400.0)
        self.emergency_threshold_mb = config.get("vram.emergency_threshold_mb", 5700.0)
        
        # In MB
        self.projected_usage: Dict[str, float] = {
            "yolo": 200.0,
            "sam": 1200.0,
            "sd": 2500.0,
            "sdxl": 2500.0,
            "ic-light": 1000.0,
            "depth": 800.0,
            "segmentation": 800.0,
        }
        
        self.residency: Dict[str, str] = {
            "yolo": "loaded"  # YOLO is typically resident
        }
        
    @classmethod
    def get_instance(cls) -> 'VRAMOrchestrator':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def track_residency(self, provider_name: str, state: str) -> None:
        """Track if model is 'loaded', 'offloaded', or 'cpu'."""
        self.residency[provider_name] = state
        logger.info(f"[VRAM Orchestrator] Provider '{provider_name}' residency changed to '{state}'")

    def get_projected_vram(self, provider_name: str) -> float:
        return self.projected_usage.get(provider_name, 1000.0)

    def calculate_pressure_scores(self) -> dict:
        """
        Calculates:
        - fragmentation_score (reserved / allocated)
        - residency_score (total projected VRAM of currently loaded models)
        - projected_allocation_score (predicted VRAM after loading pending models)
        """
        if not torch.cuda.is_available():
            return {
                "fragmentation_score": 1.0,
                "residency_score": 0.0,
                "projected_allocation_score": 0.0
            }
        
        allocated = torch.cuda.memory_allocated(0) / (1024 * 1024)
        reserved = torch.cuda.memory_reserved(0) / (1024 * 1024)
        
        fragmentation_score = reserved / allocated if allocated > 0 else 1.0
        
        residency_score = sum(
            self.get_projected_vram(name)
            for name, state in self.residency.items()
            if state == "loaded"
        )
        
        return {
            "fragmentation_score": round(fragmentation_score, 2),
            "residency_score": round(residency_score, 2),
            "allocated_mb": round(allocated, 2),
            "reserved_mb": round(reserved, 2)
        }

    async def prepare_for_inference(self, target_provider: str) -> dict:
        """
        Proactively unloads conflicting models to fit the target_provider.
        Returns adaptation dictionary: {"resolution_limit": int | None, "force_cpu": bool}
        """
        if not torch.cuda.is_available():
            return {"resolution_limit": None, "force_cpu": True}

        scores = self.calculate_pressure_scores()
        allocated = scores["allocated_mb"]
        projected_needed = self.get_projected_vram(target_provider)
        
        logger.info(
            f"[VRAM Orchestrator] Target provider '{target_provider}' needs ~{projected_needed}MB VRAM. "
            f"Currently allocated: {allocated:.1f}MB."
        )

        # Evict conflicting providers if loading target would exceed limit
        if allocated + projected_needed > self.max_vram_mb:
            logger.warning(
                f"[VRAM Orchestrator] Projected VRAM ({allocated + projected_needed:.1f}MB) "
                f"exceeds limit ({self.max_vram_mb:.1f}MB). Running predictive eviction."
            )
            
            # Identify models to unload (any loaded model that is NOT the target and NOT yolo)
            from providers.provider_registry import RuntimeProviderRegistry
            registry = RuntimeProviderRegistry.get_instance()
            
            for name, state in list(self.residency.items()):
                if name != target_provider and name != "yolo" and state == "loaded":
                    logger.info(f"[VRAM Orchestrator] Proactively unloading '{name}' to make room for '{target_provider}'")
                    try:
                        # Unload via registry if available, else fallback to ModelLifecycleManager
                        if name in registry.list_providers():
                            await registry.get(name).unload()
                        else:
                            from core.generation.lifecycle_manager import ModelLifecycleManager
                            ModelLifecycleManager.get_instance()._unload_specific(name)
                        
                        self.track_residency(name, "offloaded")
                    except Exception as e:
                        logger.error(f"[VRAM Orchestrator] Failed to unload '{name}': {e}")

            # Collect garbage and empty cache
            gc.collect()
            torch.cuda.empty_cache()
            
            # Recalculate
            scores = self.calculate_pressure_scores()
            allocated = scores["allocated_mb"]

        # Adapt resolution or mode if still tight
        adaptation = {"resolution_limit": None, "force_cpu": False}
        if allocated + projected_needed > self.emergency_threshold_mb:
            logger.error(f"[VRAM Orchestrator] EMERGENCY: VRAM extremely high! Forcing compact mode and CPU.")
            adaptation["resolution_limit"] = 256
            adaptation["force_cpu"] = True
        elif allocated + projected_needed > self.max_vram_mb:
            logger.warning(f"[VRAM Orchestrator] VRAM is still tight. Restricting resolution to 512px.")
            adaptation["resolution_limit"] = 512

        self.track_residency(target_provider, "loaded")
        return adaptation
