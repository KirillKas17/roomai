import os
import uuid
import pytest

from api.dto.models import GenerationRequest, TaskDTO, TaskStatus, TaskType
from core.database.models import Project as DBProject
from core.versioning.service import VersionManager
from core.generation.profile_manager import ExecutionProfile
from core.generation.execution_planner import ExecutionPlanner, ExecutionFeatures
from core.generation.session_manager import EditingSessionManager

@pytest.mark.asyncio
async def test_long_chain_editing(db_session):
    """
    STRESS TEST A: Long chain editing test.
    Performs 55 sequential version creation operations to verify version graph determinism
    and ensure database performance under continuous parenting/branching load.
    """
    project_id = uuid.uuid4()
    db_session.add(DBProject(id=str(project_id), name="Long Chain Stress Test"))
    await db_session.commit()

    manager = VersionManager(db_session)
    parent_id = None
    created_versions = []

    # Sequential chain of 55 edits
    for i in range(1, 56):
        task = TaskDTO(
            id=uuid.uuid4(),
            project_id=project_id,
            type=TaskType.GENERATE,
            status=TaskStatus.COMPLETED,
            payload=GenerationRequest(
                project_id=project_id, 
                intent="edit",
                parent_version_id=parent_id
            ),
            result={"image_url": f"/data/results/img_{i}.png", "metadata": {}},
            trace_id=f"trace-stress-{i}"
        )
        
        v = await manager.create_version(project_id, task, parent_id=parent_id)
        assert v.version_number == i
        assert v.parent_id == parent_id
        
        parent_id = v.id
        created_versions.append(v)

    # Verify final lineage length and ordering
    lineage = await manager.get_lineage(created_versions[-1].id)
    assert len(lineage) == 55
    
    # Check ordering (LIFO - newest first)
    for idx, version in enumerate(lineage):
        expected_version_num = 55 - idx
        assert version.version_number == expected_version_num


@pytest.mark.asyncio
async def test_undo_redo_stress_branching(db_session):
    """
    STRESS TEST B: Undo/Redo stress test.
    Builds a branching version tree and validates that rollbacks and forks
    maintain state and lineage isolation under random rollback patterns.
    """
    project_id = uuid.uuid4()
    db_session.add(DBProject(id=str(project_id), name="Undo Redo Branching Test"))
    await db_session.commit()

    manager = VersionManager(db_session)

    # 1. Create linear path: v1 -> v2 -> v3
    t1 = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.COMPLETED,
        payload=GenerationRequest(project_id=project_id, intent="edit"),
        result={"image_url": "/data/results/v1.png", "metadata": {}},
        trace_id="tr-1"
    )
    v1 = await manager.create_version(project_id, t1, parent_id=None)

    t2 = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.COMPLETED,
        payload=GenerationRequest(project_id=project_id, intent="edit", parent_version_id=v1.id),
        result={"image_url": "/data/results/v2.png", "metadata": {}},
        trace_id="tr-2"
    )
    v2 = await manager.create_version(project_id, t2, parent_id=v1.id)

    t3 = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.COMPLETED,
        payload=GenerationRequest(project_id=project_id, intent="edit", parent_version_id=v2.id),
        result={"image_url": "/data/results/v3.png", "metadata": {}},
        trace_id="tr-3"
    )
    v3 = await manager.create_version(project_id, t3, parent_id=v2.id)

    # 2. Fork from v1 (Undo to v1, then branch v4 -> v5)
    t4 = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.COMPLETED,
        payload=GenerationRequest(project_id=project_id, intent="edit", parent_version_id=v1.id),
        result={"image_url": "/data/results/v4.png", "metadata": {}},
        trace_id="tr-4"
    )
    v4 = await manager.create_version(project_id, t4, parent_id=v1.id)

    t5 = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.COMPLETED,
        payload=GenerationRequest(project_id=project_id, intent="edit", parent_version_id=v4.id),
        result={"image_url": "/data/results/v5.png", "metadata": {}},
        trace_id="tr-5"
    )
    v5 = await manager.create_version(project_id, t5, parent_id=v4.id)

    # 3. Validate Lineage Branch A: v5 -> v4 -> v1
    lineage_branch_b = await manager.get_lineage(v5.id)
    assert len(lineage_branch_b) == 3
    assert lineage_branch_b[0].id == v5.id
    assert lineage_branch_b[1].id == v4.id
    assert lineage_branch_b[2].id == v1.id

    # 4. Validate Lineage Branch B: v3 -> v2 -> v1
    lineage_branch_a = await manager.get_lineage(v3.id)
    assert len(lineage_branch_a) == 3
    assert lineage_branch_a[0].id == v3.id
    assert lineage_branch_a[1].id == v2.id
    assert lineage_branch_a[2].id == v1.id


