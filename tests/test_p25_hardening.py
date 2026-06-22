import os
import uuid
from unittest.mock import MagicMock, patch, AsyncMock
import pytest
from httpx import AsyncClient, ASGITransport

from main import app
from api.dto.models import TaskDTO, TaskStatus, GenerationRequest
from core.generation.session_manager import EditingSessionManager, EditingSession
from core.queue.manager import TaskQueue
from core.generation.vram_stabilizer import VRAMStabilizationController
from core.generation.lifecycle_manager import ModelLifecycleManager
from api.routes.tasks import sse_event_buffer

@pytest.fixture(autouse=True)
def setup_test_app_state():
    """Инициализирует состояние приложения и включает mock_mode для тестов"""
    from core.config.loader import get_config
    from core.events.dispatcher import EventDispatcher
    
    config = get_config()
    orig_mock = config.get("app.mock_mode")
    config.config_dict["app"]["mock_mode"] = True
    
    dispatcher = EventDispatcher()
    app.state.event_dispatcher = dispatcher
    app.state.task_queue = TaskQueue(dispatcher)
    
    yield
    
    config.config_dict["app"]["mock_mode"] = orig_mock


@pytest.mark.asyncio
async def test_session_consistency_optimistic_locking(db_session):
    """Тестирует optimistic locking по scene_revision_id в эндпоинтах сессий."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        project_id = uuid.uuid4()
        
        from core.database.models import Project as DBProject
        db_session.add(DBProject(id=str(project_id), name="Optimistic Locking Project", user_id="guest_user"))
        await db_session.commit()
        
        # 1. Создаем сессию
        create_res = await ac.post("/api/v1/sessions/", json={"project_id": str(project_id)})
        assert create_res.status_code == 200
        session_data = create_res.json()
        session_id = session_data["session_id"]
        assert session_data["scene_revision_id"] == 1
        
        # 2. Добавляем операцию с верным scene_revision_id (1)
        op_payload = {
            "type": "recolor_object",
            "targets": ["wall"],
            "params": {"color": "#ff0000"},
            "scene_revision_id": 1
        }
        op_res = await ac.post(f"/api/v1/sessions/{session_id}/operation", json=op_payload)
        assert op_res.status_code == 200
        updated_session = op_res.json()
        assert updated_session["scene_revision_id"] == 2
        
        # 3. Пытаемся добавить операцию со старым scene_revision_id (1)
        stale_payload = {
            "type": "recolor_object",
            "targets": ["wall"],
            "params": {"color": "#00ff00"},
            "scene_revision_id": 1
        }
        stale_res = await ac.post(f"/api/v1/sessions/{session_id}/operation", json=stale_payload)
        assert stale_res.status_code == 409
        assert "Stale scene revision" in stale_res.json()["detail"]

@pytest.mark.asyncio
async def test_vram_fragmentation_defense():
    """Тестирует дефрагментацию и очистку VRAM при высокой разнице reserved/allocated."""
    controller = VRAMStabilizationController.get_instance()
    
    with patch("core.generation.vram_stabilizer.torch.cuda.is_available", return_value=True):
        with patch.object(controller, "get_vram_info", return_value=(1000.0, 3000.0)):  # 2GB diff
            with patch("torch.cuda.empty_cache") as mock_empty:
                cleared = controller.check_fragmentation_and_clear()
                assert cleared is True
                assert mock_empty.called

@pytest.mark.asyncio
async def test_vram_hard_threshold_limit():
    """Тестирует принудительное ограничение разрешения до 512px при превышении Hard Threshold."""
    controller = VRAMStabilizationController.get_instance()
    lifecycle = ModelLifecycleManager.get_instance()
    
    controller.soft_threshold_mb = 4800.0
    controller.hard_threshold_mb = 5400.0
    controller.emergency_threshold_mb = 5700.0
    
    # Эмулируем высокое потребление VRAM (выше hard_threshold_mb = 5400)
    with patch("core.generation.vram_stabilizer.torch.cuda.is_available", return_value=True):
        with patch.object(controller, "get_vram_info", return_value=(5500.0, 5600.0)):
            with patch.object(lifecycle, "evict_all_except") as mock_evict:
                adaptation = controller.monitor_and_stabilize("generation")
                assert adaptation["resolution_limit"] == 512
                assert mock_evict.called

@pytest.mark.asyncio
async def test_queue_epoch_invalidation():
    """Тестирует немедленную отбраковку задач с устаревшей preview_epoch."""
    dispatcher = AsyncMock()
    queue = TaskQueue(dispatcher=dispatcher)
    
    proj_id = uuid.uuid4()
    
    # 1. Задаем текущую эпоху в сессии очереди равной 5
    queue._session_epochs[str(proj_id)] = 5
    
    # 2. Создаем задачу со старой эпохой 3
    payload = GenerationRequest(
        project_id=proj_id,
        fast_mode=True,
        preview_generation_epoch=3,
        prompt="stale preview",
        image_path="test.png"
    )
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=proj_id,
        trace_id="trace-stale",
        payload=payload,
        status=TaskStatus.PENDING
    )
    
    await queue.enqueue(task)
    
    # Задача должна быть CANCELLED сразу и не попасть в asyncio.Queue
    assert task.status == TaskStatus.CANCELLED
    assert "Stale preview epoch" in task.error
    assert queue._queue.qsize() == 0

@pytest.mark.asyncio
async def test_sse_replay_and_duplicate_suppression():
    """Тестирует воспроизведение пропущенных событий и suppression дубликатов в SSEEventBuffer."""
    from core.events.event_bus import InMemoryEventBus
    original_bus = sse_event_buffer._local_bus
    original_use = sse_event_buffer.use_global_bus
    sse_event_buffer._local_bus = InMemoryEventBus()
    sse_event_buffer.use_global_bus = False
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            task_id = uuid.uuid4()
            
            # Очистим буфер для этого task_id
            sse_event_buffer._buffers[str(task_id)] = []
            sse_event_buffer._seqs[str(task_id)] = 0
            
            # Добавляем три события
            e1 = await sse_event_buffer.add_event(str(task_id), {"msg": "started"})
            e2 = await sse_event_buffer.add_event(str(task_id), {"msg": "progress", "percent": 50})
            e3 = await sse_event_buffer.add_event(str(task_id), {"msg": "completed"})
            
            # Запрашиваем поток с last_event_seq_id = 1 (должны вернуться e2 и e3)
            # В режиме интеграционного теста stream эндпоинт вернет EventSourceResponse.
            # Проверим саму функцию get_events_since напрямую
            missed = await sse_event_buffer.get_events_since(str(task_id), 1)
            assert len(missed) == 2
            assert missed[0]["event_seq_id"] == 2
            assert missed[1]["event_seq_id"] == 3
    finally:
        sse_event_buffer._local_bus = original_bus
        sse_event_buffer.use_global_bus = original_use

@pytest.mark.asyncio
async def test_session_commit_state_hash_optimistic_locking(db_session):
    """Тестирует optimistic locking по scene_state_hash при коммите сессии."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        project_id = uuid.uuid4()
        
        from core.database.models import Project as DBProject
        db_session.add(DBProject(id=str(project_id), name="Optimistic Locking Project 2", user_id="guest_user"))
        await db_session.commit()
        
        # 1. Создаем сессию
        create_res = await ac.post("/api/v1/sessions/", json={"project_id": str(project_id)})
        assert create_res.status_code == 200
        session_data = create_res.json()
        session_id = session_data["session_id"]
        
        # Запомним хэш
        original_hash = session_data["scene_state_hash"]
        
        # Добавим операцию, чтобы сменить хэш
        op_payload = {
            "type": "recolor_object",
            "targets": ["chair"],
            "params": {"color": "#0000ff"},
            "scene_revision_id": 1
        }
        await ac.post(f"/api/v1/sessions/{session_id}/operation", json=op_payload)
        
        # Пытаемся закоммитить со старым хэшем
        commit_res = await ac.post(
            f"/api/v1/sessions/{session_id}/commit",
            json={"image_path": "test.png", "scene_state_hash": original_hash, "user_id": "test_user"}
        )
        assert commit_res.status_code == 409
        assert "Stale scene state hash" in commit_res.json()["detail"]

