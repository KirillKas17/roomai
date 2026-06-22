import os
import pytest
import time

from api.dto.models import PipelineStage
from core.storage.asset_storage_adapter import LocalFilesystemAssetStorage
from core.storage.asset_manager import AssetManager
from providers.provider_runtime import WrappedRuntimeProvider
from providers.provider_registry import RuntimeProviderRegistry
from core.generation.vram_orchestrator import VRAMOrchestrator
from core.pipeline.runtime_job_graph import RuntimeJobGraph, JobNodeStatus
from core.storage.artifact_lifecycle import BackgroundArtifactSystem


# 1. ASSET LAYER TESTS

@pytest.mark.asyncio
async def test_asset_persistence(tmp_path):
    """Test LocalFilesystemAssetStorage save, load, exists, delete methods."""
    storage = LocalFilesystemAssetStorage(tmp_path)
    
    key = "asset://project/123/masks/test_mask.png"
    content = b"fake-png-data"
    
    # Save
    saved_key = await storage.save_asset(key, content)
    assert saved_key == key
    
    # Exists
    exists = await storage.asset_exists(key)
    assert exists is True
    
    # Load
    loaded_stream = await storage.load_asset(key)
    loaded_bytes = loaded_stream.read()
    assert loaded_bytes == content
    loaded_stream.close()
    
    # Delete
    await storage.delete_asset(key)
    exists_after = await storage.asset_exists(key)
    assert exists_after is False


@pytest.mark.asyncio
async def test_replay_loading(tmp_path):
    """Test integration with AssetManager using the new storage adapter."""
    # Temporarily override AssetManager storage root and adapter
    manager = AssetManager.get_instance()
    old_root = manager.storage_root
    old_adapter = manager.storage_adapter
    
    manager.storage_root = tmp_path
    manager.storage_adapter = LocalFilesystemAssetStorage(tmp_path)
    
    try:
        uri = manager.create_uri("proj_abc", "inpaint", "png")
        data = b"inpaint-image-bytes"
        
        # Save async
        await manager.save_bytes_async(uri, data)
        
        # Exists and Load
        assert await manager.asset_exists(uri) is True
        stream = await manager.get_asset(uri)
        assert stream.read() == data
        stream.close()
        
        # Public URL conversion
        pub_url = manager.get_public_url(uri)
        assert "/data/projects/proj_abc/inpaint" in pub_url
        
    finally:
        manager.storage_root = old_root
        manager.storage_adapter = old_adapter


# 2. PROVIDER ISOLATION TESTS

class MockRawProvider:
    def __init__(self):
        self.loaded = False
        self.unloaded = False
        self.warmed = False

    def load(self):
        self.loaded = True

    def unload(self):
        self.unloaded = True

    def infer(self, prompt: str):
        return f"generated:{prompt}"

    def warmup(self):
        self.warmed = True


@pytest.mark.asyncio
async def test_provider_registration_and_lifecycle():
    """Test wrapping raw ML providers and registry actions."""
    registry = RuntimeProviderRegistry.get_instance()
    raw = MockRawProvider()
    
    registry.register("mock-sdxl", raw)
    
    assert "mock-sdxl" in registry.list_providers()
    
    provider = registry.get("mock-sdxl")
    assert isinstance(provider, WrappedRuntimeProvider)
    
    # Test lifecycle delegation
    await provider.load()
    assert raw.loaded is True
    
    await provider.warmup()
    assert raw.warmed is True
    
    res = await provider.infer(prompt="a sofa")
    assert res == "generated:a sofa"
    
    await provider.unload()
    assert raw.unloaded is True


@pytest.mark.asyncio
async def test_provider_crash_recovery():
    """Test WrappedRuntimeProvider behavior during inference failure."""
    class FailingRawProvider:
        def infer(self):
            raise RuntimeError("CUDA out of memory")
            
    provider = WrappedRuntimeProvider("fail-model", FailingRawProvider())
    
    with pytest.raises(RuntimeError) as exc_info:
        await provider.infer()
    assert "CUDA out of memory" in str(exc_info.value)


# 3. VRAM ORCHESTRATOR TESTS

@pytest.mark.asyncio
async def test_proactive_eviction():
    """Test VRAMOrchestrator tracks residency and unloads other providers proactively."""
    orchestrator = VRAMOrchestrator.get_instance()
    registry = RuntimeProviderRegistry.get_instance()
    
    # Register mock providers
    sd_raw = MockRawProvider()
    ic_raw = MockRawProvider()
    registry.register("sd", sd_raw)
    registry.register("ic-light", ic_raw)
    
    # Track as loaded
    orchestrator.track_residency("ic-light", "loaded")
    orchestrator.track_residency("yolo", "loaded")
    
    # Request space for 'sd' (projected to need 2500MB)
    # If orchestrator limit is exceeded, it should proactively unload 'ic-light'
    orchestrator.max_vram_mb = 3000.0  # Set limit low
    
    # Set simulated allocated memory high to trigger eviction
    # Since we cannot easily force PyTorch's actual VRAM in CPU-only test,
    # the orchestrator checks: allocated + projected > max_vram_mb.
    # We mock 'calculate_pressure_scores' to simulate high allocation.
    old_calc = orchestrator.calculate_pressure_scores
    orchestrator.calculate_pressure_scores = lambda: {
        "allocated_mb": 2000.0,
        "reserved_mb": 2200.0,
        "fragmentation_score": 1.1,
        "residency_score": 1200.0
    }
    
    try:
        adaptation = await orchestrator.prepare_for_inference("sd")
        
        # 'ic-light' should be offloaded
        assert orchestrator.residency["ic-light"] == "offloaded"
        # yolo should NOT be offloaded because it's yolo
        assert orchestrator.residency["yolo"] == "loaded"
        
    finally:
        orchestrator.calculate_pressure_scores = old_calc


