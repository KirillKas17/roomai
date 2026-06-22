from typing import Optional, Dict
from pydantic import BaseModel, Field
from core.config.loader import get_config
from core.logging.logger import get_logger

logger = get_logger()

class ExecutionProfile(BaseModel):
    name: str
    max_vram_limit_mb: float = Field(description="Max VRAM allocated for inference before warnings/eviction")
    max_resolution_limit: int = Field(description="Upper bound of resolution allowed by hardware constraints")
    allow_parallel_inference: bool = Field(default=False, description="Whether parallel neural execution is permitted")
    force_sequential_offloading: bool = Field(default=True, description="Evict models from GPU aggressively")
    model_pinning_enabled: bool = Field(default=False, description="Keep models resident in GPU VRAM")
    precision: str = Field(default="auto", description="Execution precision: 'fp16', 'bf16', 'fp32', or 'auto'")
    model_tier: str = Field(default="auto", description="Model capabilities tier: 'low', 'mid', 'high', or 'auto'")


# Predefined constraint systems for target environments
PREDEFINED_PROFILES: Dict[str, ExecutionProfile] = {
    "local_dev": ExecutionProfile(
        name="local_dev",
        max_vram_limit_mb=6000.0,
        max_resolution_limit=512,
        allow_parallel_inference=False,
        force_sequential_offloading=True,
        model_pinning_enabled=False,
        precision="fp16",
        model_tier="low"
    ),
    "cloud_gpu": ExecutionProfile(
        name="cloud_gpu",
        max_vram_limit_mb=24000.0,
        max_resolution_limit=1024,
        allow_parallel_inference=True,
        force_sequential_offloading=False,
        model_pinning_enabled=True,
        precision="bf16",
        model_tier="high"
    ),
    "balanced": ExecutionProfile(
        name="balanced",
        max_vram_limit_mb=12000.0,
        max_resolution_limit=768,
        allow_parallel_inference=False,
        force_sequential_offloading=True,
        model_pinning_enabled=False,
        precision="fp16",
        model_tier="mid"
    )
}


class ExecutionProfileManager:
    _instance: Optional['ExecutionProfileManager'] = None

    def __init__(self):
        self.config = get_config()
        self._profiles = {**PREDEFINED_PROFILES}
        # Detect active profile from config
        default_profile_name = self.config.get("generation.execution_profile", "local_dev")
        self._active_profile_name = default_profile_name
        logger.info(f"[ProfileManager] Initialized with active execution profile: '{self._active_profile_name}'")

    @classmethod
    def get_instance(cls) -> 'ExecutionProfileManager':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def get_active_profile(self) -> ExecutionProfile:
        profile = self._profiles.get(self._active_profile_name)
        if not profile:
            logger.warning(f"[ProfileManager] Profile '{self._active_profile_name}' not found. Falling back to 'local_dev'.")
            return self._profiles["local_dev"]
        return profile

    def set_active_profile(self, name: str):
        if name not in self._profiles:
            raise ValueError(f"Unknown execution profile: {name}")
        self._active_profile_name = name
        logger.info(f"[ProfileManager] Active execution profile dynamically switched to: '{name}'")
