from pydantic import BaseModel, Field, validator
from typing import Dict, Any, Optional, List
import uuid

class RequestSchemaV1(BaseModel):
    """
    Strict API Contract v1 for RoomAI Production generation requests.
    Enforces the presence of spatial signals (mask and depth/control).
    """
    project_id: uuid.UUID = Field(..., description="Unique identifier of the project")
    intent: str = Field(..., description="Target intent (e.g. replace_object, full_redesign)")
    prompt: str = Field(..., description="Text query detailing style, mood and materials")
    image_path: str = Field(..., description="Local or R2 path to the source room photo")
    mask_path: Optional[str] = Field(None, description="Local or R2 path to the edit mask")
    params: Dict[str, Any] = Field(default_factory=dict, description="Inference parameters")

    @validator("params")
    def validate_spatial_gate(cls, v, values):
        # Enforce strict spatial gating logic at contract level
        has_mask = bool(values.get("mask_path") or v.get("mask_id") or v.get("mask_path"))
        has_depth_or_control = bool(
            v.get("depth_map") or 
            v.get("depth_map_path") or 
            v.get("control_image") or 
            v.get("control_image_path") or 
            v.get("depth") or 
            v.get("control")
        )
        
        # MUST require: mask AND (depth OR control_image)
        if not (has_mask and has_depth_or_control):
            raise ValueError(
                "GeometryValidationException: Production request must contain: mask AND (depth OR control image)."
            )
        return v


class ResponseSchemaV1(BaseModel):
    """
    Strict API Contract v1 for RoomAI Production generation responses.
    """
    task_id: uuid.UUID = Field(..., description="Unique task identifier in queue")
    status: str = Field(..., description="Current state (pending, running, completed, failed)")
    image_url: Optional[str] = Field(None, description="Public R2 URL of the generated room photo")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Execution logs, cost metrics & SLA data")
    error: Optional[Dict[str, Any]] = Field(None, description="Structured SRE error details if failed")


class ProviderOutputContract(BaseModel):
    """
    Ensures all providers return a standardized output dictionary.
    """
    success: bool
    image_path: Optional[str] = None
    cost: float = Field(0.0, description="Exact inference cost in USD")
    latency: float = Field(0.0, description="Execution time in seconds")
    error_message: Optional[str] = None
    provider_metadata: Dict[str, Any] = Field(default_factory=dict)


class RequestSchemaV2(BaseModel):
    """
    Strict API Contract v2 for RoomAI Production generation requests.
    Extends RequestSchemaV1 with aspect_ratio and lora_weights.
    """
    project_id: uuid.UUID = Field(..., description="Unique identifier of the project")
    intent: str = Field(..., description="Target intent")
    prompt: str = Field(..., description="Text query")
    image_path: str = Field(..., description="Source image path")
    mask_path: Optional[str] = Field(None, description="Mask path")
    aspect_ratio: str = Field("1:1", description="Target aspect ratio (e.g. 1:1, 16:9)")
    lora_weights: List[Dict[str, Any]] = Field(default_factory=list, description="LoRAs to apply")
    params: Dict[str, Any] = Field(default_factory=dict, description="Inference parameters")


class ContractCompatibilityLayer:
    """
    Manages API backward compatibility and migration rules between V1 and V2 contracts.
    """
    @staticmethod
    def migrate_v1_to_v2(payload_v1: RequestSchemaV1) -> RequestSchemaV2:
        from core.logging.logger import get_logger
        logger = get_logger()
        
        logger.warning(
            "[DeprecationWarning] API Contract v1 is deprecated. "
            "Please migrate to v2 endpoints. Automatically converting payload..."
        )
        
        # Mapping V1 properties to V2 contract structure
        return RequestSchemaV2(
            project_id=payload_v1.project_id,
            intent=payload_v1.intent,
            prompt=payload_v1.prompt,
            image_path=payload_v1.image_path,
            mask_path=payload_v1.mask_path,
            aspect_ratio="1:1",
            lora_weights=[],
            params=payload_v1.params
        )
