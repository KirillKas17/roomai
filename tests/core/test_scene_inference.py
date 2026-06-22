import numpy as np
import pytest
from PIL import Image

from core.scene_analysis.scene_inference import (
    build_scene_insights,
    infer_room_type,
)


def test_infer_room_type_living_room():
    room, conf = infer_room_type(["couch", "tv", "remote"])
    assert room == "living_room"
    assert conf > 0.4


def test_infer_room_type_bedroom():
    room, _ = infer_room_type(["bed", "person"])
    assert room == "bedroom"


def test_build_scene_insights_on_synthetic_image(tmp_path):
    path = str(tmp_path / "room.png")
    # Светлая «скандинавская» картинка
    arr = np.ones((200, 200, 3), dtype=np.uint8) * 220
    arr[:, :, 0] = 210
    Image.fromarray(arr).save(path)

    insights = build_scene_insights(path, [{"label": "couch", "confidence": 0.9, "bbox": [0, 0, 10, 10]}])
    assert insights["room_type"] == "living_room"
    assert insights["style"] in (
        "scandinavian",
        "minimal",
        "modern",
        "contemporary",
        "japandi",
    )
    assert len(insights["dominant_colors"]) >= 1
    assert "dominant_colors_rgb" in insights
    assert len(insights["dominant_colors_rgb"]) == len(insights["dominant_colors"])
    assert all(isinstance(color, list) and len(color) == 3 for color in insights["dominant_colors_rgb"])
    assert insights["lighting"] in (
        "bright_natural",
        "well_lit",
        "balanced",
        "moody_dim",
        "dramatic_contrast",
    )


@pytest.mark.asyncio
async def test_heuristic_scene_classifier_provider(tmp_path):
    from core.scene_analysis.scene_classifier_provider import SceneClassifierProvider
    
    path = str(tmp_path / "room_classifier.png")
    arr = np.ones((200, 200, 3), dtype=np.uint8) * 150
    Image.fromarray(arr).save(path)
    
    classifier = SceneClassifierProvider()
    res = await classifier.classify_scene(path)
    
    assert res["method"] == "heuristic"
    assert "scene_type" in res
    assert "room_type" in res
    assert "finish_state" in res
    assert res["dinov2_features"] == []


@pytest.mark.asyncio
async def test_persistent_scene_state_reuse(db_session, tmp_path):
    import uuid
    from core.scene_analysis.scene_graph import SceneGraphBuilder
    from core.database.version_repository import VersionRepository
    
    parent_version_id = uuid.uuid4()
    project_id = uuid.uuid4()
    task_id = uuid.uuid4()
    
    # Создаем фиктивный scene_state
    saved_state = {
        "room_type": "bedroom",
        "dominant_style": "minimal",
        "lighting": "moody_dim",
        "scene_type": "interior",
        "occupancy_type": "residential",
        "finish_state": "empty_finished_room",
        "objects": [
            {
                "object_id": "test_bed_99",
                "label": "bed",
                "confidence": 0.95,
                "bbox": [10, 20, 100, 200],
                "is_editable": True
            }
        ]
    }
    
    # Записываем в тестовую БД версию с этим scene_state
    repo = VersionRepository(db_session)
    # Замокаем AsyncSessionLocal, чтобы он использовал нашу тестовую сессию db_session
    from unittest.mock import patch
    
    class MockSessionContext:
        def __init__(self, session):
            self.session = session
        async def __aenter__(self):
            return self.session
        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass
            
    with patch("core.database.session.AsyncSessionLocal", return_value=MockSessionContext(db_session)):
        await repo.create(
            project_id=project_id,
            task_id=task_id,
            name="v1.test",
            config_snapshot={},
            artifacts=[],
            parent_id=None,
            version_number=1,
            scene_state=saved_state
        )
        
        # Загружаем через репозиторий, чтобы убедиться, что всё записалось
        versions = await repo.list_by_project(str(project_id))
        created_version = versions[0]
        assert created_version.scene_state["room_type"] == "bedroom"
        
        # Строим SceneGraph, передавая parent_version_id
        builder = SceneGraphBuilder()
        graph = await builder.build("fake_path.png", parent_version_id=created_version.id)
        
        # Проверяем, что состояние полностью переиспользовалось без YOLO/Classifier!
        assert graph.room_type == "bedroom"
        assert graph.dominant_style == "minimal"
        assert len(graph.objects) == 1
        assert graph.objects[0].object_id == "test_bed_99"

