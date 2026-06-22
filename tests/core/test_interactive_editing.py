import uuid
import pytest
from httpx import AsyncClient, ASGITransport

from main import app
from core.router.scene_specification import (
    CurrentScene, TargetScene, SceneObject, MaterialElement, SpatialAnchorV2, BoundingBox2D, Vector3D
)
from core.router.commands import (
    ReplaceObjectCommand, RecolorObjectCommand, RestyleObjectCommand, RemoveObjectCommand,
    AddObjectCommand, MoveObjectCommand, RotateObjectCommand, RelightObjectCommand, ApplyStyleCommand
)
from core.router.projection_engine import SceneProjectionEngine
from core.router.delta_engine import DeltaEngine, DeltaOperation
from core.events.dispatcher import register_task_session, get_session_for_task

@pytest.fixture
def mock_current_scene() -> CurrentScene:
    return CurrentScene(
        room_type="living_room",
        architecture={"walls": "plaster", "floor": "oak wood"},
        materials=[MaterialElement(name="oak wood", application="floor")],
        objects=[
            SceneObject(
                id="sofa_001",
                object_type="sofa",
                color="grey",
                material=MaterialElement(name="fabric"),
                spatial_anchor=SpatialAnchorV2(
                    bbox_2d=BoundingBox2D(xmin=10, ymin=20, xmax=100, ymax=200),
                    position_3d=Vector3D(x=1.0, y=0.5, z=0.0)
                )
            ),
            SceneObject(
                id="coffee_table_001",
                object_type="coffee table",
                color="brown",
                material=MaterialElement(name="wood"),
                spatial_anchor=SpatialAnchorV2(
                    bbox_2d=BoundingBox2D(xmin=50, ymin=50, xmax=80, ymax=80),
                    position_3d=Vector3D(x=2.0, y=0.5, z=0.0)
                )
            )
        ],
        camera={"shot_type": "wide_angle", "lens": "35mm", "perspective": "eye_level"}
    )

def test_command_execution_and_undo(mock_current_scene):
    # Initialize TargetScene from current
    target = TargetScene(
        style="warm_modern",
        room_type=mock_current_scene.room_type,
        architecture=mock_current_scene.architecture.copy(),
        materials=mock_current_scene.materials.copy(),
        objects=[obj.model_copy(deep=True) for obj in mock_current_scene.objects]
    )

    # 1. ReplaceObjectCommand
    cmd_replace = ReplaceObjectCommand(object_id="sofa_001", new_object_type="leather armchair", new_material=MaterialElement(name="brown leather"))
    target = cmd_replace.execute(target)
    sofa = next(o for o in target.objects if o.id == "sofa_001")
    assert sofa.object_type == "leather armchair"
    assert sofa.material.name == "brown leather"
    assert sofa.action_required == "replace"

    target = cmd_replace.undo(target, target_scene_from_current(mock_current_scene))
    sofa = next(o for o in target.objects if o.id == "sofa_001")
    assert sofa.object_type == "sofa"
    assert sofa.material.name == "fabric"

    # 2. RecolorObjectCommand
    cmd_recolor = RecolorObjectCommand(object_id="sofa_001", new_color="emerald green")
    target = cmd_recolor.execute(target)
    sofa = next(o for o in target.objects if o.id == "sofa_001")
    assert sofa.color == "emerald green"
    assert sofa.action_required == "recolor"

    target = cmd_recolor.undo(target, target_scene_from_current(mock_current_scene))
    sofa = next(o for o in target.objects if o.id == "sofa_001")
    assert sofa.color == "grey"

    # 3. RestyleObjectCommand
    cmd_restyle = RestyleObjectCommand(object_id="sofa_001", new_material=MaterialElement(name="velvet"))
    target = cmd_restyle.execute(target)
    sofa = next(o for o in target.objects if o.id == "sofa_001")
    assert sofa.material.name == "velvet"
    assert sofa.action_required == "restyle"

    # 4. RemoveObjectCommand
    cmd_remove = RemoveObjectCommand(object_id="coffee_table_001")
    target = cmd_remove.execute(target)
    table = next(o for o in target.objects if o.id == "coffee_table_001")
    assert table.action_required == "remove"

    # 5. AddObjectCommand
    cmd_add = AddObjectCommand(object_id="lamp_001", object_type="floor lamp", color="black")
    target = cmd_add.execute(target)
    assert any(o.id == "lamp_001" for o in target.objects)
    lamp = next(o for o in target.objects if o.id == "lamp_001")
    assert lamp.color == "black"
    assert lamp.action_required == "add"

    # 6. MoveObjectCommand
    cmd_move = MoveObjectCommand(object_id="sofa_001", delta_x=0.5, delta_y=0.0, delta_z=0.1)
    target = cmd_move.execute(target)
    sofa = next(o for o in target.objects if o.id == "sofa_001")
    assert sofa.spatial_anchor.position_3d.x == 1.5
    assert sofa.action_required == "move"

    # 7. RotateObjectCommand
    cmd_rotate = RotateObjectCommand(object_id="sofa_001", yaw=45.0)
    target = cmd_rotate.execute(target)
    sofa = next(o for o in target.objects if o.id == "sofa_001")
    assert sofa.spatial_anchor.rotation_3d.yaw == 45.0
    assert sofa.action_required == "rotate"

    # 8. RelightObjectCommand
    cmd_relight = RelightObjectCommand(object_id="sofa_001", intensity=1.5, color="warm yellow")
    target = cmd_relight.execute(target)
    sofa = next(o for o in target.objects if o.id == "sofa_001")
    assert sofa.action_required == "relight"
    assert "warm yellow" in sofa.color

    # 9. ApplyStyleCommand
    cmd_style = ApplyStyleCommand(style_name="scandinavian")
    target = cmd_style.execute(target)
    assert target.style == "scandinavian"


