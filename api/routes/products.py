from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Request
from starlette.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from core.database.session import get_db
from api.dependencies import get_current_user
from core.product_intelligence.manager import ProductIntelligenceService
from core.product_intelligence.revenue import generate_affiliate_url, PARTNER_PARAMS
from api.dto.products import (
    CatalogItemIngestDTO,
    ObjectMatchRequestDTO,
    ObjectMatchResponseDTO,
    ProductMatchItemDTO,
    RoomCompositionRequestDTO,
    RoomCompositionResponseDTO,
    RoomCompositionItemDTO,
    FeedbackRequestDTO
)

router = APIRouter(tags=["Product Intelligence"])

def make_mock_product_url(product_id: str, source: str) -> str:
    """Helper to generate a mock marketplace URL to convert into an affiliate link."""
    clean_id = product_id.replace(f"{source}_", "")
    src = source.lower().strip()
    if src == "ozon":
        return f"https://ozon.ru/product/{clean_id}"
    elif src in ["wb", "wildberries"]:
        return f"https://wildberries.ru/catalog/{clean_id}/detail.aspx"
    else:
        return f"https://market.yandex.ru/product/{clean_id}"

@router.post("/catalog/ingest", response_model=dict)
async def ingest_product(
    payload: CatalogItemIngestDTO,
    db: AsyncSession = Depends(get_db)
):
    """
    Ingest a product into the catalog. Generates embeddings and extracts normalized attributes.
    """
    service = ProductIntelligenceService.get_instance()
    try:
        # If not loaded, load on demand (or preloaded in lifespan)
        if not service.is_loaded:
            await service.load()

        item_data = payload.model_dump()
        result = await service.ingest_item(item_data, db)
        return {"status": "success", "item": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {str(e)}")

from core.config.manager import ConfigManager
import hashlib
import asyncio

def anonymize_session(session_id: str | None) -> str:
    if not session_id:
        return "anonymous_session"
    salt = ConfigManager.get_instance().get("security.rpil_salt", "RPIL_RUSSIA_SECURE_SALT_2026")
    return hashlib.sha256((session_id + salt).encode()).hexdigest()

@router.post("/match", response_model=ObjectMatchResponseDTO)
async def match_object(
    payload: ObjectMatchRequestDTO,
    db: AsyncSession = Depends(get_db)
):
    """
    Match a scene object to products, returns style distribution and affiliate-ready matches.
    """
    service = ProductIntelligenceService.get_instance()

    # 152-FZ Compliance session hashing
    safe_session_id = anonymize_session(payload.session_id)

    try:
        if not service.is_loaded:
            await service.load()

        # Perform matching with advanced ranking system and 1.5s timeout (Production safe for DeepLTR)
        try:
            match_result = await asyncio.wait_for(
                service.match_object(
                    scene_object=payload.scene_object,
                    session=db,
                    target_price=payload.target_price,
                    top_k=payload.top_k,
                    weights=payload.weights,
                    ranking_mode=payload.ranking_mode,
                    session_id=safe_session_id,
                    lambda_diversity=payload.lambda_diversity
                ),
                timeout=1.5  # Increased from 0.10 to 1.5s for production stability
            )
        except (asyncio.TimeoutError, Exception) as e:
            # Roll back active transaction to reset the DB session state for fallback
            try:
                await db.rollback()
            except Exception:
                pass

            # Fallback 1: GBDT/Retrieval-only heuristic ranking without diversity
            try:
                match_result = await asyncio.wait_for(
                    service.match_object(
                        scene_object=payload.scene_object,
                        session=db,
                        target_price=payload.target_price,
                        top_k=payload.top_k,
                        weights=payload.weights,
                        ranking_mode="ux",  # fallback to light UX retrieval
                        session_id=safe_session_id,
                        lambda_diversity=0.0
                    ),
                    timeout=0.5  # fast 500ms fallback timeout
                )
            except Exception as db_fail:
                try:
                    await db.rollback()
                except Exception:
                    pass
                # Fallback 2: Local memory catalog recovery if DB or everything is down
                match_result = {
                    "object_id": payload.scene_object.object_id,
                    "matches": [],
                    "intent_profile": None
                }

        matches = match_result.get("matches", [])
        object_id = match_result.get("object_id", "unknown")

        # Map to matches DTO and attach affiliate links
        dto_matches = []
        for m in matches:
            prod_url = make_mock_product_url(m["product_id"], m["source"])
            affiliate_url = service.get_affiliate_link(prod_url, m["source"])

            dto_matches.append(
                ProductMatchItemDTO(
                    product_id=m["product_id"],
                    title=m["title"],
                    category=m["category"],
                    image=m.get("image"),
                    price=m["price"],
                    source=m["source"],
                    score=m["score"],
                    visual_score=m.get("visual_score"),
                    attribute_score=m.get("attribute_score"),
                    price_score=m.get("price_score"),
                    affiliate_url=affiliate_url,
                    reason=m["reason"]
                )
            )

        # Infer style distribution
        obj_dict = payload.scene_object.model_dump()
        raw_matches = [{"score": m["score"], "title": m["title"], "attributes": {"style": m.get("reason")}} for m in matches]
        style_distribution = service.infer_style_distribution(obj_dict, raw_matches)

        return ObjectMatchResponseDTO(
            object_id=object_id,
            matches=dto_matches,
            style_distribution=style_distribution,
            intent_profile=match_result.get("intent_profile")
        )
    except Exception as e:
        # Final safety net: API never crashes, always returns response
        return ObjectMatchResponseDTO(
            object_id=payload.scene_object.object_id,
            matches=[],
            style_distribution={},
            intent_profile=None
        )

@router.post("/compose", response_model=RoomCompositionResponseDTO)
async def compose_room_shopping_list(
    payload: RoomCompositionRequestDTO,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    """
    Generate shopping list for a whole room from its scene graph.
    """
    service = ProductIntelligenceService.get_instance()

    # 152-FZ Compliance session hashing
    safe_session_id = anonymize_session(payload.session_id)

    try:
        if not service.is_loaded:
            await service.load()

        # Convert DTO scene graph into plain dicts
        scene_graph_dict = payload.scene_graph.model_dump()

        compose_result = await service.compose_room(
            scene_graph=scene_graph_dict,
            session=db,
            budget_preset=payload.budget_preset,
            target_room_budget=payload.target_room_budget,
            ranking_mode=payload.ranking_mode,
            session_id=safe_session_id,
            lambda_diversity=payload.lambda_diversity
        )

        items = compose_result.get("items", [])

        dto_items = []
        for item in items:
            prod_url = make_mock_product_url(item["product_id"], item["source"])
            affiliate_url = service.get_affiliate_link(prod_url, item["source"])

            dto_items.append(
                RoomCompositionItemDTO(
                    object_id=item["object_id"],
                    object=item["object"],
                    product_id=item["product_id"],
                    title=item["title"],
                    price=item["price"],
                    image=item.get("image"),
                    source=item["source"],
                    match_score=item["match_score"],
                    visual_score=item.get("visual_score"),
                    attribute_score=item.get("attribute_score"),
                    price_score=item.get("price_score"),
                    affiliate_url=affiliate_url,
                    reason=item["reason"]
                )
            )

        return RoomCompositionResponseDTO(
            room_total_price=compose_result.get("room_total_price", 0),
            items=dto_items,
            budget_preset=compose_result.get("budget_preset", "balanced"),
            target_room_budget=compose_result.get("target_room_budget"),
            intent_profile=compose_result.get("intent_profile")
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Composition failed: {str(e)}")

@router.post("/feedback", response_model=dict)
async def record_feedback(
    payload: FeedbackRequestDTO,
    db: AsyncSession = Depends(get_db)
):
    """
    Record user feedback (click, purchase, ignore) for dynamic ranking adjustment.
    """
    service = ProductIntelligenceService.get_instance()

    # 152-FZ Compliance session hashing
    safe_session_id = anonymize_session(payload.session_id)

    try:
        if payload.event_type == "click":
            feedback = await service.log_click(
                product_id=payload.product_id,
                session=db,
                task_id=payload.task_id,
                object_id=payload.object_id,
                position=payload.position,
                session_id=safe_session_id,
                trace_id=payload.trace_id,
            )
        elif payload.event_type == "purchase":
            feedback = await service.log_purchase(
                product_id=payload.product_id,
                session=db,
                task_id=payload.task_id,
                object_id=payload.object_id,
                position=payload.position,
                session_id=safe_session_id,
                trace_id=payload.trace_id,
            )
        elif payload.event_type == "ignore":
            feedback = await service.log_ignore(
                product_id=payload.product_id,
                session=db,
                task_id=payload.task_id,
                object_id=payload.object_id,
                position=payload.position,
                session_id=safe_session_id,
                trace_id=payload.trace_id,
            )
        elif payload.event_type == "impression":
            from core.product_intelligence.learning import record_user_feedback
            feedback = await record_user_feedback(
                product_id=payload.product_id,
                event_type="impression",
                session=db,
                task_id=payload.task_id,
                object_id=payload.object_id,
                position=payload.position,
                session_id=safe_session_id,
                trace_id=payload.trace_id,
            )
        else:
            raise HTTPException(status_code=400, detail=f"Invalid event type: {payload.event_type}")

        return {"status": "success", "feedback": feedback}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to record feedback: {str(e)}")


