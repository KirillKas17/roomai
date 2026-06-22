from datetime import datetime
from typing import Any, List, Optional, Dict
from pydantic import BaseModel, Field

class GeoRuleDTO(BaseModel):
    type: str = "include"  # "include" | "exclude"
    macro_region: str = "Russia"
    allowed_subregions: List[str] = Field(default_factory=list)
    blocked_subregions: List[str] = Field(default_factory=list)
    fallback_policy: str = "hide"

class AffiliateContractDTO(BaseModel):
    id: str
    source: str = "admitad"
    marketplace: str
    commission_model: Dict[str, Any] = Field(default_factory=dict)
    geo_rules: List[GeoRuleDTO] = Field(default_factory=list)
    status: str = "active"
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True

class AffiliateProductDTO(BaseModel):
    id: str
    contract_id: Optional[str] = None
    source: str = "admitad"
    title: str
    image_url: Optional[str] = None
    price: int
    marketplace: str
    external_link: Optional[str] = None
    tracking_link: Optional[str] = None
    category_id: Optional[str] = None
    category_label: Optional[str] = None
    geo_rules: List[GeoRuleDTO] = Field(default_factory=list)
    promo_tags: List[str] = Field(default_factory=list)
    commission: int = 0
    priority_score: int = 0
    status: str = "active"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True

class AffiliateCategoryMappingDTO(BaseModel):
    id: Optional[int] = None
    admitad_category: str
    roomai_category: str
    multiplier: int = 100

    class Config:
        from_attributes = True

class AffiliateImportRequest(BaseModel):
    marketplace: str
    category: Optional[str] = None
    limit: int = 50

class GeoSessionDTO(BaseModel):
    user_id: str
    macro_region: str = "Russia"
    subregion: Optional[str] = None
    city: Optional[str] = None
    source: str = "ip"
    is_locked: bool = True
    locked_at: Optional[datetime] = None
