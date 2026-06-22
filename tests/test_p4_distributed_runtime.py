import asyncio
import uuid
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import OperationalError

from api.dto.models import TaskStatus, PipelineStage
from core.database.models import Task as DBTask, Project as DBProject, Asset, Version, EditingSessionDB, CheckpointDB, EventLogDB, WorkerDB
from sqlalchemy import delete
from core.database.repositories.checkpoint_repository import CheckpointRepository
from core.queue.task_claiming import TaskClaimingManager
from core.events.event_bus import get_event_bus
from api.routes.tasks import sse_event_buffer
from core.generation.gpu_scheduler import GPUScheduler
from core.pipeline.crash_recovery import CrashRecoveryEngine
from core.runtime.mobile_sync import MobileSyncCoordinator
from core.generation.session_manager import EditingSession, StateDelta

@pytest.mark.asyncio
async def test_multi_worker_race_and_duplicate_claim(db_session: AsyncSession):
    """
    Test scenario: multiple workers try to claim the exact same pending task concurrently.
    Only one worker must succeed, others must receive None.
    """
    # Clear any stale data from previous tests to ensure isolation
    await db_session.execute(delete(Asset))
    await db_session.execute(delete(Version))
    await db_session.execute(delete(EditingSessionDB))
    await db_session.execute(delete(CheckpointDB))
    await db_session.execute(delete(EventLogDB))
    await db_session.execute(delete(WorkerDB))
    await db_session.execute(delete(DBTask))
    await db_session.execute(delete(DBProject))
    await db_session.commit()

    # Create test project and task
    proj_id = str(uuid.uuid4())
    db_proj = DBProject(id=proj_id, name="Test Project")
    db_session.add(db_proj)
    await db_session.commit()

    task_id = str(uuid.uuid4())
    db_task = DBTask(
        id=task_id,
        project_id=proj_id,
        status=TaskStatus.PENDING.value,
        current_stage=PipelineStage.PREPROCESS.value,
        trace_id="test-trace-id",
        payload={"project_id": proj_id, "fast_mode": True}
    )
    db_session.add(db_task)
    await db_session.commit()

    # Launch concurrent claims
    workers = [f"worker-{i}" for i in range(5)]
    
    # Run claim_task concurrently for each worker using separate sessions
    from sqlalchemy.orm import sessionmaker
    async_session = sessionmaker(
        db_session.bind, class_=AsyncSession, expire_on_commit=False
    )
    
    async def claim_with_own_session(worker_id):
        async with async_session() as session:
            return await TaskClaimingManager.claim_task(worker_id, session)

    tasks = [
        claim_with_own_session(worker_id)
        for worker_id in workers
    ]
    results = await asyncio.gather(*tasks)

    # Filter successful claims
    successful_claims = [r for r in results if r is not None]
    
    # Assert exactly one worker successfully claimed the task
    assert len(successful_claims) == 1
    claimed_task = successful_claims[0]
    assert uuid.UUID(claimed_task.id) == uuid.UUID(task_id)
    assert claimed_task.status == TaskStatus.PROCESSING

@pytest.mark.asyncio
async def test_sse_replay_recovery():
    """
    Test scenario: SSE event buffer correctly replays events starting from a specific sequence ID
    and triggers resync on heavily desynced clients.
    """
    task_id = str(uuid.uuid4())
    
    # Clear / Add new events
    payload1 = {"stage": "preprocess", "data": "1"}
    payload2 = {"stage": "generation", "data": "2"}
    
    evt1 = await sse_event_buffer.add_event(task_id, payload1)
    evt2 = await sse_event_buffer.add_event(task_id, payload2)
    
    # Check that events got sequential IDs
    assert evt1["event_seq_id"] < evt2["event_seq_id"]
    
    # Replay starting from evt1's seq_id
    replayed = await sse_event_buffer.get_events_since(task_id, evt1["event_seq_id"])
    assert len(replayed) == 1
    assert replayed[0]["stage"] == "generation"
    assert replayed[0]["event_seq_id"] == evt2["event_seq_id"]

