from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

class CatalogItemAttributesDTO(BaseModel):
    color: Optional[str] = None
    material: Optional[str] = None
    style: Optional[str] = None
    shape: Optional[Dict[str, str]] = None
    dimensions: Optional[Dict[str, float]] = None

class CatalogItemIngestDTO(BaseModel):
    product_id: str = Field(..., description="Unique product ID, e.g., ozon_99821")
    title: str = Field(..., description="Product title")
    category: str = Field(..., description="Product category, e.g. sofa, chair")
    image: Optional[str] = Field(None, description="Image URL or local file path")
    images: Optional[List[str]] = Field(None, description="Optional gallery images for CLIP average pooling")
    price: float = Field(..., description="Price in rubles")
    attributes: Optional[CatalogItemAttributesDTO] = None
    source: str = Field(..., description="Source marketplace, e.g., ozon, wb")

class SceneGraphObjectDTO(BaseModel):
    object_id: str
    type: str
    bbox: List[float] = Field(default_factory=list)
    color: Optional[str] = None
    material: Optional[str] = None
    style_hint: Optional[str] = None
    dimensions: Optional[Dict[str, float]] = None
    image_crop: Optional[str] = None  # Base64 string or file path
    image_path: Optional[str] = None  # Source scene image path/url
    image_size: Optional[List[int]] = None  # [width, height]
    shape: Optional[Dict[str, str]] = None

class ObjectMatchRequestDTO(BaseModel):
    scene_object: SceneGraphObjectDTO
    target_price: Optional[float] = None
    top_k: int = 5
    weights: Optional[Dict[str, float]] = None
    ranking_mode: str = Field("ux", description="ux, commerce, or deep_ltr")
    session_id: Optional[str] = None
    lambda_diversity: float = 0.0

class ProductMatchItemDTO(BaseModel):
    product_id: str
    title: str
    category: str
    image: Optional[str] = None
    price: float
    source: str
    score: float
    visual_score: Optional[float] = None
    attribute_score: Optional[float] = None
    price_score: Optional[float] = None
    affiliate_url: str
    reason: List[str]

class ObjectMatchResponseDTO(BaseModel):
    object_id: str
    matches: List[ProductMatchItemDTO]
    style_distribution: Dict[str, float]
    intent_profile: Optional[Dict[str, Any]] = None

class SceneGraphDTO(BaseModel):
    objects: List[SceneGraphObjectDTO]

class RoomCompositionRequestDTO(BaseModel):
    scene_graph: SceneGraphDTO
    budget_preset: str = Field("balanced", description="economy, balanced, or premium")
    target_room_budget: Optional[float] = None
    ranking_mode: str = Field("ux", description="ux, commerce, or deep_ltr")
    session_id: Optional[str] = None
    lambda_diversity: float = 0.0

class RoomCompositionItemDTO(BaseModel):
    object_id: str
    object: str
    product_id: str
    title: str
    price: float
    image: Optional[str] = None
    source: str
    match_score: float
    visual_score: Optional[float] = None
    attribute_score: Optional[float] = None
    price_score: Optional[float] = None
    affiliate_url: str
    reason: List[str]

class RoomCompositionResponseDTO(BaseModel):
    room_total_price: float
    items: List[RoomCompositionItemDTO]
    budget_preset: str
    target_room_budget: Optional[float] = None
    intent_profile: Optional[Dict[str, Any]] = None

class FeedbackRequestDTO(BaseModel):
    product_id: str
    event_type: str = Field(..., description="click, purchase, ignore, or impression")
    task_id: Optional[str] = None
    object_id: Optional[str] = None
    position: Optional[int] = None
    session_id: Optional[str] = None
    trace_id: Optional[str] = None