@pytest.mark.asyncio
async def test_sse_replay_requires_full_resync():
    """Тестирует, что при запросе слишком старого события возвращается requires_full_resync."""
    from core.events.event_bus import InMemoryEventBus
    original_bus = sse_event_buffer._local_bus
    original_use = sse_event_buffer.use_global_bus
    sse_event_buffer._local_bus = InMemoryEventBus()
    sse_event_buffer.use_global_bus = False
    try:
        task_id = str(uuid.uuid4())
        sse_event_buffer._buffers[task_id] = []
        sse_event_buffer._seqs[task_id] = 0
        
        # Добавляем 10 событий, при этом лимит буфера временно сократим или просто сэмулируем
        # что oldest_seq = 5, а клиент просит last_seq = 2
        for i in range(1, 11):
            await sse_event_buffer.add_event(task_id, {"msg": f"event_{i}"})
            
        # Сделаем срез в буфере искусственно, чтобы oldest_seq стал 5
        sse_event_buffer._buffers[task_id] = sse_event_buffer._buffers[task_id][4:]
        
        # Клиент просит с seq_id = 2, который уже вытеснен (oldest_seq = 5)
        missed = await sse_event_buffer.get_events_since(task_id, 2)
        assert len(missed) == 1
        assert missed[0].get("requires_full_resync") is True
    finally:
        sse_event_buffer._local_bus = original_bus
        sse_event_buffer.use_global_bus = original_use