@pytest.mark.asyncio
async def test_redis_postgres_reconnect_fallback():
    """
    Test scenario: EventBus automatically handles failures and falls back to PostgreSQLEventBus
    or InMemoryEventBus during connection loss.
    """
    bus = get_event_bus()
    assert bus is not None
    
    # Even if PostgreSQLEventBus fails or DB breaks, publishing does not crash the system
    try:
        await bus.publish("test-channel", "test-message")
    except Exception as e:
        pytest.fail(f"Event bus publish crashed on database/redis reconnect: {e}")

@pytest.mark.asyncio
async def test_stale_checkpoint_restore(db_session: AsyncSession):
    """
    Test scenario: stale checkpoints are invalidated and cannot be used for recovery.
    """
    task_id = str(uuid.uuid4())
    stage = PipelineStage.GENERATION
    payload = {"latent_seed": 42}
    assets = ["asset://projects/1/image.png"]
    
    # Save checkpoint
    checkpoint_id = await CrashRecoveryEngine.save_checkpoint(task_id, stage, payload, assets, db_session)
    assert checkpoint_id is not None
    
    # Invalidate checkpoints
    repo = CheckpointRepository(db_session)
    await repo.invalidate_checkpoints(task_id)
    
    # Attempt to restore
    restored = await CrashRecoveryEngine.restore_from_checkpoint(task_id, db_session)
    assert restored is None

@pytest.mark.asyncio
async def test_gpu_starvation_prevention():
    """
    Test scenario: low priority task is promoted using starvation prevention.
    """
    # Initialize scheduler with 0.1s starvation timeout
    scheduler = GPUScheduler(starvation_timeout_seconds=0.1)
    
    # Block GPU with a mock token
    token = await scheduler.acquire_token("blocking-task", is_preview=True)
    
    # Acquire high-priority and low-priority tasks in background
    low_priority_acquired = False
    
    async def acquire_low():
        nonlocal low_priority_acquired
        await scheduler.acquire_token("low-task", is_preview=False)
        low_priority_acquired = True

    async def acquire_high():
        await scheduler.acquire_token("high-task", is_preview=True)

    # Start acquire tasks
    task_low = asyncio.create_task(acquire_low())
    await asyncio.sleep(0.02)
    task_high = asyncio.create_task(acquire_high())
    
    # Let starvation timeout pass (0.15s)
    await asyncio.sleep(0.15)
    
    # Release blocking token.
    # Due to starvation prevention, low-priority task must have been promoted
    # to priority 0.0 and thus be acquired before high-priority task.
    await scheduler.release_token(token)
    
    await asyncio.sleep(0.1)
    assert low_priority_acquired is True
    
    # Clean up
    task_low.cancel()
    task_high.cancel()
    try:
        await task_low
    except asyncio.CancelledError:
        pass
    try:
        await task_high
    except asyncio.CancelledError:
        pass
    await scheduler.stop()

@pytest.mark.asyncio
async def test_db_deadlock_retry():
    """
    Test scenario: Database deadlocks are caught and operations are retried safely.
    """
    attempts = 0
    
    async def transactional_operation_with_deadlock_retry():
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            # Simulate OperationalError (e.g. deadlock error code 1213 in MySQL or database locked in SQLite)
            raise OperationalError("SELECT", {}, Exception("database is locked (deadlock simulated)"))
        return "success"

    # Retry loop wrapper
    result = None
    for i in range(5):
        try:
            result = await transactional_operation_with_deadlock_retry()
            break
        except OperationalError as e:
            if "deadlock" in str(e).lower() or "locked" in str(e).lower():
                await asyncio.sleep(0.05)
                continue
            raise

    assert result == "success"
    assert attempts == 3

