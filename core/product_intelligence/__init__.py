from core.product_intelligence.interfaces import BaseCLIPProvider, BaseAttributeExtractor
from core.product_intelligence.catalog import ingest_catalog_item, normalize_attribute
from core.product_intelligence.matching import match_object_to_products
from core.product_intelligence.visual_matching import (
    crop_object_from_image,
    crop_object_from_image_async,
    hard_shape_filter,
    hybrid_match_score,
    structured_attribute_match_score,
    visual_consistency_filter,
)
from core.product_intelligence.style import infer_style
from core.product_intelligence.composition import build_room_shopping_list
from core.product_intelligence.revenue import generate_affiliate_url, track_product_click
from core.product_intelligence.learning import record_user_feedback, calculate_product_boost
from core.product_intelligence.manager import ProductIntelligenceService

__all__ = [
    "BaseCLIPProvider",
    "BaseAttributeExtractor",
    "ingest_catalog_item",
    "normalize_attribute",
    "match_object_to_products",
    "crop_object_from_image",
    "crop_object_from_image_async",
    "hard_shape_filter",
    "hybrid_match_score",
    "structured_attribute_match_score",
    "visual_consistency_filter",
    "infer_style",
    "build_room_shopping_list",
    "generate_affiliate_url",
    "track_product_click",
    "record_user_feedback",
    "calculate_product_boost",
    "ProductIntelligenceService"
]
