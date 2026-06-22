import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class TaskStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class LifecycleState(str, Enum):
    CREATED = "created"
    QUEUED = "queued"
    COALESCED = "coalesced"
    DEQUEUED = "dequeued"
    VALIDATING = "validating"
    GENERATING = "generating"
    COMPOSITING = "compositing"
    STREAMING = "streaming"
    COMPLETED = "completed"
    SUPERSEDED = "superseded"
    CANCELLED = "cancelled"
    STALE_REJECTED = "stale_rejected"
    FAILED = "failed"


class PreviewStatus(str, Enum):
    STARTED = "started"
    PARTIAL = "partial"
    SUPERSEDED = "superseded"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class TaskType(str, Enum):
    GENERATE = "generate"
    REMAP = "remap"
    ENHANCE = "enhance"
    EDIT = "edit"


class EditMode(str, Enum):
    REMOVE = "remove"
    REPLACE = "replace"
    RECOLOR = "recolor"
    PRESERVE = "preserve"


class ProjectDTO(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str | None = None
    name: str
    description: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class ProjectCreateDTO(BaseModel):
    name: str
    description: str | None = None
    user_id: str | None = None # Required in production


class MaskDTO(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str
    version_id: str | None = None
    path: str
    tool_type: str = "brush"
    resolution: dict[str, int]
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.now)


class PipelineStage(str, Enum):
    IDLE = "idle"
    PREPROCESS = "preprocess"
    PROMPT_PARSE = "prompt_parse"
    PREPARE_DEPTH = "prepare_depth"
    MASK_PREPARE = "mask_prepare"
    GENERATION = "generation"
    POSTPROCESS = "postprocess"
    SAVE_RESULTS = "save_results"
    CREATE_VERSION = "create_version"
    COMPLETE = "complete"


class PromptPlan(BaseModel):
    intent: str
    targets: list[str] = Field(default_factory=list)
    preserve: list[str] = Field(default_factory=list)
    style_keywords: list[str] = Field(default_factory=list)
    reference_path: str | None = None


class ExecutionContext(BaseModel):
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    start_time: datetime = Field(default_factory=datetime.now)
    end_time: datetime | None = None
    current_stage: PipelineStage = PipelineStage.IDLE
    logs: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

class SceneAnalysisDTO(BaseModel):
    room_type: str = "unknown"
    style: str = "unknown"
    scene_type: str = "interior"
    occupancy_type: str = "residential"
    detected_objects: list[dict[str, Any]] = Field(default_factory=list)
    dominant_colors: list[str] = Field(default_factory=list)
    dominant_colors_rgb: list[list[int]] = Field(default_factory=list)
    lighting_type: str = "unknown"
    composition_balance: str = "unknown"
    recommendations: list[str] = Field(default_factory=list)
    finish_score: float = 1.0
    finish_state: str = "empty_finished_room"


class ProductMatchDTO(BaseModel):
    sku: str
    affiliateUrl: str
    title: str
    vendor: str
    price: float
    currency: str = "RUB"
    imageUrl: str
    availability: str = "unknown"
    matchConfidence: float = 0.0


class SmartObjectDTO(BaseModel):
    id: str
    type: str
    label: str
    confidence: float
    bbox: list[float]
    mask: str
    mask_path: str | None = None
    contour: str
    svgPath: str
    svg_path: str | None = None
    editable: bool = True
    provider: str
    createdAt: int
    productMatches: list[ProductMatchDTO] = Field(default_factory=list)


class SmartObjectAnalysisResponse(BaseModel):
    objects: list[SmartObjectDTO]
    provider: str = "gemini+sam2"


class SmartObjectAnalyzeRequest(BaseModel):
    image_id: str | None = None
    image_path: str | None = None
    image_base64: str | None = None


class SmartObjectSegmentRequest(BaseModel):
    image_id: str | None = None
    image_path: str | None = None
    image_base64: str | None = None
    bbox: list[float]


class SmartObjectManualRequest(BaseModel):
    image_id: str | None = None
    image_path: str | None = None
    image_base64: str | None = None
    x: float
    y: float


class SmartObjectChangeRequest(BaseModel):
    id: str
    objectId: str
    action: str
    prompt: str | None = None
    color: str | None = None


class SmartObjectGenerateRequest(BaseModel):
    user_id: str | None = None
    imageId: str | None = None
    image_base64: str | None = None
    project_id: str = "proj_smart_object_edit"
    objects: list[SmartObjectDTO] = Field(default_factory=list)
    changes: list[SmartObjectChangeRequest] = Field(default_factory=list)
    prompt: str = ""
    client_mutation_id: str | None = None

class GenerationRequest(BaseModel):
    project_id: str
    user_id: str | None = None # Required for billing and analytics
    client_mutation_id: str | None = None

    @field_validator("project_id", mode="before")
    @classmethod
    def _stringify_project_id(cls, value: Any) -> Any:
        if value is None: return value
        return str(value)
    parent_version_id: str | None = None
    intent: str | None = None
    prompt: str | None = None
    negative_prompt: str | None = None
    image_path: str | None = None
    mask_id: str | None = None
    mask_path: str | None = None
    edit_mode: EditMode | None = None
    preserve_geometry: bool = False
    seed: int | None = None
    preset: str = "premium"
    style: str | None = None
    variants_count: int = Field(default=1, ge=1, le=4)
    request_analysis: bool = False
    reference_image_path: str | None = None
    brush_mask_rle: str | None = None
    eraser_mask_rle: str | None = None
    fast_mode: bool = False
    gizmo_data: dict[str, Any] | None = None
    scene_revision_id: str | None = None
    scene_state_hash: str | None = None
    preview_generation_epoch: int | None = None
    generation_epoch: int | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class TaskDTO(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str

    @field_validator("id", "project_id", mode="before")
    @classmethod
    def _stringify_ids(cls, value: Any) -> Any:
        if value is None: return value
        return str(value)
    type: TaskType = TaskType.GENERATE
    status: TaskStatus = TaskStatus.PENDING
    current_stage: PipelineStage = PipelineStage.IDLE
    payload: GenerationRequest
    result: dict[str, Any] | None = None
    error: str | None = None
    trace_id: str
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class AssetType(str, Enum):
    IMAGE = "image"
    MASK = "mask"
    RESULT = "result"
    REFERENCE = "reference"
    PREVIEW = "preview"
    JSON = "json"


class SceneObject(BaseModel):
    object_id: str | None = None
    label: str
    confidence: float
    bbox: list[float]
    mask_path: str | None = None
    is_editable: bool = True
    parent_object_uuid: str | None = None
    origin_generation_id: str | None = None
    last_confirmed_revision: int | None = None


class AssetDTO(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    task_id: str | None = None
    type: AssetType
    path: str
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("id", "task_id", mode="before")
    @classmethod
    def _stringify_uuid(cls, value: Any) -> Any:
        if isinstance(value, str) or value is None:
            return value
        return str(value)


class VersionDTO(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str
    parent_id: str | None = None
    version_number: int
    name: str
    config_snapshot: dict[str, Any]
    artifacts: list[AssetDTO] = Field(default_factory=list)
    scene_state: dict[str, Any] | None = Field(default_factory=dict)
    thumbnail_url: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)


class ClickCoordinate(BaseModel):
    x: int
    y: int
    label: int = 1


class InteractiveSegmentRequest(BaseModel):
    image_id: str
    version_id: str | None = None
    project_id: str | None = None
    click_coordinates: list[ClickCoordinate] | None = None
    x: int | None = None
    y: int | None = None
    bbox: list[float] | None = None
    previous_mask_path: str | None = None
    brush_mask_rle: str | None = None
    eraser_mask_rle: str | None = None
    fast_mode: bool = False


class InteractiveSegmentResponse(BaseModel):
    object_id: str
    object_uuid: str | None = None
    mask_path: str
    mask_base64: str
    preview_base64: str
    bbox: list[float]
    confidence: float
    suggested_operations: list[str]
    event_seq_id: int | None = None
    color_hex: str | None = None
    color_rgb: list[int] | None = None
    svg_path: str | None = None
