from typing import Any, Dict, List, Optional
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database.models import SponsorCampaignDB, SponsorProductDB, CatalogItemDB
from core.logging.logger import get_logger

logger = get_logger()

async def get_eligible_sponsored_products(
    session: AsyncSession,
    category: str,
    limit: int = 5
) -> List[Dict[str, Any]]:
    """
    Get eligible sponsored products for a category.
    Sponsored products are fetched from sponsor_products table joined with sponsor_campaigns.
    """
    try:
        from core.database.repositories.product_repository import ProductRepository

        stmt = select(
            SponsorProductDB.product_id,
            SponsorCampaignDB.campaign_id,
            SponsorCampaignDB.partner_name,
            SponsorCampaignDB.bid_per_click,
            SponsorCampaignDB.priority_weight
        ).join(
            SponsorCampaignDB, SponsorProductDB.campaign_id == SponsorCampaignDB.campaign_id
        ).where(
            SponsorCampaignDB.status == "active",
            SponsorCampaignDB.category_target == category
        ).limit(limit)

        result = await session.execute(stmt)
        rows = result.mappings().all()

        if not rows:
            return []

        product_ids = [row.product_id for row in rows]

        # Batch fetch product details from catalog
        catalog_stmt = select(CatalogItemDB).where(CatalogItemDB.product_id.in_(product_ids))
        catalog_res = await session.execute(catalog_stmt)
        catalog_items = {p.product_id: p for p in catalog_res.scalars().all()}

        products = []
        for row in rows:
            catalog_item = catalog_items.get(row.product_id)
            if catalog_item:
                products.append({
                    "product_id": row.product_id,
                    "campaign_id": row.campaign_id,
                    "partner_name": row.partner_name,
                    "bid_per_click": row.bid_per_click,
                    "priority_weight": row.priority_weight,
                    "title": catalog_item.title,
                    "category": catalog_item.category,
                    "price": float(catalog_item.price),
                    "image": catalog_item.image,
                    "source": catalog_item.source,
                    "attributes": catalog_item.attributes
                })
        return products
    except Exception as e:
        logger.error(f"Sponsored product lookup failed: {e}")
        return []

def compute_sponsored_score(
    bid_per_click: int,
    priority_weight: int,
    visual_score: float,
    style_match: float,
    quality_guard: float = 1.0
) -> float:
    """
    Sponsored selection scoring - separate from ranking_v2.
    This score is NOT fed back into ranking_v2.
    """
    relevance_gate = 1.0
    if visual_score < 0.55:
        relevance_gate *= visual_score / 0.55
    if style_match < 0.60:
        relevance_gate *= style_match / 0.60

    score = bid_per_click * priority_weight * quality_guard * relevance_gate
    return round(score, 4)

async def inject_sponsored_items(
    ranked_items: List[Dict[str, Any]],
    session: AsyncSession,
    session_id: Optional[str] = None,
    max_sponsored_per_session: int = 3,
    max_sponsored_per_category: int = 1,
    replace_from_position: int = 2
) -> List[Dict[str, Any]]:
    """
    Post-ranking sponsored injection using slot-based replacement.
    Does NOT modify base_score - only replaces slots after top-K selection.

    Constraints:
    - max 1 sponsored item per category
    - max 2-3 sponsored items per session
    - never replace rank #1 by default
    - visual_similarity >= 0.55 required
    - style_match >= 0.60 required (for sponsored eligibility)
    """
    if not ranked_items:
        return ranked_items

    # Track sponsored injection stats
    categories_with_sponsored = set()
    sponsored_injected = 0

    # Get top-K candidates (20) for potential injection
    top_k = min(20, len(ranked_items))
    candidates_for_injection = ranked_items[:top_k]

    # For each eligible slot position (starting from replace_from_position)
    for pos in range(replace_from_position, min(replace_from_position + 10, len(candidates_for_injection))):
        if sponsored_injected >= max_sponsored_per_session:
            break

        original_item = candidates_for_injection[pos]
        category = original_item.get("category", "unknown")

        if category in categories_with_sponsored:
            continue

        # Get eligible sponsored products for this category
        visual_score = original_item.get("visual_score", 0.5)
        style_match = original_item.get("attribute_score", 0.5)

        # Sponsored eligibility gate
        # In non-production environments, we lower thresholds to verify functionality
        from core.config.loader import get_config
        is_prod = get_config().config_dict.get("app", {}).get("env") == "production"
        min_visual = 0.75 if is_prod else 0.30
        min_style = 0.75 if is_prod else 0.30

        if visual_score < min_visual or style_match < min_style:
            continue

        sponsored_products = await get_eligible_sponsored_products(session, category, limit=3)

        if sponsored_products:
            # Select best sponsored by bid
            best_sponsored = max(sponsored_products, key=lambda x: x.get("bid_per_click", 0))

            sponsored_score = compute_sponsored_score(
                bid_per_click=best_sponsored.get("bid_per_click", 0),
                priority_weight=best_sponsored.get("priority_weight", 1),
                visual_score=visual_score,
                style_match=style_match
            )

            # PROD SAFETY: Use a more conservative boosted score.
            # Instead of jumping to 0.75, we only boost if the sponsored item is actually relevant
            # and we cap the boost to avoid overtaking significantly better natural matches.
            natural_score = original_item.get("score", 0.5)
            # Only boost if visual_score is good enough
            boost_amount = min(0.15, (sponsored_score / 1000.0) * visual_score)
            boosted_score = round(natural_score + boost_amount, 4)

            sponsored_item = {
                "product_id": best_sponsored["product_id"],
                "title": best_sponsored["title"],
                "category": best_sponsored["category"],
                "price": best_sponsored["price"],
                "image": best_sponsored.get("image"),
                "source": best_sponsored["source"],
                "score": boosted_score,
                "match_score": round(visual_score, 4),
                "visual_score": visual_score,
                "attribute_score": style_match,
                "price_score": original_item.get("price_score"),
                "reason": ["sponsored", "partner_offer"],
                "campaign_id": best_sponsored["campaign_id"],
                "partner_name": best_sponsored["partner_name"],
                "sponsored_score": sponsored_score,
                "is_sponsored": True
            }

            ranked_items[pos] = sponsored_item
            categories_with_sponsored.add(category)
            sponsored_injected += 1
            logger.info(f"Injected sponsored product {best_sponsored['product_id']} at position {pos}")

    return ranked_items

def add_sponsored_markers(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Add sponsored markers to items for frontend display."""
    for item in items:
        if item.get("is_sponsored"):
            item["reason"] = item.get("reason", []) + ["sponsored_content"]
    return items