def test_delta_engine(mock_current_scene):
    # Setup Target Scene with some differences
    target = target_scene_from_current(mock_current_scene)

    # Restyle sofa
    target.objects[0].material = MaterialElement(name="velvet")
    target.objects[0].action_required = "restyle"

    # Remove coffee table
    target.objects[1].action_required = "remove"

    # Add new plant object
    target.objects.append(SceneObject(
        id="plant_001",
        object_type="indoor plant",
        color="green",
        action_required="add"
    ))

    delta = DeltaEngine.calculate(mock_current_scene, target)
    assert delta.style_changed is True
    assert delta.target_style == "warm_modern"

    sofa_delta = next(d for d in delta.object_deltas if d.object_id == "sofa_001")
    assert sofa_delta.operation == DeltaOperation.RESTYLE
    assert sofa_delta.to_material.name == "velvet"

    table_delta = next(d for d in delta.object_deltas if d.object_id == "coffee_table_001")
    assert table_delta.operation == DeltaOperation.REMOVE

    plant_delta = next(d for d in delta.object_deltas if d.object_id == "plant_001")
    assert plant_delta.operation == DeltaOperation.ADD
    assert plant_delta.object_type == "indoor plant"


def test_scene_projection_engine(mock_current_scene):
    # Define a log of commands
    commands_list = [
        {
            "command_type": "recolor_object",
            "object_id": "sofa_001",
            "new_color": "crimson red"
        },
        {
            "command_type": "remove_object",
            "object_id": "coffee_table_001"
        }
    ]

    # Project with active_index = 0 (only recolor)
    target_0 = SceneProjectionEngine.project(mock_current_scene, commands_list, active_index=0)
    sofa = next(o for o in target_0.objects if o.id == "sofa_001")
    assert sofa.color == "crimson red"

    # Table should still be present without remove action
    table = next(o for o in target_0.objects if o.id == "coffee_table_001")
    assert table.action_required != "remove"

    # Project with active_index = 1 (both commands)
    target_1 = SceneProjectionEngine.project(mock_current_scene, commands_list, active_index=1)
    table = next(o for o in target_1.objects if o.id == "coffee_table_001")
    assert table.action_required == "remove"