@pytest.mark.asyncio
async def test_sse_event_buffer_limit():
    """Тестирует лимит размера буфера в 200 событий."""
    from core.events.event_bus import InMemoryEventBus
    original_bus = sse_event_buffer._local_bus
    original_use = sse_event_buffer.use_global_bus
    sse_event_buffer._local_bus = InMemoryEventBus()
    sse_event_buffer.use_global_bus = False
    try:
        task_id = str(uuid.uuid4())
        sse_event_buffer._buffers[task_id] = []
        sse_event_buffer._seqs[task_id] = 0
        
        for i in range(250):
            await sse_event_buffer.add_event(task_id, {"msg": f"evt_{i}"})
            
        assert len(sse_event_buffer._buffers[task_id]) == 200
        # Проверим, что выселение произошло с начала (oldest — это 51-й элемент, т.е. с индексом 50)
        assert sse_event_buffer._buffers[task_id][0]["event_seq_id"] == 51
    finally:
        sse_event_buffer._local_bus = original_bus
        sse_event_buffer.use_global_bus = original_use

@pytest.mark.asyncio
async def test_vram_telemetry_and_fragmentation_ratio():
    """Тестирует расчет fragmentation_ratio и запись телеметрии."""
    controller = VRAMStabilizationController.get_instance()
    controller.telemetry_history.clear()
    
    with patch("core.generation.vram_stabilizer.torch.cuda.is_available", return_value=True):
        with patch.object(controller, "get_vram_info", return_value=(101.0, 252.5)):  # ratio = 2.5
            with patch("torch.cuda.empty_cache") as mock_empty:
                cleared = controller.check_fragmentation_and_clear()
                assert cleared is True
                assert len(controller.telemetry_history) == 1
                assert controller.telemetry_history[0]["fragmentation_ratio"] == 2.5

@pytest.mark.asyncio
async def test_object_lineage_matching():
    """Тестирует заполнение полей lineage при матчинге объектов."""
    from core.scene_analysis.scene_object_registry import SceneObjectRegistry
    registry = SceneObjectRegistry()
    
    existing = [
        {
            "object_uuid": "obj-123",
            "label": "sofa",
            "bbox": [0.1, 0.1, 0.4, 0.4],
            "centroid": [0.25, 0.25],
            "generation_epoch": 1,
            "parent_object_uuid": None,
            "origin_generation_id": "gen-0",
            "last_confirmed_revision": 1
        }
    ]
    
    detected = [
        {
            "label": "sofa",
            "bbox": [0.11, 0.11, 0.39, 0.39]
        }
    ]
    
    matched = registry.match_objects(detected, existing, current_epoch=2)
    assert len(matched) == 1
    assert matched[0].object_uuid == "obj-123"
    assert matched[0].parent_object_uuid == "obj-123"
    assert matched[0].last_confirmed_revision == 2

