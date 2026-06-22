import asyncio
import uuid
import pytest
from sqlalchemy import select

from main import app
from core.database.models import Version as DBVersion, Project as DBProject
from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest, AssetDTO, AssetType
from core.versioning.service import VersionManager
from core.database.version_repository import VersionRepository

@pytest.fixture(autouse=True)
def setup_mock_mode():
    from core.config.loader import get_config
    config = get_config()
    orig_env = config.get("app.env")
    orig_mock = config.get("app.mock_mode")
    config.config_dict["app"]["env"] = "production"
    config.config_dict["app"]["mock_mode"] = True

    yield

    config.config_dict["app"]["env"] = orig_env
    config.config_dict["app"]["mock_mode"] = orig_mock

@pytest.mark.asyncio
async def test_version_dag_lineage_and_loop_protection(db_session):
    """
    Тестирует построение графа версий (lineage) и встроенную защиту от бесконечных циклов
    (если parent_id ссылается на саму себя или образует цикл).
    """
    v_repo = VersionRepository(db_session)
    project_id = str(uuid.uuid4())

    # Создаем 3 версии
    v1_id = str(uuid.uuid4())
    v2_id = str(uuid.uuid4())
    v3_id = str(uuid.uuid4())

    v1 = DBVersion(
        id=v1_id, project_id=project_id, task_id=str(uuid.uuid4()),
        parent_id=None, version_number=1, name="v1", config_snapshot={}, artifacts=[]
    )
    v2 = DBVersion(
        id=v2_id, project_id=project_id, task_id=str(uuid.uuid4()),
        parent_id=v1_id, version_number=2, name="v2", config_snapshot={}, artifacts=[]
    )
    v3 = DBVersion(
        id=v3_id, project_id=project_id, task_id=str(uuid.uuid4()),
        parent_id=v2_id, version_number=3, name="v3", config_snapshot={}, artifacts=[]
    )

    db_session.add(v1)
    db_session.add(v2)
    db_session.add(v3)
    await db_session.commit()

    # 1. Проверяем корректность построения цепочки lineage от v3
    lineage = await v_repo.get_lineage(v3_id)
    assert len(lineage) == 3
    assert lineage[0].id == v3_id
    assert lineage[1].id == v2_id
    assert lineage[2].id == v1_id

    # 2. Имитируем цикл: v1 ссылается на v3
    async with db_session.bind.connect() as conn:
        from sqlalchemy import text
        await db_session.execute(
            text(f"UPDATE versions SET parent_id = :parent WHERE id = :id"),
            {"parent": v3_id, "id": v1_id}
        )
        await db_session.commit()

    # Проверяем, что get_lineage не зацикливается и выходит из цикла
    lineage_cycle = await v_repo.get_lineage(v3_id)
    assert len(lineage_cycle) == 3  # Останавливается при повторном обнаружении v3_id

@pytest.mark.asyncio
async def test_version_creation_idempotency(db_session):
    """
    Проверяет, что повторное создание версии для одной и той же задачи (task_id)
    возвращает существующую версию и не плодит дубликаты.
    """
    v_manager = VersionManager(db_session)
    project_id = str(uuid.uuid4())
    task_id = uuid.uuid4()

    db_session.add(DBProject(id=project_id, name="Idempotency Project"))
    await db_session.commit()

    task_payload = GenerationRequest(
        project_id=project_id,
        prompt="Scandinavian design",
        image_path="uploads/room.png"
    )
    task = TaskDTO(
        id=task_id, project_id=project_id, type=TaskType.GENERATE, status=TaskStatus.COMPLETED,
        payload=task_payload, result={"image_url": "results/generated.png", "metadata": {}}, trace_id="trace-idemp"
    )

    # Создаем версию в первый раз
    v1 = await v_manager.create_version(project_id, task)

    # Пробуем создать во второй раз для той же задачи
    v2 = await v_manager.create_version(project_id, task)

    assert v1.id == v2.id
    assert v1.version_number == v2.version_number

    # Проверяем, что в БД ровно одна версия
    res = await db_session.execute(select(DBVersion).where(DBVersion.project_id == project_id))
    versions = res.scalars().all()
    assert len(versions) == 1

@pytest.mark.asyncio
async def test_version_concurrency_numbering(db_session):
    """
    Проверяет, что при конкурентном создании версий в рамках одного проекта
    номера версий (version_number) увеличиваются строго последовательно, без коллизий.
    """
    project_id = str(uuid.uuid4())
    db_session.add(DBProject(id=project_id, name="Concurrent Project"))
    await db_session.commit()

    # Создаем 5 отдельных сессий БД для имитации 5 параллельных потоков
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.ext.asyncio import AsyncSession
    async_session = sessionmaker(
        db_session.bind, class_=AsyncSession, expire_on_commit=False
    )

    async def create_version_task(index):
        async with async_session() as session:
            v_manager = VersionManager(session)
            task_payload = GenerationRequest(
                project_id=project_id,
                prompt=f"Scandinavian style step {index}",
                image_path="uploads/room.png"
            )
            task = TaskDTO(
                id=uuid.uuid4(), project_id=project_id, type=TaskType.GENERATE, status=TaskStatus.COMPLETED,
                payload=task_payload, result={"image_url": f"results/gen_{index}.png", "metadata": {}}, trace_id=f"trace-{index}"
            )
            return await v_manager.create_version(project_id, task)

    # Запускаем одновременно
    tasks = [create_version_task(i) for i in range(5)]
    results = await asyncio.gather(*tasks)

    # Проверяем, что все номера версий уникальны и идут от 1 до 5
    v_numbers = [r.version_number for r in results]
    assert sorted(v_numbers) == [1, 2, 3, 4, 5]