# 4. RUNTIME GRAPH TESTS

def test_runtime_job_graph_flow():
    """Test job graph node readiness, checkpoints, and restoration."""
    graph = RuntimeJobGraph("task-123")
    
    graph.add_node("preprocess", PipelineStage.PREPROCESS)
    graph.add_node("prompt_parse", PipelineStage.PROMPT_PARSE, ["preprocess"])
    graph.add_node("mask_prepare", PipelineStage.MASK_PREPARE, ["prompt_parse"])
    
    # 1. Preprocess is ready first (no deps)
    ready = graph.get_ready_nodes()
    assert len(ready) == 1
    assert ready[0].node_id == "preprocess"
    
    # 2. Mark completed
    graph.mark_completed("preprocess")
    ready_2 = graph.get_ready_nodes()
    assert len(ready_2) == 1
    assert ready_2[0].node_id == "prompt_parse"
    
    # 3. Checkpoint restoration
    # Setting checkpoint "PREPROCESS_COMPLETE" should mark preprocess and prompt_parse as completed
    graph.restore_from_checkpoint("PREPROCESS_COMPLETE")
    assert graph.nodes["preprocess"].status == JobNodeStatus.COMPLETED
    assert graph.nodes["prompt_parse"].status == JobNodeStatus.COMPLETED
    
    # Now mask_prepare should be ready
    ready_3 = graph.get_ready_nodes()
    assert len(ready_3) == 1
    assert ready_3[0].node_id == "mask_prepare"


def test_node_retry_limit():
    graph = RuntimeJobGraph("task-retry")
    graph.add_node("generation", PipelineStage.GENERATION, max_retries=2)
    
    # Fail 1
    can_retry = graph.mark_failed("generation", "VRAM OOM")
    assert can_retry is True
    assert graph.nodes["generation"].retries == 1
    
    # Fail 2 (reaches max_retries = 2)
    can_retry_2 = graph.mark_failed("generation", "VRAM OOM")
    assert can_retry_2 is False
    assert graph.is_failed() is True


# 5. ARTIFACT LIFECYCLE TESTS

@pytest.mark.asyncio
async def test_ttl_cleanup(tmp_path):
    """Test BackgroundArtifactSystem TTL policies delete files older than max age."""
    lifecycle = BackgroundArtifactSystem(storage_root=str(tmp_path))
    
    # Create test directories
    lifecycle.masks_dir.mkdir(parents=True, exist_ok=True)
    
    # Create one stale file and one fresh file
    stale_file = lifecycle.masks_dir / "mask_old.png"
    fresh_file = lifecycle.masks_dir / "mask_new.png"
    
    stale_file.write_bytes(b"stale")
    fresh_file.write_bytes(b"fresh")
    
    # Modify mtime of old file to 2 hours ago
    two_hours_ago = time.time() - 7200
    os.utime(stale_file, (two_hours_ago, two_hours_ago))
    
    # Enforce TTL (1 hour = 3600 seconds)
    deleted = await lifecycle.enforce_ttl(max_age_seconds=3600)
    assert deleted == 1
    assert stale_file.exists() is False
    assert fresh_file.exists() is True


@pytest.mark.asyncio
async def test_lru_cleanup(tmp_path):
    """Test LRU deletes oldest files when space limit is exceeded."""
    lifecycle = BackgroundArtifactSystem(storage_root=str(tmp_path))
    lifecycle.masks_dir.mkdir(parents=True, exist_ok=True)
    
    # Create two files (0.6MB each, total 1.2MB)
    file_old = lifecycle.masks_dir / "old_lru.png"
    file_new = lifecycle.masks_dir / "new_lru.png"
    
    # Write 0.6MB of data to each
    data = b"0" * int(0.6 * 1024 * 1024)
    file_old.write_bytes(data)
    file_new.write_bytes(data)
    
    # Modify access times
    now = time.time()
    os.utime(file_old, (now - 600, now - 600))
    os.utime(file_new, (now, now))
    
    # Limit size to 1MB (should evict file_old)
    deleted = await lifecycle.enforce_lru(max_size_mb=1.0)
    assert deleted == 1
    assert file_old.exists() is False
    assert file_new.exists() is True


@pytest.mark.asyncio
async def test_branch_artifact_deletion(tmp_path):
    """Test clean_unused_dag_branches deletes files that contain inactive revision IDs."""
    lifecycle = BackgroundArtifactSystem(storage_root=str(tmp_path))
    lifecycle.masks_dir.mkdir(parents=True, exist_ok=True)
    
    # Create files for different revisions
    active_file = lifecycle.masks_dir / "mask_rev_5_abc.png"
    inactive_file = lifecycle.masks_dir / "mask_rev_3_xyz.png"
    
    active_file.write_bytes(b"active")
    inactive_file.write_bytes(b"inactive")
    
    # Revision 5 is active, 3 is not
    deleted = await lifecycle.clean_unused_dag_branches(["5"])
    assert deleted == 1
    assert active_file.exists() is True
    assert inactive_file.exists() is False
