import uuid
import pytest
import time
from httpx import AsyncClient, ASGITransport

from main import app
from core.generation.session_manager import EditingSession
from core.database.repositories.session_repository import SessionRepository, RedisSessionRepository
from core.scene_analysis.scene_graph import SceneRuntimeGraph, SceneNode
from core.router.projection_engine import SceneProjectionEngine
from core.router.scene_specification import CurrentScene, SceneObject


@pytest.mark.asyncio
async def test_sqlalchemy_optimistic_locking(db_session):
    repo = SessionRepository(db_session)
    project_id = uuid.uuid4()

    # 1. Создаем сессию
    session = EditingSession(project_id=str(project_id))
    session.active_graph = SceneRuntimeGraph(session_id=str(session.session_id))
    session.active_graph.state_hash = session.active_graph.calculate_state_hash()
    session.scene_state_hash = session.generate_scene_hash()

    await repo.create(session)
    assert session.session_version == 1

    # 2. Получаем две копии сессии (имитируем параллельные запросы)
    session1 = await repo.get(session.session_id)
    session2 = await repo.get(session.session_id)

    assert session1.session_version == 1
    assert session2.session_version == 1

    # 3. Успешно обновляем первую копию
    session1.selected_object_id = "node_1"
    success = await repo.update(session1)
    assert success is True
    assert session1.session_version == 2

    # 4. Вторая копия пытается обновиться со старой версией (1) и должна упасть
    session2.selected_object_id = "node_2"
    with pytest.raises(ValueError) as exc:
        await repo.update(session2)
    assert "Session update conflict" in str(exc.value)


@pytest.mark.asyncio
async def test_redis_optimistic_locking():
    redis_repo = RedisSessionRepository()
    project_id = uuid.uuid4()

    # 1. Создаем сессию в Redis (или in-memory fallback)
    session = EditingSession(project_id=str(project_id))
    session.active_graph = SceneRuntimeGraph(session_id=str(session.session_id))
    session.active_graph.state_hash = session.active_graph.calculate_state_hash()
    session.scene_state_hash = session.generate_scene_hash()

    await redis_repo.create(session)
    assert session.session_version == 1

    # 2. Получаем две копии
    session1 = await redis_repo.get(session.session_id)
    session2 = await redis_repo.get(session.session_id)

    assert session1.session_version == 1
    assert session2.session_version == 1

    # 3. Успешно обновляем первую
    session1.selected_object_id = "node_1"
    success = await redis_repo.update(session1)
    assert success is True
    assert session1.session_version == 2

    # 4. Вторая должна выбросить ValueError о конфликте версий
    session2.selected_object_id = "node_2"
    with pytest.raises(ValueError) as exc:
        await redis_repo.update(session2)
    assert "Session update conflict" in str(exc.value)


@pytest.mark.asyncio
async def test_mask_corruption_fallback(db_session, tmp_path):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        project_id = str(uuid.uuid4())

        from core.database.models import Project as DBProject
        db_session.add(DBProject(id=project_id, name="MVP Hardening Project", user_id="guest_user"))
        await db_session.commit()

        # 1. Создаем сессию
        res = await ac.post("/api/v1/sessions/", json={"project_id": project_id})
        assert res.status_code == 200
        session_id = res.json()["session_id"]

        # 2. Добавляем объект с отсутствующей маской
        repo = SessionRepository(db_session)
        session = await repo.get(uuid.UUID(session_id))

        session.active_graph.nodes.append(SceneNode(
            node_uuid="node_missing",
            label="chair",
            confidence=0.85,
            bbox=[10, 10, 100, 100],
            mask_path="non_existent_file.png"  # Файла нет на диске
        ))
        session.scene_state_hash = session.generate_scene_hash()
        await repo.update(session)

        # Выполняем выбор объекта по клику. Должен сработать fallback на bbox.
        res = await ac.post(
            f"/api/v1/sessions/{session_id}/select-object",
            json={"click_x": 50, "click_y": 50}
        )
        assert res.status_code == 200
        assert res.json()["selected_object_id"] == "node_missing"

        # 3. Тестируем с поврежденным файлом (0 байт)
        corrupted_file = tmp_path / "corrupted_mask.png"
        corrupted_file.write_bytes(b"")  # пустой файл

        session = await repo.get(uuid.UUID(session_id))
        session.active_graph.nodes.clear()
        session.active_graph.nodes.append(SceneNode(
            node_uuid="node_corrupted",
            label="table",
            confidence=0.9,
            bbox=[200, 200, 300, 300],
            mask_path=str(corrupted_file)
        ))
        session.scene_state_hash = session.generate_scene_hash()
        session.session_version = 3  # Синхронизируем версию
        await repo.update(session)

        # Выбираем. Должен сработать fallback на bbox без падения с исключением.
        res = await ac.post(
            f"/api/v1/sessions/{session_id}/select-object",
            json={"click_x": 250, "click_y": 250}
        )
        assert res.status_code == 200
        assert res.json()["selected_object_id"] == "node_corrupted"


def test_projection_performance_cache():
    # 1. Подготавливаем baseline сцену
    current = CurrentScene(
        room_type="living_room",
        architecture={},
        materials=[],
        objects=[
            SceneObject(id="obj_1", object_type="sofa", color="blue")
        ],
        camera={"shot_type": "wide_angle", "lens": "35mm", "perspective": "eye_level"}
    )

    # 2. Генерируем 100 последовательных команд перекраски
    commands_list = []
    for i in range(100):
        commands_list.append({
            "command_id": str(uuid.uuid4()),
            "command_type": "recolor_object",
            "type": "recolor_object",
            "object_id": "obj_1",
            "new_color": f"color_{i}"
        })

    # 3. Замеряем время без кэша (полный replay)
    start_no_cache = time.perf_counter()
    target = None
    for active_idx in range(100):
        target = SceneProjectionEngine.project(
            current_scene=current,
            commands_list=commands_list,
            active_index=active_idx
        )
    dur_no_cache = time.perf_counter() - start_no_cache
    assert target.objects[0].color == "color_99"

    # 4. Замеряем время с кэшем (инкрементально)
    start_cache = time.perf_counter()
    cached_scene = None
    cached_idx = None
    for active_idx in range(100):
        target = SceneProjectionEngine.project(
            current_scene=current,
            commands_list=commands_list,
            active_index=active_idx,
            cached_scene=cached_scene,
            cached_index=cached_idx
        )
        cached_scene = target
        cached_idx = active_idx
    dur_cache = time.perf_counter() - start_cache
    assert target.objects[0].color == "color_99"

    print(f"\nProjection duration without cache: {dur_no_cache:.6f}s")
    print(f"Projection duration with cache: {dur_cache:.6f}s")

    # С кэшем время должно быть значительно меньше (особенно при 100 итерациях)
    assert dur_cache < dur_no_cache
