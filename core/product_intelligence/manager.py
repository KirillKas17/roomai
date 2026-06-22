from typing import Any, Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from core.logging.logger import get_logger
from core.providers.registry import ProviderRegistry, ProviderType
from core.product_intelligence.catalog import (
    HFCLIPProvider,
    VisionAttributeExtractor,
    ingest_catalog_item,
    normalize_attribute
)
from core.product_intelligence.matching import match_object_to_products
from core.product_intelligence.style import infer_style
from core.product_intelligence.composition import build_room_shopping_list
from core.product_intelligence.revenue import generate_affiliate_url, track_product_click
from core.product_intelligence.learning import record_user_feedback, calculate_product_boost

logger = get_logger()

class ProductIntelligenceService:
    _instance: Optional['ProductIntelligenceService'] = None

    def __init__(self):
        self.clip = HFCLIPProvider()
        self.extractor = VisionAttributeExtractor(self.clip)
        self.sam_provider = None
        self.is_loaded = False

    @classmethod
    def get_instance(cls) -> 'ProductIntelligenceService':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def load(self) -> None:
        """
        Load CLIP / Vision models into memory.
        """
        if self.is_loaded:
            return
        logger.info("Initializing ProductIntelligenceService models...")
        await self.clip.load()
        try:
            self.sam_provider = ProviderRegistry.get_instance().get(ProviderType.VISION, "sam")
        except Exception:
            self.sam_provider = None
        self.is_loaded = True

    async def unload(self) -> None:
        """
        Unload models from memory to free VRAM.
        """
        if not self.is_loaded:
            return
        logger.info("Unloading ProductIntelligenceService models...")
        await self.clip.unload()
        self.is_loaded = False

    async def ingest_item(self, item_data: dict[str, Any], session: AsyncSession) -> dict[str, Any]:
        """
        Ingest a new catalog product (extract embedding/attributes, normalize, store).
        """
        return await ingest_catalog_item(
            item_data=item_data,
            session=session,
            clip_provider=self.clip,
            attr_extractor=self.extractor
        )

    async def match_object(
        self,
        scene_object: Any,
        session: AsyncSession,
        target_price: Optional[float] = None,
        top_k: int = 10,
        weights: Optional[Dict[str, float]] = None,
        ranking_mode: str = "ux",
        session_id: Optional[str] = None,
        lambda_diversity: float = 0.0
    ) -> dict[str, Any]:
        """
        Match a single object to catalog items, with weights, prices, and advanced ranking controls.
        Includes sponsored product injection.
        """
        result = await match_object_to_products(
            scene_object=scene_object,
            session=session,
            clip_provider=self.clip,
            target_price=target_price,
            top_k=top_k,
            weights=weights,
            ranking_mode=ranking_mode,
            session_id=session_id,
            lambda_diversity=lambda_diversity,
            sam_provider=self.sam_provider
        )

        # Inject sponsored items if available
        if result.get("matches"):
            from core.product_intelligence.sponsored import inject_sponsored_items
            result["matches"] = await inject_sponsored_items(
                ranked_items=result["matches"],
                session=session,
                session_id=session_id
            )

        return result

    def infer_style_distribution(
        self,
        scene_object: Dict[str, Any],
        matches: List[Dict[str, Any]]
    ) -> Dict[str, float]:
        """
        Get the style distribution of an object based on its matches.
        """
        return infer_style(scene_object, matches)

    async def compose_room(
        self,
        scene_graph: Any,
        session: AsyncSession,
        budget_preset: str = "balanced",
        target_room_budget: Optional[float] = None,
        ranking_mode: str = "ux",
        session_id: Optional[str] = None,
        lambda_diversity: float = 0.0
    ) -> dict[str, Any]:
        """
        Combine matches for all objects in the scene graph into a shopping list, with coherence checks.
        Includes sponsored product injection for individual items.
        """
        result = await build_room_shopping_list(
            scene_graph=scene_graph,
            session=session,
            clip_provider=self.clip,
            budget_preset=budget_preset,
            target_room_budget=target_room_budget,
            ranking_mode=ranking_mode,
            session_id=session_id,
            lambda_diversity=lambda_diversity,
            sam_provider=self.sam_provider
        )

        # Inject sponsored items into the composition
        if result.get("items"):
            from core.product_intelligence.sponsored import inject_sponsored_items
            result["items"] = await inject_sponsored_items(
                ranked_items=result["items"],
                session=session,
                session_id=session_id
            )

        return result

    async def log_click(
        self,
        product_id: str,
        session: AsyncSession,
        task_id: Optional[str] = None,
        object_id: Optional[str] = None,
        position: Optional[int] = None,
        session_id: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> dict[str, Any]:
        feedback = await record_user_feedback(
            product_id=product_id,
            event_type="click",
            session=session,
            task_id=task_id,
            object_id=object_id,
            position=position,
            session_id=session_id,
            trace_id=trace_id,
        )
        return feedback

    async def log_purchase(
        self,
        product_id: str,
        session: AsyncSession,
        task_id: Optional[str] = None,
        object_id: Optional[str] = None,
        position: Optional[int] = None,
        session_id: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> dict[str, Any]:
        feedback = await record_user_feedback(
            product_id=product_id,
            event_type="purchase",
            session=session,
            task_id=task_id,
            object_id=object_id,
            position=position,
            session_id=session_id,
            trace_id=trace_id,
        )
        return feedback

    async def log_ignore(
        self,
        product_id: str,
        session: AsyncSession,
        task_id: Optional[str] = None,
        object_id: Optional[str] = None,
        position: Optional[int] = None,
        session_id: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> dict[str, Any]:
        feedback = await record_user_feedback(
            product_id=product_id,
            event_type="ignore",
            session=session,
            task_id=task_id,
            object_id=object_id,
            position=position,
            session_id=session_id,
            trace_id=trace_id,
        )
        return feedback

    def get_affiliate_link(self, url: str, source: str) -> str:
        """
        Generate an affiliate link from the raw URL.
        """
        return generate_affiliate_url(url, source)
