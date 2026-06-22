import os
import pytest
import uuid
from core.database.models import Project, Task
from core.storage.garbage_collector import StorageGarbageCollector

@pytest.mark.asyncio
async def test_garbage_collector_purges_orphaned_files(db_session, tmp_path):
    """
    Verifies that StorageGarbageCollector leaves referenced files alone
    but deletes files not referenced in tasks, assets, or versions.
    """
    # Create mock directories
    masks_dir = tmp_path / "masks"
    results_dir = tmp_path / "results"
    masks_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. Create a dummy project in DB
    project_id = str(uuid.uuid4())
    db_project = Project(id=project_id, name="GC Test Project")
    db_session.add(db_project)
    await db_session.commit()
    
    # 2. Create physical files
    referenced_mask = str(masks_dir / "referenced_mask.png")
    orphaned_mask = str(masks_dir / "orphaned_mask.png")
    referenced_result = str(results_dir / "referenced_result.png")
    orphaned_result = str(results_dir / "orphaned_result.png")
    
    for path in (referenced_mask, orphaned_mask, referenced_result, orphaned_result):
        with open(path, "w") as f:
            f.write("dummy content")
            
    # 3. Register referenced files in DB
    db_task = Task(
        id=str(uuid.uuid4()),
        project_id=project_id,
        status="completed",
        payload={"image_path": "uploads/some_base.jpg", "mask_path": referenced_mask},
        result={"variants": [referenced_result]},
    )
    db_session.add(db_task)
    await db_session.commit()
    
    # Run garbage collection
    # We pass in a callable session factory returning the pytest-managed db_session
    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def get_session():
        yield db_session
        
    gc = StorageGarbageCollector(get_session, storage_root=str(tmp_path))
    
    # Age set to negative to bypass any age protection for unit tests
    deleted_count = await gc.collect_garbage(min_age_seconds=-10.0)
    
    # Assertions
    assert deleted_count == 2
    assert os.path.exists(referenced_mask)
    assert os.path.exists(referenced_result)
    assert not os.path.exists(orphaned_mask)
    assert not os.path.exists(orphaned_result)
