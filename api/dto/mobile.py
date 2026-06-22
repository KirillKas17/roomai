from pydantic import BaseModel, Field, UUID4
from typing import Any, List, Union

class MobileGenerationRequest(BaseModel):
    user_id: str = Field(..., description="Unique user or device ID")
    project_id: str
    prompt: str
    image_path: str
    mask_path: str | None = None
    preset: str = "premium"
    style: str | None = None
    client_mutation_id: str | None = None

class MobileTaskStatusDTO(BaseModel):
    task_id: str
    status: str
    current_stage: str
    progress: int = 0
    result_image_url: str | None = None
    recommended_products: list[dict] = Field(default_factory=list)
    error: str | None = None

class MobileMaskOptimizeRequest(BaseModel):
    image_path: str
    points: list[list[float]] = Field(..., description="List of click points [[x, y], ...]")
    labels: list[int] = Field(..., description="Labels for click points (1=foreground, 0=background)")

class MobileRemoveBackgroundRequest(BaseModel):
    image_path: str

class SubscriptionStatusDTO(BaseModel):
    user_id: str
    is_pro: bool
    expires_at: str | None = None
    free_generations_left: int

class RuStoreVerifyPurchaseDTO(BaseModel):
    user_id: str
    purchase_id: str
    product_id: str
    purchase_token: str

class PaywallProductDTO(BaseModel):
    product_id: str
    title: str
    price_rub: int
    duration_days: int

class PaywallConfigDTO(BaseModel):
    show_paywall: bool
    products: List[PaywallProductDTO]
