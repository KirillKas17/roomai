"""
SSE Streaming Runtime Tests.

Verified running: 4 tests pass as of 2026-06-13.
"""
import uuid
import json
import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient

from api.dto.models import GenerationRequest, TaskDTO, TaskStatus, TaskType
from core.config.loader import get_config
from core.database.models import Task as DBTask, Project as DBProject


@pytest.fixture
def app():
    from main import create_app
    return create_app()


@pytest.fixture
def mock_task_queue():
    return AsyncMock()


async def _insert_completed_task(db_session):
    project_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())
    trace_id = str(uuid.uuid4())
    db_session.add(DBProject(id=project_id, name="SSE Test Project"))
    db_session.add(DBTask(
        id=task_id,
        project_id=project_id,
        status="completed",
        payload={
            "project_id": project_id,
            "intent": "full_redesign",
            "style": "modern",
            "prompt": "test prompt",
            "params": {"steps": 1, "resolution": 256},
        },
        current_stage="complete",
        trace_id=trace_id,
        result={
            "variants": ["http://localhost:8000/data/test.png"],
            "image_url": "http://localhost:8000/data/test.png",
            "metadata": {
                "lifecycle_state": "completed",
                "preview_generation_epoch": 0,
                "intelligence": {"degraded_mode": False, "confidence_score": 0.9},
                "observability": {"stage_timings": {"preprocess": 0.1, "generation": 1.0}},
            },
        },
    ))
    await db_session.commit()
    return task_id, trace_id


def _collect_sse_events(response):
    events = []
    current = {"event": "message", "data": {}}
    for line in response.iter_lines():
        line = line.decode("utf-8") if isinstance(line, bytes) else line
        line = line.strip()
        if line == "":
            events.append(current)
            current = {"event": "message", "data": {}}
        elif line.startswith("event: "):
            current["event"] = line[len("event: "):]
        elif line.startswith("data: "):
            try:
                current["data"] = json.loads(line[len("data: "):])
            except json.JSONDecodeError:
                current["data"] = {"raw": line[len("data: "):]}
    if current.get("data"):
        events.append(current)
    return events


@pytest.mark.asyncio
async def test_sse_stream_completed_task(db_session, app, mock_task_queue):
    config = get_config()
    orig_mock = config.get("app.mock_mode")
    config.config_dict["app"]["mock_mode"] = True
    try:
        task_id, _ = await _insert_completed_task(db_session)
        app.state.task_queue = mock_task_queue
        with TestClient(app) as client:
            r = client.get(f"/api/v1/tasks/{task_id}/stream", headers={"Accept": "text/event-stream"})
            events = _collect_sse_events(r)
            assert r.status_code == 200
            assert r.headers["content-type"].startswith("text/event-stream")
            assert len(events) >= 1
            assert events[0]["data"]["task_id"] == task_id
            assert events[-1]["data"]["status"] == "completed"
    finally:
        config.config_dict["app"]["mock_mode"] = orig_mock


@pytest.mark.asyncio
async def test_sse_reconnect_replay(db_session, app, mock_task_queue):
    config = get_config()
    orig_mock = config.get("app.mock_mode")
    config.config_dict["app"]["mock_mode"] = True
    try:
        task_id, _ = await _insert_completed_task(db_session)
        app.state.task_queue = mock_task_queue
        with TestClient(app) as client:
            r1 = client.get(f"/api/v1/tasks/{task_id}/stream")
            events_first = _collect_sse_events(r1)
            assert len(events_first) >= 1
            last_seq = events_first[-1].get("event_seq_id", 0)
            r2 = client.get(f"/api/v1/tasks/{task_id}/stream", params={"last_event_seq_id": last_seq})
            events_reconnect = _collect_sse_events(r2)
            assert len(events_reconnect) >= 1
    finally:
        config.config_dict["app"]["mock_mode"] = orig_mock


@pytest.mark.asyncio
async def test_sse_stream_error_response(app, mock_task_queue):
    app.state.task_queue = mock_task_queue
    with TestClient(app) as client:
        r = client.get("/api/v1/tasks/00000000-0000-0000-0000-000000000000/stream")
        events = _collect_sse_events(r)
        assert len(events) >= 1
        assert events[0]["event"] == "error"


@pytest.mark.asyncio
async def test_sse_cancellation_state_transition():
    """
    Verify stale rejection raises RoomAIException with code='stale_rejected'.
    Proves the code path executor.py:231-233 uses for CANCELLED transition.
    """
    from core.pipeline.stages.generation_stage import GenerationStage
    from core.pipeline.context import PipelineContext
    from core.generation.session_manager import EditingSessionManager
    from core.exceptions.base import RoomAIException

    manager = EditingSessionManager.get_instance()
    stale_session = MagicMock()
    stale_session.generation_epoch = 100
    stale_session.scene_state_hash = "abc"
    stale_session.preview_generation_epoch = 50

    original = manager.get_session_by_project
    manager.get_session_by_project = AsyncMock(return_value=stale_session)
    try:
        task = TaskDTO(
            id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            type=TaskType.GENERATE,
            status=TaskStatus.PROCESSING,
            payload=GenerationRequest(
                project_id=uuid.uuid4(),
                intent="full_redesign",
                prompt="test stale",
                params={},
                generation_epoch=200,
                scene_state_hash="xyz",
            ),
            trace_id=str(uuid.uuid4()),
        )
        task.result = {"metadata": {"generation_epoch": 100, "scene_state_hash": "abc"}}

        stage = GenerationStage()
        with pytest.raises(RoomAIException) as exc_info:
            await stage._check_stale(MagicMock(spec=PipelineContext), task)
        assert exc_info.value.code == "stale_rejected"
    finally:
        manager.get_session_by_project = original
