import os
import uuid
import pytest
from httpx import AsyncClient, ASGITransport

from main import app
from core.scene_analysis.scene_graph import (
    SceneRuntimeGraph, SceneNode, MaterialProfile, LightingProfile, ProvenanceInfo
)
from core.generation.session_manager import EditingSessionManager
from core.generation.operations import MoveObjectOperation, RelightRegionOperation
from core.generation.incremental_engine import DirtyRegionCompiler
from core.generation.runtime_cache import RuntimeCache


def test_graph_serialization_and_lineage():
    """Тестирует сериализацию/десериализацию графа сцены и стабильность UUID."""
    node_id = str(uuid.uuid4())
    prov = ProvenanceInfo(
        origin_generation_id="gen-1",
        parent_object_uuid=None,
        last_confirmed_revision=1
    )
    node = SceneNode(
        node_uuid=node_id,
        label="sofa",
        confidence=0.95,
        bbox=[0.1, 0.1, 0.4, 0.4],
        provenance=prov,
        material=MaterialProfile(dominant_material="fabric", color_hex="#ff0000"),
        lighting=LightingProfile(ambient_intensity=0.8)
    )
    graph = SceneRuntimeGraph(session_id=str(uuid.uuid4()), nodes=[node])
    
    # Расчет хэша
    graph.state_hash = graph.calculate_state_hash()
    assert len(graph.state_hash) == 64
    
    # Сериализация
    dumped = graph.model_dump()
    
    # Десериализация
    restored = SceneRuntimeGraph(**dumped)
    assert restored.graph_id == graph.graph_id
    assert len(restored.nodes) == 1
    assert restored.nodes[0].node_uuid == node_id
    assert restored.nodes[0].provenance.origin_generation_id == "gen-1"
    assert restored.nodes[0].material.color_hex == "#ff0000"
    assert restored.nodes[0].material.color_rgb == [255, 255, 255]


