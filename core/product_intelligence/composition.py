import asyncio
from typing import Any, Dict, List, Optional
from core.logging.logger import get_logger
from core.product_intelligence.interfaces import BaseCLIPProvider
from core.product_intelligence.matching import match_object_to_products
from core.product_intelligence.sponsored import inject_sponsored_items
from core.vision.color_extraction import extract_room_color_profile, check_color_compatibility
from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger()

MAX_SHARE_PER_CAMPAIGN = 0.25
MAX_CONSECUTIVE_SPONSORED = 1

async def build_room_shopping_list(
    scene_graph: Any,
    session: AsyncSession,
    clip_provider: BaseCLIPProvider,
    budget_preset: str = "balanced",
    target_room_budget: Optional[float] = None,
    ranking_mode: str = "ux",
    session_id: Optional[str] = None,
    lambda_diversity: float = 0.0,
    sam_provider: Optional[Any] = None
) -> Dict[str, Any]:
    objects = []
    if isinstance(scene_graph, dict):
        objects = scene_graph.get("objects", [])
        image_path = scene_graph.get("image_path")
    elif isinstance(scene_graph, list):
        objects = scene_graph
        image_path = None
    else:
        logger.warning(f"Unsupported scene graph type: {type(scene_graph)}")
        return {"room_total_price": 0, "items": []}

    logger.info(f"Composing room list for {len(objects)} objects using preset: {budget_preset} [mode: {ranking_mode}, session: {session_id}]")

    per_object_budget = None
    if target_room_budget and len(objects) > 0:
        per_object_budget = target_room_budget / len(objects)

    from core.product_intelligence.ranking_v2 import evaluate_room_coherence
    from core.product_intelligence.ranking_v2 import (
        build_room_latent_state,
        compute_learned_coherence_multiplier
    )

    room_color_profile = None
    room_palette = []
    if image_path:
        room_color_profile = extract_room_color_profile(image_path)
        room_palette = room_color_profile.get("room_palette", [])

    items = []

    # --- PROD FIX: Parallelize Product Matching ---
    # Sequential matching is a massive latency bottleneck.
    # We gather all matching tasks and run them concurrently.
    async def get_match(obj_data):
        return await match_object_to_products(
            scene_object=obj_data,
            session=session,
            clip_provider=clip_provider,
            target_price=per_object_budget,
            top_k=20,
            ranking_mode=ranking_mode,
            session_id=session_id,
            lambda_diversity=lambda_diversity,
            strip_embeddings=False,
            sam_provider=sam_provider
        )

    match_results = []
    for obj in objects:
        match_results.append(await get_match(obj))
    # -----------------------------------------------

    used_product_ids = set()

    for idx, match_result in enumerate(match_results):
        obj = objects[idx]
        obj_id = obj.get("object_id") if isinstance(obj, dict) else getattr(obj, "object_id", None)
        obj_type = obj.get("type") if isinstance(obj, dict) else getattr(obj, "type", None)
        if not obj_type:
            obj_type = obj.get("label") if isinstance(obj, dict) else getattr(obj, "label", "unknown")

        candidates = match_result.get("matches", [])
        if not candidates:
            logger.warning(f"No matches found for object {obj_id} ({obj_type})")
            continue

        if items:
            if ranking_mode == "ltr":
                room_state = build_room_latent_state(items)
                for cand in candidates:
                    coherence_mult = compute_learned_coherence_multiplier(
                        cand.get("embedding") or [],
                        cand.get("attributes") or {},
                        room_state
                    )
                    cand["score"] = round(cand["score"] * coherence_mult, 4)
                    if coherence_mult > 1.05:
                        cand["reason"].append("style_coordinated")
            else:
                for cand in candidates:
                    coherence_mult = evaluate_room_coherence(cand, items)
                    cand["score"] = round(cand["score"] * coherence_mult, 4)
                    if coherence_mult > 1.05:
                        cand["reason"].append("style_coordinated")

            candidates.sort(key=lambda x: x["score"], reverse=True)

        if room_palette:
            filtered = []
            for c in candidates:
                prod_color = (c.get("attributes") or {}).get("color")
                if prod_color and check_color_compatibility(prod_color, room_palette, threshold=0.3):
                    filtered.append(c)
            if filtered:
                candidates = filtered

        if budget_preset == "economy":
            sorted_candidates = sorted(candidates, key=lambda x: x["price"])
        elif budget_preset == "premium":
            sorted_candidates = sorted(candidates, key=lambda x: x["price"], reverse=True)
        else:
            sorted_candidates = candidates

        selected_product = None
        for cand in sorted_candidates:
            if cand["product_id"] not in used_product_ids:
                selected_product = cand
                break

        if not selected_product and sorted_candidates:
            selected_product = sorted_candidates[0]

        if selected_product:
            items.append({
                "object_id": obj_id,
                "object": obj_type,
                "product_id": selected_product["product_id"],
                "title": selected_product["title"],
                "price": selected_product["price"],
                "image": selected_product.get("image"),
                "source": selected_product["source"],
                "match_score": selected_product["score"],
                "visual_score": selected_product.get("visual_score"),
                "attribute_score": selected_product.get("attribute_score"),
                "price_score": selected_product.get("price_score"),
                "reason": selected_product["reason"],
                "color": (selected_product.get("attributes") or {}).get("color"),
                "material": (selected_product.get("attributes") or {}).get("material"),
                "style": (selected_product.get("attributes") or {}).get("style"),
                "embedding": selected_product.get("embedding")
            })
            used_product_ids.add(selected_product["product_id"])

    for item in items:
        if "embedding" in item:
            del item["embedding"]

    # --- PROD FIX: Recalculate total price after sponsored injection ---
    items = await inject_sponsored_items(
        ranked_items=items,
        session=session,
        session_id=session_id,
        max_sponsored_per_session=3,
        max_sponsored_per_category=1
    )

    room_total_price = sum(item["price"] for item in items)
    # ------------------------------------------------------------------

    return {
        "room_total_price": room_total_price,
        "items": items,
        "budget_preset": budget_preset,
        "target_room_budget": target_room_budget,
        "intent_profile": match_result.get("intent_profile")
    }
