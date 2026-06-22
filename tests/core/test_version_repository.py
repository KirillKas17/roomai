import uuid

import pytest

from api.dto.models import GenerationRequest, TaskDTO, TaskStatus, TaskType
from core.database.models import Project as DBProject
from core.versioning.service import VersionManager


@pytest.mark.asyncio
async def test_version_persistence(db_session):
    project_id = uuid.uuid4()
    db_session.add(DBProject(id=str(project_id), name="Version Test"))
    await db_session.commit()

    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.COMPLETED,
        payload=GenerationRequest(project_id=project_id, intent="full_redesign"),
        result={"image_url": "/data/assets/test.png", "metadata": {}},
        trace_id="trace-v1",
    )

    manager = VersionManager(db_session)
    v1 = await manager.create_version(project_id, task)
    assert v1.version_number == 1
    assert v1.parent_id is None

    task.payload.parent_version_id = v1.id
    task.id = uuid.uuid4()
    v2 = await manager.create_version(project_id, task, parent_id=v1.id)
    assert v2.version_number == 2
    assert v2.parent_id == v1.id

    lineage = await manager.get_lineage(v2.id)
    assert len(lineage) == 2
    assert lineage[0].id == v2.id
    assert lineage[1].id == v1.id

    listed = await manager.list_project_versions(project_id)
    assert len(listed) == 2
