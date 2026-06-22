from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

class SceneType(str, Enum):
    FULL_REDESIGN = "full_redesign"
    PARTIAL_REDESIGN = "partial_redesign"
    REPLACE_OBJECT = "replace_object"
    RECOLOR = "recolor"
    FURNITURE_UPGRADE = "furniture_upgrade"
    OBJECT_REMOVAL = "object_removal"

class RoomType(str, Enum):
    BEDROOM = "bedroom"
    KIDS_BEDROOM = "kids_bedroom"
    LIVING_ROOM = "living_room"
    DINING_ROOM = "dining_room"
    KITCHEN = "kitchen"
    OFFICE = "office"
    BATHROOM = "bathroom"
    OTHER = "other"

class MaterialElement(BaseModel):
    name: str = Field(..., description="Название материала, например, 'light oak'")
    application: Optional[str] = Field(None, description="Где применяется, например, 'floor'")
    finish: Optional[str] = Field(None, description="Тип отделки, например, 'oiled'")

class LightingConfiguration(BaseModel):
    profile_name: str = Field(..., description="Профиль освещения, например, 'diffused_daylight'")
    primary_source: Optional[str] = Field(None, description="Главный источник света, например, 'large window'")
    temperature_kelvin: int = Field(3200, description="Цветовая температура освещения")
    mood: str = Field("airy", description="Эмоциональный окрас: 'cozy', 'dramatic'")

class CameraConfiguration(BaseModel):
    shot_type: str = Field("wide_angle", description="Тип кадра: 'wide_angle', 'close_up'")
    lens: str = Field("tilt_shift", description="Объектив, например, '35mm tilt-shift lens'")
    perspective: str = Field("eye_level", description="Ракурс камеры")

class GeometryConstraintsV2(BaseModel):
    preserve_ceiling: bool = True
    preserve_furniture_positions: bool = True
    preserve_perspective_lines: bool = True
    preserve_depth_relationships: bool = True
    preserve_room_scale: bool = True
    preserve_wall_alignment: bool = True
    preserve_floor_continuity: bool = True

class BoundingBox2D(BaseModel):
    xmin: float
    ymin: float
    xmax: float
    ymax: float

class Vector3D(BaseModel):
    x: float
    y: float
    z: float

class Rotation3D(BaseModel):
    pitch: float = 0.0
    yaw: float = 0.0
    roll: float = 0.0

class SpatialAnchorV2(BaseModel):
    bbox_2d: Optional[BoundingBox2D] = None
    segmentation_mask_key: Optional[str] = None
    position_3d: Optional[Vector3D] = None
    rotation_3d: Optional[Rotation3D] = None
    dimensions_3d: Optional[Vector3D] = None
    snap_surface: str = "floor"  # 'floor', 'wall', 'ceiling', 'tabletop'
    bounding_volume_collision: List[Vector3D] = Field(default_factory=list)
    relative_position: Optional[str] = None

class SceneObject(BaseModel):
    id: str = Field(..., description="UUID объекта")
    object_type: str = Field(..., description="Тип объекта: 'sofa', 'bed'")
    color: Optional[str] = None
    material: Optional[MaterialElement] = None
    action_required: Optional[str] = None  # 'keep', 'replace', 'recolor', 'remove', 'move', 'rotate', 'restyle', 'relight', 'add'
    spatial_anchor: Optional[SpatialAnchorV2] = None

class CurrentScene(BaseModel):
    room_type: str
    architecture: Dict[str, str] = Field(default_factory=dict)
    materials: List[MaterialElement] = Field(default_factory=list)
    objects: List[SceneObject] = Field(default_factory=list)
    camera: CameraConfiguration

class TargetScene(BaseModel):
    style: str
    room_type: str
    architecture: Dict[str, str] = Field(default_factory=dict)
    materials: List[MaterialElement] = Field(default_factory=list)
    objects: List[SceneObject] = Field(default_factory=list)

# Command Log & CQRS
class CommandType(str, Enum):
    MOVE_OBJECT = "move_object"
    REPLACE_OBJECT = "replace_object"
    APPLY_STYLE = "apply_style"
    RECOLOR_OBJECT = "recolor_object"

class BaseCommand(BaseModel):
    command_type: CommandType
    payload: Dict[str, Any] = Field(default_factory=dict)

class CommandLog(BaseModel):
    commands: List[BaseCommand] = Field(default_factory=list)
    active_index: int = -1

class RevisionNode(BaseModel):
    node_id: str
    parent_id: Optional[str] = None
    command_index: int
    timestamp: float

class RevisionDAG(BaseModel):
    nodes: Dict[str, RevisionNode] = Field(default_factory=dict)
    current_node_id: Optional[str] = None

class SceneSpecification(BaseModel):
    scene_type: SceneType
    room_type: RoomType
    style: str
    design_goal: str
    
    # Слои спецификации сцены
    architecture: Dict[str, str] = Field(default_factory=dict)
    materials: List[MaterialElement] = Field(default_factory=list)
    lighting: LightingConfiguration
    furniture: List[SceneObject] = Field(default_factory=list)
    decor: List[str] = Field(default_factory=list)
    
    # Ограничения и настройки кадра
    constraints: GeometryConstraintsV2 = Field(default_factory=GeometryConstraintsV2)
    camera: CameraConfiguration = Field(default_factory=CameraConfiguration)
    quality_level: str = "premium"
    
    # Исходная и целевая сцены
    current_scene: Optional[CurrentScene] = None
    target_scene: Optional[TargetScene] = None
    command_log: CommandLog = Field(default_factory=CommandLog)
    revision_dag: RevisionDAG = Field(default_factory=RevisionDAG)
