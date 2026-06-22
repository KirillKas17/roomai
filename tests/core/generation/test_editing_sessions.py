import os
import uuid
import pytest
import asyncio
from core.generation.session_manager import EditingSessionManager

@pytest.mark.asyncio
async def test_editing_session_lifecycle(tmp_path):
    manager = EditingSessionManager.get_instance()
    project_id = str(uuid.uuid4())
    
    # 1. Create session
    session = await manager.create_session(project_id)
    session_id = session.session_id
    assert session.project_id == project_id
    
    # 2. Get session
    retrieved = await manager.get_session(session_id)
    assert retrieved is not None
    assert retrieved.session_id == session_id
    
    # 3. Add temporary files
    temp_mask_path = str(tmp_path / "temp_mask.png")
    temp_preview_path = str(tmp_path / "temp_preview.png")
    
    for path in (temp_mask_path, temp_preview_path):
        with open(path, "w") as f:
            f.write("content")
            
    retrieved.temporary_masks.append(temp_mask_path)
    retrieved.preview_assets.append(temp_preview_path)
    
    from core.database.session import AsyncSessionLocal
    from core.database.repositories.session_repository import SessionRepository
    async with AsyncSessionLocal() as db:
        repo = SessionRepository(db)
        await repo.update(retrieved)
    
    # Verify files exist
    assert os.path.exists(temp_mask_path)
    assert os.path.exists(temp_preview_path)
    
    # 4. Delete session and verify files are purged
    await manager.delete_session(session_id)
    assert await manager.get_session(session_id) is None
    
    # Files should be physically deleted
    assert not os.path.exists(temp_mask_path)
    assert not os.path.exists(temp_preview_path)

@pytest.mark.asyncio
async def test_editing_session_cleanup_worker(tmp_path):
    # Stop existing worker to prevent interference
    manager = EditingSessionManager.get_instance()
    manager.stop_cleanup_worker()
    
    project_id = str(uuid.uuid4())
    session = await manager.create_session(project_id)
    session_id = session.session_id
    
    # Create temp files
    temp_file = str(tmp_path / "stale_temp.png")
    with open(temp_file, "w") as f:
        f.write("content")
    session.temporary_masks.append(temp_file)
    
    from core.database.session import AsyncSessionLocal
    from core.database.repositories.session_repository import SessionRepository
    async with AsyncSessionLocal() as db:
        repo = SessionRepository(db)
        await repo.update(session)
    
    # Manually start custom loop with 0.1s interval and 0.2s TTL for rapid testing
    loop_task = asyncio.create_task(manager._cleanup_stale_sessions_loop(interval=0.05, ttl_seconds=0.1))
    
    # Wait for loop to trigger and clean up
    await asyncio.sleep(0.35)
    
    # Verify session was cleaned up
    assert await manager.get_session(session_id) is None
    assert not os.path.exists(temp_file)
    
    # Cleanup loop task
    loop_task.cancel()
    try:
        await loop_task
    except asyncio.CancelledError:
        pass
        
    # Restart original worker
    manager.start_cleanup_worker()