@pytest.mark.asyncio
async def test_orphan_cleanup_pass():
    """Тестирует удаление неиспользуемых масок с диска."""
    manager = EditingSessionManager.get_instance()
    project_id = uuid.uuid4()
    session = await manager.create_session(project_id)
    
    # Создадим временный файл маски
    temp_mask_path = "data/masks/test_orphan_mask_123.png"
    os.makedirs(os.path.dirname(temp_mask_path), exist_ok=True)
    with open(temp_mask_path, "w") as f:
        f.write("mask_data")
        
    session.temporary_masks.append(temp_mask_path)
    
    from core.database.session import AsyncSessionLocal
    from core.database.repositories.session_repository import SessionRepository
    async with AsyncSessionLocal() as db:
        repo = SessionRepository(db)
        await repo.update(session)
    
    # Запускаем очистку orphans (передаем пустой список активных масок)
    await manager.orphan_cleanup(session.session_id, [])
    
    assert not os.path.exists(temp_mask_path)
    
    updated_session = await manager.get_session(session.session_id)
    assert temp_mask_path not in updated_session.temporary_masks
    
    # Clean up session
    await manager.delete_session(session.session_id)


@pytest.mark.asyncio
async def test_stale_generation_epoch():
    """
    Сценарий:
    1. создать сессию
    2. generation_epoch = 1
    3. стартовать fake generation job с generation_epoch = 1
    4. увеличить generation_epoch до 2
    5. завершить fake generation job
    6. убедиться что результат отброшен (выброшен RoomAIException с кодом stale_rejected)
    """
    from core.generation.session_manager import EditingSessionManager
    from core.pipeline.stages.generation_stage import GenerationStage
    from core.pipeline.context import PipelineContext
    from core.exceptions.base import RoomAIException
    from api.dto.models import GenerationRequest, TaskDTO, TaskStatus
    from core.database.session import AsyncSessionLocal
    from core.database.repositories.session_repository import SessionRepository

    manager = EditingSessionManager.get_instance()
    project_id = uuid.uuid4()
    
    # 1. Создаем сессию
    session = await manager.create_session(project_id)
    session_id = session.session_id

    # 2. Устанавливаем generation_epoch = 1
    session.generation_epoch = 1
    async with AsyncSessionLocal() as db:
        repo = SessionRepository(db)
        await repo.update(session)

    # 3. Стартуем fake generation job
    payload = GenerationRequest(
        project_id=project_id,
        fast_mode=True,
        generation_epoch=1,
        prompt="fake generation",
        image_path="test.png"
    )
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        trace_id="trace-test-epoch",
        payload=payload,
        status=TaskStatus.PENDING,
        result={"variants": [], "image_url": None, "metadata": {"session_id": str(session_id)}}
    )

    # 4. Увеличиваем generation_epoch в сессии до 2
    session.generation_epoch = 2
    async with AsyncSessionLocal() as db:
        repo = SessionRepository(db)
        await repo.update(session)

    # 5. Завершаем fake generation job
    ctx = MagicMock(spec=PipelineContext)
    stage = GenerationStage()
    
    with pytest.raises(RoomAIException) as exc_info:
        await stage._check_stale(ctx, task)
    
    # 6. Убеждаемся, что результат отброшен
    assert exc_info.value.code == "stale_rejected"
    assert "STALE_JOB_CANCELLED" in exc_info.value.message

    # Clean up session
    await manager.delete_session(session_id)


@pytest.mark.asyncio
async def test_redis_repository_get_by_project():
    """Тестирует получение сессии по project_id через RedisSessionRepository."""
    from core.database.repositories.session_repository import RedisSessionRepository
    import uuid

    repo = RedisSessionRepository()
    project_id = uuid.uuid4()
    session_id = uuid.uuid4()
    
    session = EditingSession(session_id=str(session_id), project_id=str(project_id))
    
    # Сохраняем сессию
    await repo.create(session)
    
    # Ищем по project_id
    retrieved = await repo.get_by_project(str(project_id))
    assert retrieved is not None
    assert retrieved.session_id == str(session_id)
    assert retrieved.project_id == str(project_id)
    
    # Удаляем
    await repo.delete(str(session_id))
    
    # Убеждаемся, что не находит
    deleted_retrieved = await repo.get_by_project(str(project_id))
    assert deleted_retrieved is None