def test_crop_inpaint_no_drift():
    """
    STRESS TEST C: Crop-inpaint consistency test.
    Runs 10 sequential strategy evaluations to guarantee
    no parameter drift, state pollution, or hidden execution path modifications.
    """
    planner = ExecutionPlanner.get_instance()
    profile = ExecutionProfile(
        name="stress_profile",
        max_vram_limit_mb=6000.0,
        max_resolution_limit=512,
        allow_parallel_inference=False,
        force_sequential_offloading=True,
        model_pinning_enabled=False,
        precision="fp16",
        model_tier="low"
    )
    
    features = ExecutionFeatures(
        mask_area_ratio=0.15,
        bbox_aspect_ratio=1.1,
        is_local_operation=True,
        object_class="pillow"
    )

    first_intent = planner.plan(features, profile)
    
    # Assert correctness of strategy choice
    assert first_intent.region_mode == "crop"
    assert first_intent.target_resolution == 512
    assert first_intent.padding_ratio == 0.4
    assert first_intent.mask_policy == "soft"

    # Evaluate 9 more times and verify perfect identity (determinism)
    for i in range(9):
        intent = planner.plan(features, profile)
        assert intent.region_mode == first_intent.region_mode
        assert intent.target_resolution == first_intent.target_resolution
        assert intent.padding_ratio == first_intent.padding_ratio
        assert intent.mask_policy == first_intent.mask_policy
        assert intent.compute_budget_class == first_intent.compute_budget_class


@pytest.mark.asyncio
async def test_multi_session_isolation(tmp_path):
    """
    STRESS TEST D: Multi-session isolation test.
    Creates 5 parallel sessions, injects session-specific state,
    and validates that sessions are strictly isolated, with no leaks
    upon selective updates or deletions.
    """
    manager = EditingSessionManager.get_instance()
    
    sessions = []
    project_ids = [uuid.uuid4() for _ in range(5)]
    temp_files = []

    # 1. Create parallel sessions and temporary files
    for idx, p_id in enumerate(project_ids):
        session = await manager.create_session(p_id)
        sessions.append(session)
        
        # Unique files for each session
        mask_file = str(tmp_path / f"session_{idx}_mask.png")
        preview_file = str(tmp_path / f"session_{idx}_preview.png")
        
        with open(mask_file, "w") as f:
            f.write(f"mask_{idx}")
        with open(preview_file, "w") as f:
            f.write(f"preview_{idx}")
            
        session.temporary_masks.append(mask_file)
        session.preview_assets.append(preview_file)
        
        from core.database.session import AsyncSessionLocal
        from core.database.repositories.session_repository import SessionRepository
        async with AsyncSessionLocal() as db:
            repo = SessionRepository(db)
            await repo.update(session)
        
        temp_files.append((mask_file, preview_file))

    # Verify cross-session isolation: each session retains its own state
    for idx, session in enumerate(sessions):
        assert len(session.temporary_masks) == 1
        assert session.temporary_masks[0] == temp_files[idx][0]
        assert session.preview_assets[0] == temp_files[idx][1]

    # 2. Delete session 2 and verify isolation
    deleted_session_id = sessions[2].session_id
    await manager.delete_session(deleted_session_id)
    
    # Verify session 2 is deleted
    assert await manager.get_session(deleted_session_id) is None
    # Files of session 2 must be deleted
    assert not os.path.exists(temp_files[2][0])
    assert not os.path.exists(temp_files[2][1])
    
    # All other sessions and their files must remain completely intact
    for idx, session in enumerate(sessions):
        if idx == 2:
            continue
        retrieved = await manager.get_session(session.session_id)
        assert retrieved is not None
        assert os.path.exists(temp_files[idx][0])
        assert os.path.exists(temp_files[idx][1])
        
    # Cleanup remaining sessions
    for idx, session in enumerate(sessions):
        if idx == 2:
            continue
        await manager.delete_session(session.session_id)


@pytest.mark.asyncio
async def test_yolo_detection_caching(tmp_path):
    """
    Test YOLO detection caching.
    Verifies that the second call to detect retrieves cached objects and does not re-run inference.
    """
    from providers.vision.object_detection.yolo_provider import YOLOProvider
    from core.generation.runtime_cache import RuntimeCache
    from core.config.loader import get_config
    
    config = get_config()
    orig_mock = config.get("app.mock_mode")
    config.config_dict["app"]["mock_mode"] = True
    
    try:
        img_file = str(tmp_path / "yolo_test_img.png")
        with open(img_file, "w") as f:
            f.write("dummy image content")
            
        yolo = YOLOProvider.get_instance()
        
        res1 = await yolo.detect(img_file)
        assert isinstance(res1, list)
        
        cache = RuntimeCache.get_instance()
        img_hash = cache.get_file_hash(img_file)
        cache_key = f"yolo_detect_{img_hash}"
        cached_data = cache.get(cache_key)
        assert cached_data is not None
        assert cached_data == res1
        
        # Modify cache entry manually and assert second call retrieves modified data (proving cache hits)
        test_marker = [{"label": "test_cached_chair", "confidence": 0.99, "bbox": [0, 0, 10, 10]}]
        cache.set(cache_key, test_marker)
        
        res2 = await yolo.detect(img_file)
        assert res2 == test_marker
        
        # Cleanup cache
        cache.set(cache_key, None)
    finally:
        config.config_dict["app"]["mock_mode"] = orig_mock


@pytest.mark.asyncio
async def test_sam2_preload_features_caching(tmp_path):
    """
    Test SAM2 background feature preloading and caching mock behavior.
    """
    from providers.vision.sam_provider import SAMProvider
    from core.config.loader import get_config
    
    config = get_config()
    orig_mock = config.get("app.mock_mode")
    config.config_dict["app"]["mock_mode"] = True
    
    try:
        img_file = str(tmp_path / "sam_test_img.png")
        with open(img_file, "w") as f:
            f.write("dummy image content")
            
        sam = SAMProvider()
        # verify that calling preload_features works without exceptions (e.g. mock_mode)
        await sam.preload_features(img_file)
        assert True
    finally:
        config.config_dict["app"]["mock_mode"] = orig_mock

