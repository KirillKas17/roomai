import hashlib
import torch
from abc import ABC, abstractmethod
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator
from core.generation.profile_manager import ExecutionProfile
from core.logging.logger import get_logger

logger = get_logger()

class ExecutionFeatures(BaseModel):
    mask_area_ratio: float = Field(default=0.0, description="Ratio of mask white pixels to total image pixels")
    bbox_aspect_ratio: float = Field(default=1.0, description="Aspect ratio (w/h) of mask bounding box")
    is_local_operation: bool = Field(default=False, description="Whether the operation targets a specific localized region")
    object_class: str = Field(default="unknown", description="Semantic class name of target object")

    @field_validator("mask_area_ratio")
    @classmethod
    def validate_mask_area(cls, v: float) -> float:
        if not (0.0 <= v <= 1.0):
            raise ValueError(f"mask_area_ratio must be in range [0.0, 1.0], got {v}")
        return v

    @field_validator("bbox_aspect_ratio")
    @classmethod
    def validate_bbox_aspect(cls, v: float) -> float:
        if v <= 0.0:
            raise ValueError(f"bbox_aspect_ratio must be strictly positive, got {v}")
        return v


class ExecutionIntent(BaseModel):
    region_mode: str = Field(description="One of: 'crop', 'full'")
    target_resolution: int = Field(description="Resolution constraint for model input")
    padding_ratio: float = Field(default=0.4, description="Padding factor for crop extraction")
    mask_policy: str = Field(default="soft", description="Smoothing policy for compositing: 'soft' or 'hard'")
    compute_budget_class: str = Field(default="medium", description="Abstract resource footprint tier: 'low', 'medium', 'high'")
    controlnet_weight: float = Field(default=1.0, description="Conditioning scale for ControlNet (if any)")

    @field_validator("region_mode")
    @classmethod
    def validate_region_mode(cls, v: str) -> str:
        if v not in {"crop", "full"}:
            raise ValueError(f"region_mode must be 'crop' or 'full', got {v}")
        return v

    @field_validator("target_resolution")
    @classmethod
    def validate_resolution(cls, v: int) -> int:
        if not (64 <= v <= 2048):
            raise ValueError(f"target_resolution must be in range [64, 2048], got {v}")
        return v

    @field_validator("padding_ratio")
    @classmethod
    def validate_padding(cls, v: float) -> float:
        if not (0.0 <= v <= 2.0):
            raise ValueError(f"padding_ratio must be in range [0.0, 2.0], got {v}")
        return v

    @field_validator("mask_policy")
    @classmethod
    def validate_mask_policy(cls, v: str) -> str:
        if v not in {"soft", "hard"}:
            raise ValueError(f"mask_policy must be 'soft' or 'hard', got {v}")
        return v

    @field_validator("compute_budget_class")
    @classmethod
    def validate_compute_budget(cls, v: str) -> str:
        if v not in {"low", "medium", "high"}:
            raise ValueError(f"compute_budget_class must be 'low', 'medium', or 'high', got {v}")
        return v


class BaseExecutionStrategy(ABC):
    @abstractmethod
    def evaluate_score(self, features: ExecutionFeatures, profile: ExecutionProfile) -> float:
        """
        Evaluates strategy applicability score (0.0 to 1.0) under given features and constraints.
        """
        pass

    @abstractmethod
    def build_intent(self, features: ExecutionFeatures, profile: ExecutionProfile) -> ExecutionIntent:
        """
        Builds the deterministic execution intent DTO under the strategy.
        """
        pass


class CropInpaintStrategy(BaseExecutionStrategy):
    def evaluate_score(self, features: ExecutionFeatures, profile: ExecutionProfile) -> float:
        # Crop inpaint is highly applicable for small, localized target modifications
        if features.is_local_operation and features.mask_area_ratio > 0.0 and features.mask_area_ratio < 0.6:
            return 0.9
        return 0.1

    def build_intent(self, features: ExecutionFeatures, profile: ExecutionProfile) -> ExecutionIntent:
        # Standardize target crop resolution based on profile limits
        res = 512
        if profile.max_resolution_limit < 512:
            res = profile.max_resolution_limit

        return ExecutionIntent(
            region_mode="crop",
            target_resolution=res,
            padding_ratio=0.4,
            mask_policy="soft",
            compute_budget_class="low" if profile.force_sequential_offloading else "medium",
            controlnet_weight=0.6 if features.is_local_operation else 1.0
        )


class FullFrameStrategy(BaseExecutionStrategy):
    def evaluate_score(self, features: ExecutionFeatures, profile: ExecutionProfile) -> float:
        # Default fallback strategy
        if not features.is_local_operation or features.mask_area_ratio >= 0.6 or features.mask_area_ratio == 0.0:
            return 1.0
        return 0.5

    def build_intent(self, features: ExecutionFeatures, profile: ExecutionProfile) -> ExecutionIntent:
        return ExecutionIntent(
            region_mode="full",
            target_resolution=profile.max_resolution_limit,
            padding_ratio=0.0,
            mask_policy="soft" if features.is_local_operation else "hard",
            compute_budget_class="high" if profile.max_resolution_limit >= 1024 else "medium",
            controlnet_weight=0.8 if features.is_local_operation else 1.0
        )


class ExecutionPlanner:
    _instance: Optional['ExecutionPlanner'] = None

    def __init__(self):
        # Register abstract execution strategies (Max 3-5 total, no nesting rules)
        self._strategies: List[BaseExecutionStrategy] = [
            CropInpaintStrategy(),
            FullFrameStrategy()
        ]
        logger.info(f"[ExecutionPlanner] Initialized with {len(self._strategies)} execution strategies.")

    @classmethod
    def get_instance(cls) -> 'ExecutionPlanner':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def plan(self, features: ExecutionFeatures, profile: ExecutionProfile, session_id: Optional[str] = None) -> ExecutionIntent:
        """
        Selects the best execution strategy based on features score and returns the intent.
        """
        best_strategy: Optional[BaseExecutionStrategy] = None
        best_score = -1.0

        for strategy in self._strategies:
            score = strategy.evaluate_score(features, profile)
            if score > best_score:
                best_score = score
                best_strategy = strategy

        if not best_strategy:
            best_strategy = self._strategies[1] # fallback to FullFrame

        intent = best_strategy.build_intent(features, profile)

        # Calculate stable ExecutionIntent Hash
        intent_json = intent.model_dump_json()
        intent_hash = hashlib.sha256(intent_json.encode()).hexdigest()[:8]

        # Estimate Peak VRAM (for observability)
        vram_est = "N/A"
        if torch.cuda.is_available():
            if intent.region_mode == "crop":
                vram_est = f"~{min(3.5, profile.max_vram_limit_mb / 1024.0):.1f} GB"
            else:
                res_factor = (intent.target_resolution / 512.0) ** 2
                base_gb = 5.5 if profile.model_tier == "high" else 4.0
                vram_est = f"~{min(profile.max_vram_limit_mb / 1024.0, base_gb * res_factor):.1f} GB"

        session_str = f" [Session: {session_id}]" if session_id else ""
        logger.info(
            f"[ExecutionPlanner]{session_str} Generated Intent Hash: {intent_hash} | "
            f"Selected Strategy: '{best_strategy.__class__.__name__}' (score: {best_score:.2f}) | "
            f"Decision Reason: region_mode={intent.region_mode} (local={features.is_local_operation}, "
            f"mask_ratio={features.mask_area_ratio:.2f}) | "
            f"VRAM Peak Estimate: {vram_est} (Limit: {profile.max_vram_limit_mb/1024.0:.1f} GB)"
        )
        return intent
