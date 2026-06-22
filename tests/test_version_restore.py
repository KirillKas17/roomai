import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from main import app
from core.database.repositories.session_repository import SessionRepository
from core.versioning.service import VersionManager
from core.generation.session_manager import EditingSession
from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest, AssetDTO, AssetType

@pytest.mark.asyncio
async def test_restore_session_version(db_session):
    # 1. Подготовка данных проекта и сессии
    project_id = uuid.uuid4()
    session_id = uuid.uuid4()
    
    # Создаем сессию в БД
    repo = SessionRepository(db_session)
    session = EditingSession(session_id=str(session_id), project_id=str(project_id))
    
    from core.scene_analysis.scene_graph import SceneRuntimeGraph
    session.active_graph = SceneRuntimeGraph(session_id=str(session_id))
    session.active_graph.metadata = {"original_image": "uploads/room.png"}
    session.active_graph.state_hash = session.active_graph.calculate_state_hash()
    session.scene_state_hash = session.generate_scene_hash()
    
    # Добавим в нее какие-то временные данные, чтобы проверить, что они очистятся при восстановлении
    session.temporary_masks = ["mask1.png"]
    session.recent_clicks = [{"x": 10, "y": 20, "label": 1}]
    session.pending_operations = [{"type": "replace", "payload": {}}]
    
    await repo.create(session)
    
    # 2. Создаем версию в БД
    v_manager = VersionManager(db_session)
    task_id = uuid.uuid4()
    
    # Создаем фиктивную задачу
    req_payload = GenerationRequest(
        project_id=project_id,
        prompt="Make this room modern Scandinavian",
        image_path="uploads/room.png"
    )
    task = TaskDTO(
        id=task_id,
        project_id=project_id,
        type=TaskType.GENERATE,
        status=TaskStatus.COMPLETED,
        payload=req_payload,
        result={
            "image_url": "results/generated.png",
            "metadata": {
                "scene_graph": {
                    "graph_id": str(uuid.uuid4()),
                    "session_id": str(session_id),
                    "revision_id": 1,
                    "nodes": [],
                    "metadata": {"recreated": True}
                }
            }
        },
        trace_id=str(uuid.uuid4())
    )
    
    version = await v_manager.create_version(
        project_id=project_id,
        task=task,
        artifacts=[AssetDTO(type=AssetType.RESULT, path="results/generated.png")]
    )
    
    # 3. Вызываем эндпоинт восстановления версии
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        response = await ac.post(
            f"/api/v1/sessions/{session_id}/restore-version/{version.id}"
        )
        assert response.status_code == 200
        
        data = response.json()
        assert data["session_id"] == str(session_id)
        assert data["pending_operations"] == []
        assert data["temporary_masks"] == []
        assert data["recent_clicks"] == []
        assert data["selected_object_id"] is None
        assert data["active_graph"]["metadata"]["recreated"] is True
        assert data["generation_epoch"] == session.generation_epoch + 1
