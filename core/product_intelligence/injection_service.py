import random
from typing import Any, Dict, List, Optional
from sqlalchemy import select, and_, func
from core.database.session import AsyncSessionLocal
from core.database.models import AffiliateProductDB, SponsorCampaignDB, SponsorProductDB
from core.logging.logger import get_logger

logger = get_logger()

class SponsoredInjectionService:
    """
    Engine for injecting partner products directly into the AI generation pipeline.
    Matches products by style, category, and priority rules.
    """
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def get_injection_payload(
        self,
        style: str,
        room_type: str,
        detected_objects: List[Dict[str, Any]],
        max_items: int = 3
    ) -> List[Dict[str, Any]]:
        """
        Determines which products should be injected into the current generation.
        Returns a list of product metadata for the prompt/image-ref composer.
        """
        async with AsyncSessionLocal() as session:
            # 1. Identify target slots (what objects are we looking to replace or place?)
            # Prioritize large furniture: sofa, bed, table, chair
            target_labels = [obj["label"] for obj in detected_objects if obj["confidence"] > 0.5]

            # 2. Fetch potential candidates from DB
            # Logic: (Sponsored with style match) OR (High priority with category match)
            stmt = (
                select(AffiliateProductDB, SponsorCampaignDB.priority_weight, SponsorCampaignDB.injection_frequency)
                .join(SponsorProductDB, SponsorProductDB.product_id == AffiliateProductDB.id)
                .join(SponsorCampaignDB, SponsorCampaignDB.campaign_id == SponsorProductDB.campaign_id)
                .where(and_(
                    SponsorCampaignDB.status == "active",
                    AffiliateProductDB.status == "active",
                    # Match style if campaign targets one, or if it's general
                    (SponsorCampaignDB.style_target == style) | (SponsorCampaignDB.style_target == None)
                ))
            )

            res = await session.execute(stmt)
            candidates = res.all()

            injected_items = []
            used_categories = set()

            # Shuffle to prevent visual repetition if multiple candidates exist
            random.shuffle(candidates)

            for prod, weight, freq in candidates:
                if len(injected_items) >= max_items:
                    break

                # Check frequency gate (Roll the dice)
                if random.random() > float(freq):
                    continue

                # Match category
                cat = prod.category_label.lower()
                if cat in used_categories:
                    continue

                # We prioritize replacing existing objects if they are in the same category
                is_replacement = False
                for obj in detected_objects:
                    if obj["label"].lower() == cat:
                        is_replacement = True
                        break

                injected_items.append({
                    "product_id": prod.id,
                    "title": prod.title,
                    "image_url": prod.image_url,
                    "marketplace": prod.marketplace,
                    "category": cat,
                    "is_replacement": is_replacement,
                    "visual_weight": min(1.0, float(weight) / 10.0) # Used for ControlNet/IP-Adapter influence
                })
                used_categories.add(cat)

            if injected_items:
                logger.info(f"[Sponsored Injection] Selected {len(injected_items)} items for style '{style}'")

            return injected_items
