import torch
from core.logging.logger import get_logger
from core.generation.vram_stabilizer import VRAMStabilizationController

logger = get_logger()

class VRAMManager:
    """
    Manages VRAM monitoring, stabilization controller hooks, 
    and adaptive resolution selection for image generation passes.
    """

    @staticmethod
    def get_free_vram_mb() -> float:
        """Helper to get currently available VRAM in megabytes."""
        if torch.cuda.is_available():
            try:
                total = torch.cuda.get_device_properties(0).total_memory / (1024 * 1024)
                allocated = torch.cuda.memory_allocated(0) / (1024 * 1024)
                return total - allocated
            except Exception as e:
                logger.warning(f"[VRAMManager] Failed to get GPU memory details: {e}")
        return 6000.0  # Default fallback VRAM size

    def select_preview_resolution(
        self,
        bbox: list[float] | None,
        available_vram_mb: float,
        is_fast_interaction: bool = False
    ) -> int:
        """Adaptive preview resolution selection depending on VRAM and mask box area ratio."""
        if not bbox:
            return 384
        
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        area_ratio = w * h
        
        if is_fast_interaction:
            return 256
            
        if available_vram_mb < 4500.0:
            return 256 if area_ratio < 0.1 else 384
            
        if area_ratio < 0.05:
            return 256
        elif area_ratio < 0.25:
            return 384
        else:
            return 512

    def monitor_and_stabilize(self, phase: str = "generation") -> dict:
        """Wrapper for VRAM stabilization controller monitoring."""
        return VRAMStabilizationController.get_instance().monitor_and_stabilize(phase)
