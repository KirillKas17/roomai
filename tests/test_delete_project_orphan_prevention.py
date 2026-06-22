import os
import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from main import app
from core.database.models import Project as DBProject, EditingSessionDB, Task as DBTask, Version as DBVersion, Asset as DBAsset, CheckpointDB
from core.storage.asset_manager import AssetManager

@pytest.mark.asyncio
async def test_delete_project_cascades_and_orphans(db_session):
    transport = ASGITransport(app=app)
    project_id = str(uuid.uuid4())
    session_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())
    version_id = str(uuid.uuid4())
    asset_id = str(uuid.uuid4())
    checkpoint_id = str(uuid.uuid4())

    # 1. Create a dummy project and related records
    db_proj = DBProject(id=project_id, name="Temp Project", user_id="guest_user")
    db_session.add(db_proj)

    db_sess = EditingSessionDB(id=session_id, project_id=project_id)
    db_session.add(db_sess)

    # Let's use correct dict structure for payload
    db_task = DBTask(
        id=task_id, 
        project_id=project_id, 
        status="completed", 
        payload={"user_id": "test_user"}, 
        result={"image_url": "dummy_path.png"}
    )
    db_session.add(db_task)

    db_ver = DBVersion(
        id=version_id,
        project_id=project_id,
        task_id=task_id,
        version_number=1,
        name="v1 · test"
    )
    db_session.add(db_ver)

    # Create dummy local file to test physical deletion
    asset_mgr = AssetManager.get_instance()
    dummy_rel_path = f"projects/{project_id}/asset_{asset_id}.png"
    dummy_abs_path = os.path.join(asset_mgr.storage_root, dummy_rel_path)
    os.makedirs(os.path.dirname(dummy_abs_path), exist_ok=True)
    with open(dummy_abs_path, "wb") as f:
        f.write(b"fake image data")

    db_asset = DBAsset(id=asset_id, task_id=task_id, type="result", path=dummy_rel_path)
    db_session.add(db_asset)

    db_checkpoint = CheckpointDB(id=checkpoint_id, task_id=task_id, stage="generation", payload={})
    db_session.add(db_checkpoint)

    await db_session.commit()

    # Verify everything is written
    assert os.path.exists(dummy_abs_path)

    # 2. Call DELETE /api/v1/projects/{project_id}
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        resp = await ac.delete(f"/api/v1/projects/{project_id}")
        assert resp.status_code == 200, f"Delete failed: {resp.text}"

    # 3. Verify all database records and files are deleted
    await db_session.close()

    from core.database.session import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        from sqlalchemy import select
        # Check Project
        res = await session.execute(select(DBProject).where(DBProject.id == project_id))
        assert res.scalars().first() is None

        # Check EditingSession
        res = await session.execute(select(EditingSessionDB).where(EditingSessionDB.project_id == project_id))
        assert res.scalars().first() is None

        # Check Tasks
        res = await session.execute(select(DBTask).where(DBTask.project_id == project_id))
        assert res.scalars().first() is None

        # Check Versions
        res = await session.execute(select(DBVersion).where(DBVersion.project_id == project_id))
        assert res.scalars().first() is None

        # Check Assets
        res = await session.execute(select(DBAsset).where(DBAsset.id == asset_id))
        assert res.scalars().first() is None

        # Check Checkpoints
        res = await session.execute(select(CheckpointDB).where(CheckpointDB.task_id == task_id))
        assert res.scalars().first() is None

    # Check physical deletion
    assert not os.path.exists(dummy_abs_path)
