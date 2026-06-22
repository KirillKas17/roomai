from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from core.router.scene_specification import CurrentScene, TargetScene, MaterialElement, SpatialAnchorV2

class DeltaOperation(str, Enum):
    ADD = "add"
    REMOVE = "remove"
    REPLACE = "replace"
    RECOLOR = "recolor"
    RESTYLE = "restyle"
    MOVE = "move"
    ROTATE = "rotate"
    RELIGHT = "relight"
    PRESERVE = "preserve"

class DeltaOperationType(str, Enum):
    REPLACE = "replace"
    RECOLOR = "recolor"
    RESTYLE = "restyle"
    MOVE = "move"
    ROTATE = "rotate"
    RELIGHT = "relight"
    ADD = "add"
    REMOVE = "remove"

class BaseDeltaOperation(BaseModel):
    op_type: DeltaOperationType
    params: Dict[str, Any] = Field(default_factory=dict)

class ObjectDelta(BaseModel):
    object_id: str
    object_type: str
    operation: DeltaOperation = DeltaOperation.PRESERVE  # Для обратной совместимости
    operations: List[BaseDeltaOperation] = Field(default_factory=list)
    from_material: Optional[MaterialElement] = None
    to_material: Optional[MaterialElement] = None
    from_color: Optional[str] = None
    to_color: Optional[str] = None
    from_anchor: Optional[SpatialAnchorV2] = None
    to_anchor: Optional[SpatialAnchorV2] = None

class SceneDelta(BaseModel):
    room_type_changed: bool = False
    style_changed: bool = False
    target_style: str
    architecture_deltas: Dict[str, str] = Field(default_factory=dict)
    object_deltas: List[ObjectDelta] = Field(default_factory=list)
    
    # Глобальные метаданные для полной изоляции рендереров
    room_type: str = "living_room"
    constraints: Dict[str, Any] = Field(default_factory=dict)
    architecture: Dict[str, str] = Field(default_factory=dict)
    materials: List[Dict[str, Any]] = Field(default_factory=list)
    lighting: Dict[str, Any] = Field(default_factory=dict)
    camera: Dict[str, Any] = Field(default_factory=dict)
    quality_level: str = "premium"

