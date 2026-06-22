from pathlib import Path

import pytest
from PIL import Image

from api.routes import vision


def test_get_image_path_accepts_project_relative_existing_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    image_path = tmp_path / "data" / "system" / "uploads" / "room.jpg"
    image_path.parent.mkdir(parents=True)
    Image.new("RGB", (128, 96), (200, 200, 200)).save(image_path)
    relative_path = Path("data") / "system" / "uploads" / "room.jpg"

    assert Path(vision.get_image_path(str(relative_path))).absolute() == image_path.absolute()


@pytest.mark.asyncio
async def test_detect_objects_uses_feature_config_and_returns_detections(tmp_path, monkeypatch):
    image_path = tmp_path / "room.jpg"
    Image.new("RGB", (128, 96), (200, 200, 200)).save(image_path)

    from api.dto.models import SceneAnalysisDTO

    async def fake_analyze_scene(self, path):
        assert Path(path) == image_path
        return SceneAnalysisDTO(
            room_type="bedroom",
            style="minimalist",
            scene_type="interior",
            occupancy_type="residential",
            detected_objects=[{"label": "bed", "confidence": 0.91, "bbox": [20, 30, 110, 90]}],
            dominant_colors=["#ffffff"],
            dominant_colors_rgb=[[255, 255, 255]],
            lighting_type="bright_natural",
            composition_balance="balanced",
            recommendations=[]
        )

    monkeypatch.setattr(vision.SceneAnalyzer, "analyze_scene", fake_analyze_scene)

    result = await vision.detect_objects({"image_id": str(image_path)})

    assert result["objects"][0]["label"] == "bed"


@pytest.mark.asyncio
async def test_select_object_returns_detected_object_and_mask(tmp_path, monkeypatch):
    image_path = tmp_path / "room.jpg"
    mask_path = tmp_path / "mask.png"
    Image.new("RGB", (128, 96), (200, 200, 200)).save(image_path)
    Image.new("L", (128, 96), 0).save(mask_path)

    async def fake_detect(path):
        return [{"label": "bed", "confidence": 0.91, "bbox": [20, 30, 110, 90]}]

    async def fake_click_segmentation(path, points):
        assert Path(path) == image_path
        assert points == [{"x": 64, "y": 64, "label": 1}]
        return str(mask_path)

    monkeypatch.setattr(vision.yolo_provider, "detect", fake_detect)
    monkeypatch.setattr(vision.sam_provider, "click_segmentation", fake_click_segmentation)

    result = await vision.select_object({"image_id": str(image_path), "x": 64, "y": 64})

    assert result["object"]["label"] == "bed"
    assert result["mask_path"] == str(mask_path)
    assert result["mask_base64"]


@pytest.mark.asyncio
async def test_segment_image_runs_sam_when_no_cache(tmp_path, monkeypatch):
    from api.dto.models import InteractiveSegmentRequest, ClickCoordinate

    image_path = tmp_path / "room.jpg"
    mask_path = tmp_path / "mask.png"
    Image.new("RGB", (128, 96), (200, 200, 200)).save(image_path)
    Image.new("L", (128, 96), 255).save(mask_path)

    monkeypatch.setattr(vision.config, "is_feature_enabled", lambda x: True)
    monkeypatch.setattr(vision, "get_image_path", lambda x: str(image_path))

    async def fake_click_segmentation(path, points):
        assert Path(path) == image_path
        assert points == [{"x": 64, "y": 48, "label": 1}]
        return str(mask_path)

    monkeypatch.setattr(vision.sam_provider, "click_segmentation", fake_click_segmentation)

    payload = InteractiveSegmentRequest(
        image_id=str(image_path),
        click_coordinates=[ClickCoordinate(x=64, y=48, label=1)]
    )

    response = await vision.segment_image(payload)

    assert response.mask_path == str(mask_path)
    assert response.mask_base64 is not None
    assert response.preview_base64 is not None
    assert response.object_id.startswith("custom_object_")
    assert response.bbox == [0.0, 0.0, 127.0, 95.0]


@pytest.mark.asyncio
async def test_segment_image_reuses_cached_mask_from_version_scene_state(tmp_path, monkeypatch):
    from api.dto.models import InteractiveSegmentRequest, ClickCoordinate
    import uuid

    image_path = tmp_path / "room.jpg"
    cached_mask_path = tmp_path / "cached_mask.png"
    Image.new("RGB", (128, 96), (200, 200, 200)).save(image_path)
    Image.new("L", (128, 96), 255).save(cached_mask_path)

    monkeypatch.setattr(vision.config, "is_feature_enabled", lambda x: True)
    monkeypatch.setattr(vision, "get_image_path", lambda x: str(image_path))

    async def fake_click_segmentation(path, points):
        pytest.fail("SAMProvider should not be called because mask is cached")
    monkeypatch.setattr(vision.sam_provider, "click_segmentation", fake_click_segmentation)

    version_id = uuid.uuid4()

    class FakeVersion:
        def __init__(self):
            self.id = version_id
            self.scene_state = {
                "objects": [
                    {
                        "object_id": "bed_1",
                        "label": "bed",
                        "confidence": 0.98,
                        "bbox": [50.0, 40.0, 80.0, 60.0],
                        "mask_path": str(cached_mask_path)
                    }
                ]
            }

    class FakeVersionRepository:
        def __init__(self, session):
            pass
        async def get(self, vid):
            assert vid == str(version_id)
            return FakeVersion()

    monkeypatch.setattr("core.database.version_repository.VersionRepository", FakeVersionRepository)

    class FakeAsyncSession:
        async def __aenter__(self):
            return self
        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass

    monkeypatch.setattr("core.database.session.AsyncSessionLocal", FakeAsyncSession)
    monkeypatch.setattr(vision.asset_manager, "get_local_path", lambda x: x)

    payload = InteractiveSegmentRequest(
        image_id=str(image_path),
        version_id=str(version_id),
        click_coordinates=[ClickCoordinate(x=64, y=48, label=1)]
    )

    response = await vision.segment_image(payload)

    assert response.object_id == "bed_1"
    assert response.mask_path == str(cached_mask_path)
    assert response.mask_base64 is not None
    assert response.preview_base64 is not None
    assert response.bbox == [50.0, 40.0, 80.0, 60.0]
    assert response.confidence == 0.98
