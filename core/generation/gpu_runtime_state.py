import torch
from typing import Dict, List
from core.logging.logger import get_logger

logger = get_logger()

class GPURuntimeState:
    """Tracks active model residency, memory consumption, and properties of the GPU."""
    def __init__(self):
        self.device_name = "CPU"
        self.total_memory_mb = 0.0
        
        if torch.cuda.is_available():
            self.device_name = torch.cuda.get_device_name(0)
            self.total_memory_mb = torch.cuda.get_device_properties(0).total_memory / (1024 * 1024)
            
        logger.info(f"[GPURuntimeState] Detected hardware: {self.device_name} with {self.total_memory_mb:.1f}MB total VRAM.")

    def get_allocated_vram(self) -> float:
        if torch.cuda.is_available():
            return torch.cuda.memory_allocated(0) / (1024 * 1024)
        return 0.0

    def get_cached_vram(self) -> float:
        if torch.cuda.is_available():
            return torch.cuda.memory_reserved(0) / (1024 * 1024)
        return 0.0

    def get_free_vram(self) -> float:
        if torch.cuda.is_available():
            return self.total_memory_mb - self.get_allocated_vram()
        return 0.0
