import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, List
from pydantic import BaseModel, Field
from core.router.scene_specification import TargetScene, SceneObject, MaterialElement, SpatialAnchorV2, Vector3D, Rotation3D

class BaseCommand(BaseModel, ABC):
    command_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    command_type: str
    
    @abstractmethod
    def execute(self, scene: TargetScene) -> TargetScene:
        """Applies the change to the TargetScene."""
        pass
        
    @abstractmethod
    def undo(self, scene: TargetScene, original_scene: TargetScene) -> TargetScene:
        """Reverts the change to the TargetScene based on the original scene state."""
        pass

class ReplaceObjectCommand(BaseCommand):
    command_type: str = "replace_object"
    object_id: str
    new_object_type: str
    new_material: Optional[MaterialElement] = None
    
    def execute(self, scene: TargetScene) -> TargetScene:
        for obj in scene.objects:
            if obj.id == self.object_id:
                obj.object_type = self.new_object_type
                obj.material = self.new_material
                obj.action_required = "replace"
        return scene
        
    def undo(self, scene: TargetScene, original_scene: TargetScene) -> TargetScene:
        orig_obj = next((o for o in original_scene.objects if o.id == self.object_id), None)
        for obj in scene.objects:
            if obj.id == self.object_id and orig_obj:
                obj.object_type = orig_obj.object_type
                obj.material = orig_obj.material
                obj.action_required = orig_obj.action_required
        return scene

class RecolorObjectCommand(BaseCommand):
    command_type: str = "recolor_object"
    object_id: str
    new_color: str
    
    def execute(self, scene: TargetScene) -> TargetScene:
        for obj in scene.objects:
            if obj.id == self.object_id:
                obj.color = self.new_color
                obj.action_required = "recolor"
        return scene
        
    def undo(self, scene: TargetScene, original_scene: TargetScene) -> TargetScene:
        orig_obj = next((o for o in original_scene.objects if o.id == self.object_id), None)
        for obj in scene.objects:
            if obj.id == self.object_id and orig_obj:
                obj.color = orig_obj.color
                obj.action_required = orig_obj.action_required
        return scene

class RestyleObjectCommand(BaseCommand):
    command_type: str = "restyle_object"
    object_id: str
    new_material: MaterialElement
    
    def execute(self, scene: TargetScene) -> TargetScene:
        for obj in scene.objects:
            if obj.id == self.object_id:
                obj.material = self.new_material
                obj.action_required = "restyle"
        return scene
        
    def undo(self, scene: TargetScene, original_scene: TargetScene) -> TargetScene:
        orig_obj = next((o for o in original_scene.objects if o.id == self.object_id), None)
        for obj in scene.objects:
            if obj.id == self.object_id and orig_obj:
                obj.material = orig_obj.material
                obj.action_required = orig_obj.action_required
        return scene

class RemoveObjectCommand(BaseCommand):
    command_type: str = "remove_object"
    object_id: str
    
    def execute(self, scene: TargetScene) -> TargetScene:
        for obj in scene.objects:
            if obj.id == self.object_id:
                obj.action_required = "remove"
        return scene
        
    def undo(self, scene: TargetScene, original_scene: TargetScene) -> TargetScene:
        orig_obj = next((o for o in original_scene.objects if o.id == self.object_id), None)
        for obj in scene.objects:
            if obj.id == self.object_id and orig_obj:
                obj.action_required = orig_obj.action_required
        return scene

class AddObjectCommand(BaseCommand):
    command_type: str = "add_object"
    object_id: str
    object_type: str
    color: Optional[str] = None
    material: Optional[MaterialElement] = None
    spatial_anchor: Optional[SpatialAnchorV2] = None
    
    def execute(self, scene: TargetScene) -> TargetScene:
        # Check if already added
        if not any(o.id == self.object_id for o in scene.objects):
            scene.objects.append(SceneObject(
                id=self.object_id,
                object_type=self.object_type,
                color=self.color,
                material=self.material,
                action_required="add",
                spatial_anchor=self.spatial_anchor
            ))
        return scene
        
    def undo(self, scene: TargetScene, original_scene: TargetScene) -> TargetScene:
        scene.objects = [o for o in scene.objects if o.id != self.object_id]
        return scene