def target_scene_from_current(current: CurrentScene) -> TargetScene:
    return TargetScene(
        style="warm_modern",
        room_type=current.room_type,
        architecture=current.architecture.copy(),
        materials=current.materials.copy(),
        objects=[obj.model_copy(deep=True) for obj in current.objects]
    )


def test_event_dispatcher_routing():
    task_id = str(uuid.uuid4())
    session_id = str(uuid.uuid4())

    register_task_session(task_id, session_id)
    assert get_session_for_task(task_id) == session_id


@pytest.mark.asyncio
async def test_api_interactive_endpoints(db_session):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        project_id = str(uuid.uuid4())

        from core.database.models import Project as DBProject
        db_session.add(DBProject(id=project_id, name="Interactive Editing Project", user_id="guest_user"))
        await db_session.commit()

        # 1. Create session
        res = await ac.post("/api/v1/sessions/", json={"project_id": project_id})
        assert res.status_code == 200
        session_data = res.json()
        assert "session_id" in session_data
        session_id = session_data["session_id"]

        # Mock add node to session's active graph to check select-object click detection
        from core.generation.session_manager import EditingSessionManager
        manager = EditingSessionManager.get_instance()
        session = await manager.get_session(uuid.UUID(session_id))
        assert session is not None

        from core.scene_analysis.scene_graph import SceneNode
        session.active_graph.nodes.append(SceneNode(
            node_uuid="node_123",
            label="sofa",
            confidence=0.9,
            bbox=[10, 20, 100, 200]
        ))
        session.scene_state_hash = session.generate_scene_hash()
        from core.database.repositories.session_repository import SessionRepository
        repo = SessionRepository(db_session)
        await repo.update(session)

        # 2. POST /sessions/{id}/select-object (by coordinates)
        res = await ac.post(
            f"/api/v1/sessions/{session_id}/select-object",
            json={"click_x": 50, "click_y": 100}
        )
        assert res.status_code == 200
        session_data = res.json()
        assert session_data["selected_object_id"] == "node_123"

        # 3. POST /sessions/{id}/select-object (by ID)
        res = await ac.post(
            f"/api/v1/sessions/{session_id}/select-object",
            json={"object_id": "coffee_table_999"}
        )
        assert res.status_code == 200
        session_data = res.json()
        assert session_data["selected_object_id"] == "coffee_table_999"

        # 4. POST /sessions/{id}/command (Add recolor command)
        res = await ac.post(
            f"/api/v1/sessions/{session_id}/command",
            json={
                "command_type": "recolor_object",
                "payload": {
                    "object_id": "node_123",
                    "new_color": "azure blue"
                }
            }
        )
        assert res.status_code == 200
        session_data = res.json()
        assert len(session_data["pending_operations"]) == 1
        assert session_data["scene_revision_id"] == 1

        # 5. POST /sessions/{id}/command (Add remove command)
        res = await ac.post(
            f"/api/v1/sessions/{session_id}/command",
            json={
                "command_type": "remove_object",
                "payload": {
                    "object_id": "coffee_table_999"
                }
            }
        )
        assert res.status_code == 200
        session_data = res.json()
        assert len(session_data["pending_operations"]) == 2
        assert session_data["scene_revision_id"] == 2

        # 6. POST /sessions/{id}/undo
        res = await ac.post(f"/api/v1/sessions/{session_id}/undo")
        assert res.status_code == 200
        session_data = res.json()
        assert session_data["scene_revision_id"] == 1  # pointer decremented

        # 7. POST /sessions/{id}/redo
        res = await ac.post(f"/api/v1/sessions/{session_id}/redo")
        assert res.status_code == 200
        session_data = res.json()
        assert session_data["scene_revision_id"] == 2  # pointer incremented