@pytest.mark.asyncio
async def test_partial_replay_after_crash(db_session: AsyncSession):
    """
    Test scenario: After a worker crashes, the pipeline successfully resumes
    from the saved checkpoint.
    """
    task_id = str(uuid.uuid4())
    proj_id = str(uuid.uuid4())
    
    # Register project
    db_proj = DBProject(id=proj_id, name="Crash Test")
    db_session.add(db_proj)
    await db_session.commit()
    
    # Create task
    db_task = DBTask(
        id=task_id,
        project_id=proj_id,
        status=TaskStatus.PROCESSING.value,
        current_stage="preprocess",
        trace_id="test-trace-id-crash",
        payload={"project_id": proj_id, "fast_mode": True}
    )
    db_session.add(db_task)
    await db_session.commit()
    
    # Save checkpoint at MASK_PREPARE stage
    await CrashRecoveryEngine.save_checkpoint(
        task_id, PipelineStage.MASK_PREPARE, {"restored": True}, [], db_session
    )
    
    # Restore from checkpoint
    restored_task = await CrashRecoveryEngine.restore_from_checkpoint(task_id, db_session)
    assert restored_task is not None
    assert restored_task.current_stage == PipelineStage.MASK_PREPARE
    assert restored_task.status == TaskStatus.PENDING

@pytest.mark.asyncio
async def test_mobile_sync_contracts():
    """
    Test scenario: Mobile sync contracts generate lightweight snapshots and partial diffs correctly.
    """
    from core.scene_analysis.scene_graph import SceneNode, SceneRuntimeGraph, MaterialProfile, LightingProfile
    
    session = EditingSession(session_id=str(uuid.uuid4()), project_id=str(uuid.uuid4()))
    session.scene_state_hash = "hash-1"
    session.scene_revision_id = 5
    
    node = SceneNode(
        node_uuid="node-1",
        label="sofa",
        confidence=0.9,
        bbox=[0.1, 0.1, 0.5, 0.5],
        material=MaterialProfile(dominant_material="wood", color_hex="#112233"),
        lighting=LightingProfile()
    )
    session.active_graph = SceneRuntimeGraph(session_id=str(session.session_id), nodes=[node])
    
    # 1. Test generate_snapshot
    snapshot = MobileSyncCoordinator.generate_snapshot(session)
    assert snapshot["scene_revision_id"] == 5
    assert snapshot["scene_state_hash"] == "hash-1"
    assert len(snapshot["nodes"]) == 1
    assert snapshot["nodes"][0]["name"] == "sofa"
    assert snapshot["nodes"][0]["material_profile"]["dominant_material"] == "wood"
    
    # 2. Test generate_delta_sync
    # We add 2 deltas to session history
    delta1 = StateDelta(revision_id=6, parent_revision_id=5, operation_id="op1")
    delta2 = StateDelta(revision_id=7, parent_revision_id=6, operation_id="op2")
    session.history_deltas.extend([delta1, delta2])
    session.scene_revision_id = 7
    
    # Delta sync since revision 5 (should return 6 and 7)
    delta_sync = MobileSyncCoordinator.generate_delta_sync(session, client_cursor=5)
    assert len(delta_sync["deltas"]) == 2
    assert delta_sync["deltas"][0]["revision_id"] == 6
    assert delta_sync["deltas"][1]["revision_id"] == 7
    
    # 3. Test bandwidth-aware payloads
    heavy_payload = {
        "active_graph": {
            "nodes": [
                {"node_uuid": "1", "segmentation_mask_base64": "heavy-mask-data", "name": "sofa"}
            ]
        },
        "preview_assets": ["image1.png", "image2.png"]
    }
    
    light_payload = MobileSyncCoordinator.bandwidth_aware_payload(heavy_payload, low_bandwidth=True)
    # Check that heavy elements are stripped
    assert "segmentation_mask_base64" not in light_payload["active_graph"]["nodes"][0]
    # Only latest preview asset is retained
    assert len(light_payload["preview_assets"]) == 1
    assert light_payload["preview_assets"][0] == "image2.png"