class MoveObjectCommand(BaseCommand):
    command_type: str = "move_object"
    object_id: str
    delta_x: float
    delta_y: float
    delta_z: float
    
    def execute(self, scene: TargetScene) -> TargetScene:
        for obj in scene.objects:
            if obj.id == self.object_id:
                obj.action_required = "move"
                if not obj.spatial_anchor:
                    obj.spatial_anchor = SpatialAnchorV2()
                if not obj.spatial_anchor.position_3d:
                    obj.spatial_anchor.position_3d = Vector3D(x=0, y=0, z=0)
                obj.spatial_anchor.position_3d.x += self.delta_x
                obj.spatial_anchor.position_3d.y += self.delta_y
                obj.spatial_anchor.position_3d.z += self.delta_z
        return scene
        
    def undo(self, scene: TargetScene, original_scene: TargetScene) -> TargetScene:
        orig_obj = next((o for o in original_scene.objects if o.id == self.object_id), None)
        for obj in scene.objects:
            if obj.id == self.object_id and orig_obj:
                obj.spatial_anchor = orig_obj.spatial_anchor
                obj.action_required = orig_obj.action_required
        return scene

class RotateObjectCommand(BaseCommand):
    command_type: str = "rotate_object"
    object_id: str
    yaw: float
    pitch: float = 0.0
    roll: float = 0.0
    
    def execute(self, scene: TargetScene) -> TargetScene:
        for obj in scene.objects:
            if obj.id == self.object_id:
                obj.action_required = "rotate"
                if not obj.spatial_anchor:
                    obj.spatial_anchor = SpatialAnchorV2()
                if not obj.spatial_anchor.rotation_3d:
                    obj.spatial_anchor.rotation_3d = Rotation3D()
                obj.spatial_anchor.rotation_3d.yaw += self.yaw
                obj.spatial_anchor.rotation_3d.pitch += self.pitch
                obj.spatial_anchor.rotation_3d.roll += self.roll
        return scene
        
    def undo(self, scene: TargetScene, original_scene: TargetScene) -> TargetScene:
        orig_obj = next((o for o in original_scene.objects if o.id == self.object_id), None)
        for obj in scene.objects:
            if obj.id == self.object_id and orig_obj:
                obj.spatial_anchor = orig_obj.spatial_anchor
                obj.action_required = orig_obj.action_required
        return scene

class RelightObjectCommand(BaseCommand):
    command_type: str = "relight_object"
    object_id: str
    intensity: float
    color: Optional[str] = None
    
    def execute(self, scene: TargetScene) -> TargetScene:
        for obj in scene.objects:
            if obj.id == self.object_id:
                obj.action_required = "relight"
                # Represent relighting in color field
                if self.color:
                    obj.color = f"lit with {self.color} light"
        return scene
        
    def undo(self, scene: TargetScene, original_scene: TargetScene) -> TargetScene:
        orig_obj = next((o for o in original_scene.objects if o.id == self.object_id), None)
        for obj in scene.objects:
            if obj.id == self.object_id and orig_obj:
                obj.color = orig_obj.color
                obj.action_required = orig_obj.action_required
        return scene

class ApplyStyleCommand(BaseCommand):
    command_type: str = "apply_style"
    style_name: str
    
    def execute(self, scene: TargetScene) -> TargetScene:
        scene.style = self.style_name
        return scene
        
    def undo(self, scene: TargetScene, original_scene: TargetScene) -> TargetScene:
        scene.style = original_scene.style
        return scene

# Factory helper to reconstruct commands from payload dicts
def deserialize_command(data: dict) -> BaseCommand:
    ctype = data.get("command_type")
    if ctype == "replace_object":
        return ReplaceObjectCommand(**data)
    elif ctype == "recolor_object":
        return RecolorObjectCommand(**data)
    elif ctype == "restyle_object":
        return RestyleObjectCommand(**data)
    elif ctype == "remove_object":
        return RemoveObjectCommand(**data)
    elif ctype == "add_object":
        return AddObjectCommand(**data)
    elif ctype == "move_object":
        return MoveObjectCommand(**data)
    elif ctype == "rotate_object":
        return RotateObjectCommand(**data)
    elif ctype == "relight_object":
        return RelightObjectCommand(**data)
    elif ctype == "apply_style":
        return ApplyStyleCommand(**data)
    else:
        raise ValueError(f"Unknown command type: {ctype}")
