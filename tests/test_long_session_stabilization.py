import os
import uuid
from unittest.mock import patch, AsyncMock
import pytest
from PIL import Image

from core.generation.vram_stabilizer import VRAMStabilizationController
from core.scene_analysis.scene_graph_validator import SceneGraphConsistencyValidator
from core.queue.manager import TaskQueue
from api.routes.tasks import SSEEventBuffer
from api.dto.models import TaskDTO, TaskStatus, GenerationRequest
from core.pipeline.stages.generation_stage import VisualDriftDetector


@pytest.fixture
def temp_images(tmp_path):
    p1 = os.path.join(tmp_path, "prev.png")
    p2 = os.path.join(tmp_path, "final.png")
    Image.new("RGB", (128, 128), (255, 0, 0)).save(p1)
    Image.new("RGB", (128, 128), (250, 2, 2)).save(p2)
    return p1, p2


def test_visual_drift_detector(temp_images):
    """Тест VisualDriftDetector на L1 и SSIM дрейф."""
    p1, p2 = temp_images
    drift = VisualDriftDetector.calculate_drift(p1, p2)
    assert "l1_drift" in drift
    assert "ssim_drift" in drift
    assert drift["l1_drift"] >= 0.0
    assert drift["ssim_drift"] >= 0.0


def test_scene_graph_cycle_and_orphan_repair():
    """Тест SceneGraphConsistencyValidator на циклы и сироты."""
    validator = SceneGraphConsistencyValidator()

    # Граф с сиротой (parent_uuid указывает на несуществующий узел)
    # и циклом (A -> B -> C -> A)
    graph = {
        "nodes": [
            {"uuid": "A", "parent_uuid": "C"},
            {"uuid": "B", "parent_uuid": "A"},
            {"uuid": "C", "parent_uuid": "B"},
            {"uuid": "Orphan", "parent_uuid": "NonExistent"},
        ]
    }

    repaired, is_modified = validator.validate_and_repair(graph)
    assert is_modified is True

    # Проверяем, что сирота исправлен
    orphan_node = next(n for n in repaired["nodes"] if n["uuid"] == "Orphan")
    assert orphan_node["parent_uuid"] is None

    # Проверяем, что цикл разорван
    nodes_in_cycle = [n for n in repaired["nodes"] if n["uuid"] in ("A", "B", "C")]
    assert any(n["parent_uuid"] is None for n in nodes_in_cycle)


@pytest.mark.asyncio
async def test_vram_stabilizer_thresholds():
    """Тест переходов VRAMStabilizationController по порогам VRAM."""
    controller = VRAMStabilizationController.get_instance()
    controller.soft_threshold_mb = 1000.0
    controller.hard_threshold_mb = 2000.0
    controller.emergency_threshold_mb = 3000.0

    # 1. Ниже soft threshold
    with patch.object(controller, "get_vram_info", return_value=(500.0, 600.0)):
        adaptation = controller.monitor_and_stabilize("test")
        assert adaptation["resolution_limit"] is None
        assert adaptation["force_cpu"] is False

    # 2. Выше soft, ниже hard (очистка CUDA кеша)
    with patch.object(controller, "get_vram_info", return_value=(1500.0, 1600.0)):
        with patch("torch.cuda.empty_cache") as mock_empty:
            adaptation = controller.monitor_and_stabilize("test")
            assert mock_empty.called

    # 3. Выше emergency (активация Compact Mode и переход на CPU)
    with patch.object(controller, "get_vram_info", return_value=(3500.0, 3600.0)):
        adaptation = controller.monitor_and_stabilize("test")
        assert adaptation["resolution_limit"] == 256
        assert adaptation["force_cpu"] is True
        assert controller.compact_mode_active is True


@pytest.mark.asyncio
async def test_queue_coalescing_under_storm():
    """Тест отмены и слияния превью-задач при шторме запросов."""
    dispatcher = AsyncMock()
    
    # Создаем очередь задач
    queue = TaskQueue(dispatcher=dispatcher)
    
    proj_id = uuid.uuid4()
    
    # Эмулируем добавление нескольких превью-задач
    tasks = []
    for i in range(5):
        payload = GenerationRequest(
            project_id=proj_id,
            fast_mode=True,
            prompt=f"preview {i}",
            image_path="test.png"
        )
        task = TaskDTO(
            id=uuid.uuid4(),
            project_id=proj_id,
            trace_id=f"trace-{i}",
            payload=payload,
            status=TaskStatus.PENDING
        )
        tasks.append(task)

    # Добавляем задачи по очереди в TaskQueue
    for task in tasks:
        with patch.object(queue, "_update_task_in_db") as mock_db:
            await queue.enqueue(task)

    # В asyncio.Queue должна остаться только последняя задача.
    assert queue._queue.qsize() == 1
    
    final_task = await queue._queue.get()
    assert final_task.id == tasks[-1].id


@pytest.mark.asyncio
async def test_sse_sequence_and_replay():
    """Тест доставки SSE событий с sequence номерами и переповтора."""
    buffer = SSEEventBuffer()
    task_id = "test-task-123"

    e1 = await buffer.add_event(task_id, {"msg": "started"})
    e2 = await buffer.add_event(task_id, {"msg": "progress", "percent": 50})
    e3 = await buffer.add_event(task_id, {"msg": "completed"})

    assert e1["event_seq_id"] == 1
    assert e2["event_seq_id"] == 2
    assert e3["event_seq_id"] == 3

    # Запрашиваем события после 1-го
    events = await buffer.get_events_since(task_id, 1)
    assert len(events) == 2
    assert events[0]["event_seq_id"] == 2
    assert events[1]["event_seq_id"] == 3
