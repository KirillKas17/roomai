import pytest
import torch
from core.generation.profile_manager import ExecutionProfileManager, ExecutionProfile
from core.generation.execution_planner import ExecutionPlanner, ExecutionFeatures

def test_profile_manager_lifecycle():
    manager = ExecutionProfileManager.get_instance()
    
    # Save the original active profile to restore it later
    original_profile = manager._active_profile_name
    
    try:
        # Check default profile (typically "local_dev" in testing if config is not modified,
        # or whichever is set. We can test active profiles directly.)
        active_profile = manager.get_active_profile()
        assert isinstance(active_profile, ExecutionProfile)
        
        # Test switching to predefined profiles
        manager.set_active_profile("cloud_gpu")
        profile = manager.get_active_profile()
        assert profile.name == "cloud_gpu"
        assert profile.max_vram_limit_mb == 24000.0
        assert profile.max_resolution_limit == 1024
        assert profile.allow_parallel_inference is True
        assert profile.force_sequential_offloading is False
        assert profile.model_pinning_enabled is True
        assert profile.precision == "bf16"
        assert profile.model_tier == "high"
        
        manager.set_active_profile("balanced")
        profile = manager.get_active_profile()
        assert profile.name == "balanced"
        assert profile.max_vram_limit_mb == 12000.0
        assert profile.max_resolution_limit == 768
        assert profile.allow_parallel_inference is False
        assert profile.force_sequential_offloading is True
        assert profile.model_pinning_enabled is False
        assert profile.precision == "fp16"
        assert profile.model_tier == "mid"
        
        manager.set_active_profile("local_dev")
        profile = manager.get_active_profile()
        assert profile.name == "local_dev"
        assert profile.max_vram_limit_mb == 6000.0
        assert profile.max_resolution_limit == 512
        assert profile.allow_parallel_inference is False
        assert profile.force_sequential_offloading is True
        assert profile.model_pinning_enabled is False
        assert profile.precision == "fp16"
        assert profile.model_tier == "low"
        
        # Test unknown profile exception
        with pytest.raises(ValueError, match="Unknown execution profile: unknown_profile_abc"):
            manager.set_active_profile("unknown_profile_abc")
            
    finally:
        # Restore the original profile
        manager.set_active_profile(original_profile)


@pytest.mark.asyncio
async def test_lifecycle_manager_respects_profile_precision_and_tier():
    from core.generation.lifecycle_manager import ModelLifecycleManager
    manager = ExecutionProfileManager.get_instance()
    original_profile = manager._active_profile_name
    
    try:
        lm = ModelLifecycleManager.get_instance()
        
        # Test cloud_gpu -> high tier
        manager.set_active_profile("cloud_gpu")
        assert lm.get_model_tier() == "high"
        
        # Test local_dev -> low tier
        manager.set_active_profile("local_dev")
        assert lm.get_model_tier() == "low"
        
        # Test custom profile with fp32 and mid tier
        custom_profile = ExecutionProfile(
            name="custom_test_hw",
            max_vram_limit_mb=1000.0,
            max_resolution_limit=256,
            precision="fp32",
            model_tier="mid"
        )
        manager._profiles["custom_test_hw"] = custom_profile
        manager.set_active_profile("custom_test_hw")
        
        assert lm.get_model_tier() == "mid"
        assert lm.get_precision() == torch.float32
        
    finally:
        manager.set_active_profile(original_profile)
        if "custom_test_hw" in manager._profiles:
            del manager._profiles["custom_test_hw"]


def test_strategy_selection_crop_inpaint():
    planner = ExecutionPlanner.get_instance()
    
    # Local operation, small mask ratio -> should trigger CropInpaintStrategy
    features = ExecutionFeatures(
        mask_area_ratio=0.2,
        bbox_aspect_ratio=1.0,
        is_local_operation=True,
        object_class="chair"
    )
    
    profile = ExecutionProfile(
        name="test_profile",
        max_vram_limit_mb=6000.0,
        max_resolution_limit=512,
        allow_parallel_inference=False,
        force_sequential_offloading=True,
        model_pinning_enabled=False
    )
    
    intent = planner.plan(features, profile)
    
    assert intent.region_mode == "crop"
    assert intent.target_resolution == 512
    assert intent.padding_ratio == 0.4
    assert intent.mask_policy == "soft"
    assert intent.compute_budget_class == "low"  # force_sequential_offloading is True


def test_strategy_selection_full_frame():
    planner = ExecutionPlanner.get_instance()
    
    profile = ExecutionProfile(
        name="test_profile",
        max_vram_limit_mb=6000.0,
        max_resolution_limit=512,
        allow_parallel_inference=False,
        force_sequential_offloading=True,
        model_pinning_enabled=False
    )
    
    # Global operation -> should trigger FullFrameStrategy
    features_global = ExecutionFeatures(
        mask_area_ratio=0.0,
        bbox_aspect_ratio=1.0,
        is_local_operation=False,
        object_class="room"
    )
    intent_global = planner.plan(features_global, profile)
    assert intent_global.region_mode == "full"
    assert intent_global.target_resolution == 512
    assert intent_global.mask_policy == "hard"
    
    # Local operation but too large mask -> should trigger FullFrameStrategy
    features_large = ExecutionFeatures(
        mask_area_ratio=0.7,
        bbox_aspect_ratio=1.2,
        is_local_operation=True,
        object_class="wall"
    )
    intent_large = planner.plan(features_large, profile)
    assert intent_large.region_mode == "full"
    assert intent_large.target_resolution == 512
    assert intent_large.mask_policy == "soft"  # is_local_operation is True, so soft mask policy is preferred


def test_intent_resolution_constraints():
    planner = ExecutionPlanner.get_instance()
    
    features = ExecutionFeatures(
        mask_area_ratio=0.2,
        bbox_aspect_ratio=1.0,
        is_local_operation=True,
        object_class="chair"
    )
    
    # Profile with very small resolution limit
    restricted_profile = ExecutionProfile(
        name="restricted",
        max_vram_limit_mb=4000.0,
        max_resolution_limit=256,
        allow_parallel_inference=False,
        force_sequential_offloading=True,
        model_pinning_enabled=False
    )
    
    intent_restricted = planner.plan(features, restricted_profile)
    assert intent_restricted.region_mode == "crop"
    assert intent_restricted.target_resolution == 256  # constrained by max_resolution_limit
    
    # Profile with high resolution limit
    high_end_profile = ExecutionProfile(
        name="high_end",
        max_vram_limit_mb=24000.0,
        max_resolution_limit=1024,
        allow_parallel_inference=True,
        force_sequential_offloading=False,
        model_pinning_enabled=True
    )
    
    intent_high = planner.plan(features, high_end_profile)
    assert intent_high.region_mode == "crop"
    assert intent_high.target_resolution == 512  # Crop inpaint default remains 512
    assert intent_high.compute_budget_class == "medium"  # force_sequential_offloading is False
    
    # Global/Full frame intent with high resolution limit
    features_global = ExecutionFeatures(
        mask_area_ratio=0.0,
        bbox_aspect_ratio=1.0,
        is_local_operation=False,
        object_class="room"
    )
    intent_global_high = planner.plan(features_global, high_end_profile)
    assert intent_global_high.region_mode == "full"
    assert intent_global_high.target_resolution == 1024  # Uses max_resolution_limit
    assert intent_global_high.compute_budget_class == "high"  # target_res >= 1024
