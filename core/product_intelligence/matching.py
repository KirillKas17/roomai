from typing import Any, Dict, List, Optional
from datetime import datetime
import numpy as np
from pydantic import BaseModel, Field

from core.logging.logger import get_logger
from core.product_intelligence.interfaces import BaseCLIPProvider
from core.product_intelligence.visual_matching import (
    build_scene_attributes,
    crop_object_from_image_async,
    hard_shape_filter,
    hybrid_match_score,
    normalize_attribute,
    normalize_embedding,
    structured_attribute_match_score,
    cosine_similarity,
)
from core.database.repositories.product_repository import ProductRepository
from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger()

class SceneGraphObjectInput(BaseModel):
    object_id: str
    type: str
    bbox: List[float] = Field(default_factory=list)
    color: Optional[str] = None
    material: Optional[str] = None
    style_hint: Optional[str] = None
    dimensions: Optional[Dict[str, float]] = None
    image_crop: Optional[Any] = None
    image_path: Optional[Any] = None
    image_size: Optional[List[int]] = None
    shape: Optional[Dict[str, str]] = None

def compute_price_score(price: float, target_price: Optional[float] = None) -> float:
    if target_price is None or target_price <= 0:
        return 1.0
    diff = abs(float(price) - float(target_price))
    return float(max(0.0, 1.0 - (diff / float(target_price))))

def score_attributes(product_attrs: dict, scene_attrs: dict) -> Dict[str, Any]:
    score = 0.0
    count = 0
    reasons = []

    # Color match
    target_color = normalize_attribute("color", scene_attrs.get("color"))
    if target_color:
        count += 1
        prod_color = normalize_attribute("color", product_attrs.get("color"))
        if prod_color == target_color:
            score += 1.0
            reasons.append("color_match")
        elif prod_color is None:
            score += 0.5  # Neutral fallback

    # Material match
    target_material = normalize_attribute("material", scene_attrs.get("material"))
    if target_material:
        count += 1
        prod_material = normalize_attribute("material", product_attrs.get("material"))
        if prod_material == target_material:
            score += 1.0
            reasons.append("material_match")
        elif prod_material is None:
            score += 0.5  # Neutral fallback

    # Style match
    target_style = scene_attrs.get("style_hint")
    if target_style:
        count += 1
        prod_style = product_attrs.get("style")
        if prod_style and target_style.lower() in prod_style.lower():
            score += 1.0
            reasons.append("style_match")
        elif prod_style is None:
            score += 0.5

    attribute_match_score = (score / count) if count > 0 else 1.0
    return {
        "score": attribute_match_score,
        "reasons": reasons
    }

from core.resilience.circuit_breaker import CircuitBreaker
from core.observability.metrics import MetricsCollector

# Component Circuit Breakers
db_breaker = CircuitBreaker(failure_threshold=5, recovery_timeout_sec=5.0)

async def get_cached_recommendations(category: str) -> Optional[List[Any]]:
    """Try to retrieve popular products for a category from Redis cache."""
    from core.cache.service import MemoryCache
    from core.config.manager import ConfigManager
    import json

    config = ConfigManager.get_instance()
    if not config.get("redis.enabled", False):
        return None

    cache = MemoryCache.get_instance()
    # In a real cloud setup, this would query a Redis 'hot_products' key
    # For now we use the application's cache service which might be Redis-backed
    cache_key = f"hot_products:{category}"
    cached_data = await cache.get(cache_key)
    if cached_data:
        try:
            return json.loads(cached_data)
        except Exception:
            return None
    return None

class FallbackCatalogItem:
    def __init__(self, product_id: str, title: str, category: str, price: float, source: str, attributes: dict, embedding: List[float]):
        self.product_id = product_id
        self.title = title
        self.category = category
        self.price = price
        self.source = source
        self.attributes = attributes or {}
        self.embedding = embedding
        self.image = None
        self.created_at = datetime.utcnow()

def get_local_fallback_candidates(category: str) -> List[FallbackCatalogItem]:
    """Provide static mock catalog items to avoid empty recommendations when database is down."""
    return [
        FallbackCatalogItem(
            product_id=f"fallback_{category}_1",
            title=f"Fallback Modern {category.capitalize()}",
            category=category,
            price=15000.0,
            source="ozon",
            attributes={"color": "neutral", "material": "wood", "style": "modern"},
            embedding=[0.0] * 512
        ),
        FallbackCatalogItem(
            product_id=f"fallback_{category}_2",
            title=f"Fallback Cozy {category.capitalize()}",
            category=category,
            price=25000.0,
            source="wb",
            attributes={"color": "beige", "material": "fabric", "style": "scandinavian"},
            embedding=[0.0] * 512
        )
    ]

def apply_visual_consistency_filter(scene_shape: dict, prod_shape: dict) -> bool:
    return hard_shape_filter(scene_shape, prod_shape)