class DeltaEngine:
    @staticmethod
    def calculate(current: CurrentScene, target: TargetScene, spec: Any = None) -> SceneDelta:
        room_type_changed = current.room_type != target.room_type
        style_changed = True
        
        # Architecture diff
        arch_deltas = {}
        for key, target_val in target.architecture.items():
            current_val = current.architecture.get(key)
            if current_val != target_val:
                arch_deltas[key] = f"from {current_val} to {target_val}"
                
        # Objects diff
        current_map = {obj.id: obj for obj in current.objects}
        target_map = {obj.id: obj for obj in target.objects}
        
        object_deltas = []
        
        # 1. Check for removed or modified objects
        for obj_id, curr_obj in current_map.items():
            if obj_id not in target_map:
                # Object was removed
                ops = [BaseDeltaOperation(op_type=DeltaOperationType.REMOVE)]
                object_deltas.append(ObjectDelta(
                    object_id=obj_id,
                    object_type=curr_obj.object_type,
                    operation=DeltaOperation.REMOVE,
                    operations=ops
                ))
            else:
                target_obj = target_map[obj_id]
                ops = []
                
                # Check recolor / restyle / replace
                color_changed = curr_obj.color != target_obj.color
                material_changed = curr_obj.material != target_obj.material
                type_changed = curr_obj.object_type != target_obj.object_type
                
                # Поатрибутный анализ изменений
                if type_changed:
                    ops.append(BaseDeltaOperation(op_type=DeltaOperationType.REPLACE))
                if color_changed:
                    ops.append(BaseDeltaOperation(op_type=DeltaOperationType.RECOLOR, params={"to_color": target_obj.color}))
                if material_changed:
                    ops.append(BaseDeltaOperation(op_type=DeltaOperationType.RESTYLE, params={"to_material": target_obj.material.model_dump() if target_obj.material else None}))
                
                # Check spatial changes (move/rotate)
                if curr_obj.spatial_anchor and target_obj.spatial_anchor:
                    curr_pos = curr_obj.spatial_anchor.position_3d
                    targ_pos = target_obj.spatial_anchor.position_3d
                    if curr_pos and targ_pos and (curr_pos.x != targ_pos.x or curr_pos.y != targ_pos.y or curr_pos.z != targ_pos.z):
                        ops.append(BaseDeltaOperation(op_type=DeltaOperationType.MOVE))
                    
                    curr_rot = curr_obj.spatial_anchor.rotation_3d
                    targ_rot = target_obj.spatial_anchor.rotation_3d
                    if curr_rot and targ_rot and (curr_rot.pitch != targ_rot.pitch or curr_rot.yaw != targ_rot.yaw or curr_rot.roll != targ_rot.roll):
                        ops.append(BaseDeltaOperation(op_type=DeltaOperationType.ROTATE))
                
                # Совместимость: определяем primary operation для обратной совместимости
                primary_op = DeltaOperation.PRESERVE
                if ops:
                    types = [o.op_type for o in ops]
                    if DeltaOperationType.REPLACE in types:
                        primary_op = DeltaOperation.REPLACE
                    elif DeltaOperationType.RECOLOR in types:
                        primary_op = DeltaOperation.RECOLOR
                    elif DeltaOperationType.RESTYLE in types:
                        primary_op = DeltaOperation.RESTYLE
                    else:
                        primary_op = DeltaOperation(ops[0].op_type.value)
                else:
                    # Fallback check for action_required if properties didn't change but action was set
                    if target_obj.action_required:
                        try:
                            primary_op = DeltaOperation(target_obj.action_required)
                            ops.append(BaseDeltaOperation(op_type=DeltaOperationType(target_obj.action_required)))
                        except ValueError:
                            pass
                
                object_deltas.append(ObjectDelta(
                    object_id=obj_id,
                    object_type=curr_obj.object_type,
                    operation=primary_op,
                    operations=ops,
                    from_material=curr_obj.material,
                    to_material=target_obj.material,
                    from_color=curr_obj.color,
                    to_color=target_obj.color,
                    from_anchor=curr_obj.spatial_anchor,
                    to_anchor=target_obj.spatial_anchor
                ))
                
        # 2. Check for added objects
        for obj_id, target_obj in target_map.items():
            if obj_id not in current_map:
                ops = [BaseDeltaOperation(op_type=DeltaOperationType.ADD)]
                object_deltas.append(ObjectDelta(
                    object_id=obj_id,
                    object_type=target_obj.object_type,
                    operation=DeltaOperation.ADD,
                    operations=ops,
                    to_material=target_obj.material,
                    to_color=target_obj.color,
                    to_anchor=target_obj.spatial_anchor
                ))
                
        # Extract metadata from spec if provided
        room_type = "living_room"
        constraints = {}
        architecture = target.architecture.copy()
        materials = []
        lighting = {}
        camera = {}
        quality_level = "premium"
        
        if spec:
            room_type = spec.room_type.value if hasattr(spec.room_type, "value") else str(spec.room_type)
            constraints = spec.constraints.model_dump() if hasattr(spec.constraints, "model_dump") else spec.constraints
            architecture = spec.architecture
            materials = [m.model_dump() if hasattr(m, "model_dump") else m for m in spec.materials]
            lighting = spec.lighting.model_dump() if hasattr(spec.lighting, "model_dump") else spec.lighting
            camera = spec.camera.model_dump() if hasattr(spec.camera, "model_dump") else spec.camera
            quality_level = spec.quality_level
            
        return SceneDelta(
            room_type_changed=room_type_changed,
            style_changed=style_changed,
            target_style=target.style,
            architecture_deltas=arch_deltas,
            object_deltas=object_deltas,
            room_type=room_type,
            constraints=constraints,
            architecture=architecture,
            materials=materials,
            lighting=lighting,
            camera=camera,
            quality_level=quality_level
        )