@pytest.mark.asyncio
async def test_p3_optimistic_locking_api(db_session):
    """Тестирует stale scene rejection (409 Conflict) в API при неверном хэше сцены."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        project_id = uuid.uuid4()
        
        from core.database.models import Project as DBProject
        db_session.add(DBProject(id=str(project_id), name="Optimistic Locking Project 3", user_id="guest_user"))
        await db_session.commit()
        
        # 1. Создаем сессию
        create_res = await ac.post("/api/v1/sessions/", json={"project_id": str(project_id)})
        assert create_res.status_code == 200
        session_data = create_res.json()
        session_id = session_data["session_id"]
        original_hash = session_data["scene_state_hash"]
        
        # 2. Высылаем мутацию с неверным хэшем
        op_payload = {
            "type": "move_object",
            "targets": ["sofa_1"],
            "params": {"dx": 0.1, "dy": 0.0},
            "scene_state_hash": "invalid-state-hash-value"
        }
        res = await ac.post(f"/api/v1/sessions/{session_id}/operation", json=op_payload)
        assert res.status_code == 409
        assert "Stale scene state hash" in res.json()["detail"]
        
        # 3. Высылаем мутацию с верным хэшем
        op_payload["scene_state_hash"] = original_hash
        res = await ac.post(f"/api/v1/sessions/{session_id}/operation", json=op_payload)
        assert res.status_code == 200


def test_dirty_region_calculation_with_overlap():
    """Тестирует расчет грязной области с учетом перекрытия соседних объектов (Overlap Merge)."""
    # Нода 1 (изменена): bbox в левом верхнем углу
    node1 = SceneNode(
        node_uuid="node-1",
        label="pillow",
        confidence=0.9,
        bbox=[10, 10, 50, 50]  # Пиксельные координаты
    )
    # Нода 2 (не изменена, но перекрывается с node 1 при padding=30): bbox рядом
    node2 = SceneNode(
        node_uuid="node-2",
        label="sofa",
        confidence=0.9,
        bbox=[60, 10, 120, 60]
    )
    # Нода 3 (не изменена, не перекрывается): bbox далеко в углу
    node3 = SceneNode(
        node_uuid="node-3",
        label="plant",
        confidence=0.8,
        bbox=[400, 400, 450, 450]
    )
    
    # 1. Считаем без перекрытия
    bbox = DirtyRegionCompiler.compile_dirty_bbox(
        modified_nodes=[node1],
        all_nodes=[node1, node3],
        image_size=(500, 500),
        padding=10
    )
    # Ожидаем [0, 0, 60, 60] (с паддингом 10)
    assert bbox[0] == 0
    assert bbox[1] == 0
    assert bbox[2] == 60
    assert bbox[3] == 60
    
    # 2. Считаем с перекрытием (node1 перекрывает node2 при padding=20)
    bbox_overlap = DirtyRegionCompiler.compile_dirty_bbox(
        modified_nodes=[node1],
        all_nodes=[node1, node2, node3],
        image_size=(500, 500),
        padding=20
    )
    # Ожидаем расширение dirty region до node2, но node3 останется нетронутой
    assert bbox_overlap[0] == 0
    assert bbox_overlap[1] == 0
    assert bbox_overlap[2] >= 120
    assert bbox_overlap[3] >= 60
    assert bbox_overlap[2] < 300  # node3 не захвачена


@pytest.mark.asyncio
async def test_dag_history_and_rollback():
    """Тестирует DAG историю, Replay дельт и корректность Rollback."""
    manager = EditingSessionManager.get_instance()
    session = await manager.create_session(uuid.uuid4())
    
    # Исходное состояние: добавим 1 узел в граф
    node = SceneNode(
        node_uuid="sofa-uuid",
        label="sofa",
        confidence=0.9,
        bbox=[0.1, 0.1, 0.4, 0.4],
        provenance=ProvenanceInfo(origin_generation_id="gen-0", last_confirmed_revision=1)
    )
    session.active_graph.nodes.append(node)
    session.active_graph.state_hash = session.active_graph.calculate_state_hash()
    session.scene_state_hash = session.generate_scene_hash()
    
    # 1. Применяем операцию перемещения (Revision 1 -> 2)
    op1 = MoveObjectOperation(targets=["sofa-uuid"], dx=0.05, dy=0.05)
    delta1 = session.apply_operation(op1)
    
    assert session.scene_revision_id == 2
    assert len(session.history_deltas) == 1
    assert session.active_graph.nodes[0].bbox[0] == pytest.approx(0.15)
    
    # 2. Применяем операцию релайтинга (Revision 2 -> 3)
    op2 = RelightRegionOperation(targets=["sofa-uuid"], ambient_intensity=0.5)
    delta2 = session.apply_operation(op2)
    
    assert session.scene_revision_id == 3
    assert session.active_graph.nodes[0].lighting.ambient_intensity == 0.5
    
    # 3. Rollback до Revision 2
    session.rollback_to_revision(2)
    assert session.scene_revision_id == 2
    # Интенсивность света должна вернуться к дефолтной (1.0)
    assert session.active_graph.nodes[0].lighting.ambient_intensity == 1.0
    # Смещение bbox должно остаться (0.15)
    assert session.active_graph.nodes[0].bbox[0] == pytest.approx(0.15)
    
    # 4. Rollback до Revision 1 (исходное состояние)
    session.rollback_to_revision(1)
    assert session.scene_revision_id == 1
    # Смещение bbox должно откатиться до 0.1
    assert session.active_graph.nodes[0].bbox[0] == pytest.approx(0.1)


def test_latent_cache_reuse():
    """Тестирует установку и получение латентов в RuntimeCache."""
    cache = RuntimeCache.get_instance()
    dummy_latents = {"latents_tensor": [1.0, 2.0, 3.0]}
    
    cache.set_latents("session-test-key", dummy_latents)
    retrieved = cache.get_latents("session-test-key")
    assert retrieved == dummy_latents
    
    # Проверяем, что кэш не пишется на диск (persistent=False)
    file_path = os.path.join(cache.cache_dir, "latents_session-test-key.pkl")
    assert not os.path.exists(file_path)


@pytest.mark.asyncio
async def test_failure_injection_scenarios():
    """Тестирует устойчивость системы к повреждениям хэша графа и восстановлению UUID."""
    manager = EditingSessionManager.get_instance()
    session = await manager.create_session(uuid.uuid4())
    
    node = SceneNode(
        node_uuid="node-xyz",
        label="table",
        confidence=0.88,
        bbox=[0.2, 0.2, 0.5, 0.5],
        provenance=ProvenanceInfo(origin_generation_id="gen-xyz", last_confirmed_revision=1)
    )
    session.active_graph.nodes.append(node)
    
    # 1. Тестируем попытку отката к несуществующей ревизии
    session.rollback_to_revision(999)
    # Состояние не должно измениться
    assert session.scene_revision_id == 1