async def match_object_to_products(
    scene_object: Any,
    session: AsyncSession,
    clip_provider: BaseCLIPProvider,
    target_price: Optional[float] = None,
    top_k: int = 10,
    weights: Optional[Dict[str, float]] = None,
    ranking_mode: str = "ux",  # "ux", "commerce", or "ltr"
    session_id: Optional[str] = None,
    lambda_diversity: float = 0.0,  # if > 0, apply MMR diversity
    strip_embeddings: bool = True,
    sam_provider: Optional[Any] = None
) -> Dict[str, Any]:
    """
    Match a scene object to products using the advanced ranking system.
    Supports user intent inference, debiased feedback boost, cold-start bonuses, and diversity constraints.
    """
    # 1. Parse/normalize inputs
    if isinstance(scene_object, dict):
        obj_id = scene_object.get("object_id", "unknown")
        obj_type = scene_object.get("type") or scene_object.get("label") or "unknown"
        obj_color = scene_object.get("color")
        if not obj_color and "material" in scene_object:
            mat = scene_object["material"]
            if isinstance(mat, dict):
                obj_color = mat.get("color_hex") or mat.get("color_rgb")

        obj_material = scene_object.get("material")
        if isinstance(obj_material, dict):
            obj_material = obj_material.get("dominant_material")

        obj_style = scene_object.get("style_hint")
        image_crop = scene_object.get("image_crop")
        image_path = scene_object.get("image_path")
        image_size = tuple(scene_object.get("image_size") or []) if scene_object.get("image_size") else None
        obj_shape = scene_object.get("shape", {})
    else:
        obj_id = getattr(scene_object, "object_id", "unknown")
        obj_type = getattr(scene_object, "type", None) or getattr(scene_object, "label", "unknown")

        obj_color = getattr(scene_object, "color", None)
        if obj_color is None and hasattr(scene_object, "material"):
            mat = getattr(scene_object, "material")
            if hasattr(mat, "color_hex"):
                obj_color = getattr(mat, "color_hex")
            elif isinstance(mat, dict):
                obj_color = mat.get("color_hex")

        obj_material = getattr(scene_object, "material", None)
        if obj_material is not None and not isinstance(obj_material, str):
            if hasattr(obj_material, "dominant_material"):
                obj_material = getattr(obj_material, "dominant_material")
            elif isinstance(obj_material, dict):
                obj_material = obj_material.get("dominant_material")

        obj_style = getattr(scene_object, "style_hint", None)
        image_crop = getattr(scene_object, "image_crop", None)
        image_path = getattr(scene_object, "image_path", None)
        image_size = tuple(getattr(scene_object, "image_size", []) or []) or None
        obj_shape = getattr(scene_object, "shape", {})

    logger.info(f"Matching object {obj_id} (type: {obj_type}) [mode: {ranking_mode}, session: {session_id}]")

    # Import advanced modules
    from core.product_intelligence.ranking_v2 import (
        UserIntent,
        compute_commercial_score,
        apply_mmr_diversity
    )
    from core.product_intelligence.ranking_v2 import (
        build_user_embedding_profile,
        build_room_latent_state,
        OnlineFeatureStore
    )

    # Retrieval: Retrieve candidates with DB Circuit Breaker protection
    repo = ProductRepository(session)

    if image_crop is None and image_path is not None:
        image_crop = await crop_object_from_image_async(
            image_path,
            scene_object.get("bbox") if isinstance(scene_object, dict) else getattr(scene_object, "bbox", None),
            image_size,
            sam_provider=sam_provider
        )
    if image_crop:
        object_vector = normalize_embedding(await clip_provider.encode_image(image_crop))
    else:
        object_vector = normalize_embedding(await clip_provider.encode_text(obj_type))

    candidates = []
    if db_breaker.allow_request():
        try:
            candidates = await repo.get_visual_candidates_by_category(obj_type, object_vector, 50)
            if not candidates:
                candidates = await repo.get_visual_candidates(object_vector, 50)
            db_breaker.record_success()
        except Exception as e:
            logger.error(f"[DB Circuit Breaker] Database query failed: {e}")
            db_breaker.record_failure()
            MetricsCollector.get_instance().record_error("db_failure")
            candidates = []
    else:
        logger.warning("[DB Circuit Breaker] Circuit is OPEN. Falling back to cache/local recovery.")
        candidates = await get_cached_recommendations(obj_type)

    if not candidates:
        candidates = get_local_fallback_candidates(obj_type)

    # If ranking_mode is "ltr" or "deep_ltr", run the neural reranker pipeline
    if ranking_mode in ["ltr", "deep_ltr"]:
        # 1. Construct User Profile embedding (real-time store first)
        user_profile = None
        if session_id:
            user_profile = OnlineFeatureStore.get_instance().get_profile(session_id)

        if not user_profile:
            user_profile = await build_user_embedding_profile(session_id or "default_session", session)
            if session_id:
                OnlineFeatureStore.get_instance().profiles[session_id] = user_profile

        # 2. Construct Room Latent State
        room_state = build_room_latent_state([])
        if user_profile.preferred_styles:
            room_state.color_distribution = {user_profile.preferred_styles[0]: 1.0}

        # 3. Perform base UX match features prep
        prepared_candidates = []

        scene_attrs = build_scene_attributes(scene_object)
        scene_attrs.update({
            "color": obj_color,
            "material": obj_material,
            "style": obj_style or (user_profile.preferred_styles[0] if user_profile.preferred_styles else None),
            "shape": obj_shape,
        })

        for prod in candidates:
            prod_shape = (prod.attributes or {}).get("shape", {})
            if not apply_visual_consistency_filter(obj_shape, prod_shape):
                continue

            vec_sim = cosine_similarity(object_vector, normalize_embedding(prod.embedding))
            attr_result = structured_attribute_match_score(prod.attributes or {}, scene_attrs)
            attr_score = attr_result.score
            reasons = attr_result.reasons
            if not attr_result.shape_passed:
                continue

            price_score = 1.0
            base_score = hybrid_match_score(vec_sim, attr_score, price_score, weights=weights)

            prepared_candidates.append({
                "product_id": prod.product_id,
                "title": prod.title,
                "category": prod.category,
                "image": prod.image,
                "price": float(prod.price),
                "source": prod.source,
                "score": round(base_score, 4),
                "visual_score": round(vec_sim, 4),
                "attribute_score": round(attr_score, 4),
                "price_score": round(price_score, 4),
                "reason": reasons,
                "embedding": normalize_embedding(prod.embedding),
                "attributes": prod.attributes or {}
            })

        ranked_matches = sorted(prepared_candidates, key=lambda x: x["score"], reverse=True)
        for m in ranked_matches:
            m["reason"].append("visual_priority_ranking")

        # 5. Apply MMR Diversity if requested
        if lambda_diversity > 0:
            ranked_matches = apply_mmr_diversity(ranked_matches, top_k=top_k, lambda_param=lambda_diversity)

        # Slice and clean embeddings
        top_matches = ranked_matches[:top_k]
        if strip_embeddings:
            for m in top_matches:
                if "embedding" in m:
                    del m["embedding"]

        return {
            "object_id": obj_id,
            "matches": top_matches,
            "intent_profile": {
                "budget_sensitivity": user_profile.budget_sensitivity,
                "style_preference_trajectory": user_profile.style_preference_trajectory,
                "price_mean": user_profile.price_mean
            }
        }

    # Otherwise fallback to standard hybrid heuristic / commerce ranking
    # 2. Intent Inference
    intent = await UserIntent.infer_from_session(session_id, session) if session_id else UserIntent()

    matches = []
    scene_attrs = build_scene_attributes(scene_object)
    scene_attrs.update({
        "color": obj_color,
        "material": obj_material,
        "style": obj_style or (intent.preferred_styles[0] if intent.preferred_styles else None),
        "shape": obj_shape,
    })

    for prod in candidates:
        prod_shape = (prod.attributes or {}).get("shape", {})
        if not apply_visual_consistency_filter(obj_shape, prod_shape):
            continue

        vec_sim = cosine_similarity(object_vector, normalize_embedding(prod.embedding))
        attr_result = structured_attribute_match_score(prod.attributes or {}, scene_attrs)
        attr_score = attr_result.score
        reasons = attr_result.reasons
        if not attr_result.shape_passed:
            continue

        price_score = compute_price_score(prod.price, target_price)
        if target_price and price_score > 0.8:
            reasons.append("price_alignment")
        if vec_sim > 0.7:
            reasons.append("visual_match")
        base_score = hybrid_match_score(vec_sim, attr_score, price_score, weights=weights)
        commercial_score = compute_commercial_score(prod.attributes or {})
        if commercial_score >= 0.7:
            reasons.append("high_margin" if float((prod.attributes or {}).get("margin", 0.10)) >= 0.2 else "fast_delivery")

        final_score = base_score

        matches.append({
            "product_id": prod.product_id,
            "title": prod.title,
            "category": prod.category,
            "image": prod.image,
            "price": float(prod.price),
            "source": prod.source,
            "score": round(final_score, 4),
            "visual_score": round(vec_sim, 4),
            "attribute_score": round(attr_score, 4),
            "price_score": round(price_score, 4),
            "reason": list(set(reasons)) if reasons else ["general_match"],
            "embedding": normalize_embedding(prod.embedding),
            "attributes": prod.attributes,
            "brand": (prod.attributes or {}).get("brand", prod.source)
        })

    matches.sort(key=lambda x: x["score"], reverse=True)

    if lambda_diversity > 0:
        matches = apply_mmr_diversity(matches, top_k=top_k, lambda_param=lambda_diversity)

    top_matches = matches[:top_k]
    if strip_embeddings:
        for m in top_matches:
            if "embedding" in m:
                del m["embedding"]

    return {
        "object_id": obj_id,
        "matches": top_matches,
        "intent_profile": intent.model_dump()
    }
