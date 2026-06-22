from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, insert, func
from typing import List, Optional
from datetime import datetime

from core.database.session import get_db
from core.database.models import SponsorCampaignDB, SponsorProductDB, CatalogItemDB
from core.logging.logger import get_logger

logger = get_logger()
router = APIRouter(tags=["Partner"], prefix="/partner")

async def get_partner_id(x_partner_id: Optional[str] = Header(None)) -> str:
    if not x_partner_id:
        raise HTTPException(status_code=401, detail="X-Partner-Id header required")
    return x_partner_id

@router.get("/dashboard", response_model=dict)
async def partner_dashboard(
    partner_id: str = Depends(get_partner_id),
    db: AsyncSession = Depends(get_db)
):
    """
    Real-time partner dashboard with actual performance metrics.
    """
    from core.database.models import ProductRevenueStatisticsDB

    # 1. Get all campaigns to calculate total budget
    stmt_c = select(SponsorCampaignDB).where(SponsorCampaignDB.partner_name == partner_id)
    res_c = await db.execute(stmt_c)
    campaigns = res_c.scalars().all()
    camp_ids = [c.campaign_id for c in campaigns]

    # 2. Get performance stats for all products linked to these campaigns
    if camp_ids:
        stmt_s = select(
            func.sum(ProductRevenueStatisticsDB.total_impressions).label("impressions"),
            func.sum(ProductRevenueStatisticsDB.total_clicks).label("clicks"),
            func.sum(ProductRevenueStatisticsDB.total_revenue).label("revenue")
        ).join(
            SponsorProductDB, ProductRevenueStatisticsDB.product_id == SponsorProductDB.product_id
        ).where(SponsorProductDB.campaign_id.in_(camp_ids))

        res_s = await db.execute(stmt_s)
        stats = res_s.mappings().first()
    else:
        stats = {"impressions": 0, "clicks": 0, "revenue": 0.0}

    total_budget = sum(c.total_budget or 0 for c in campaigns)
    total_clicks = stats["clicks"] or 0
    total_impressions = stats["impressions"] or 0

    return {
        "partner_name": partner_id,
        "active_campaigns": len([c for c in campaigns if c.status == "active"]),
        "total_budget": total_budget,
        "total_spend": total_clicks * 0.15, # Mock: assuming fixed 0.15 CPC for now
        "ctr": round(total_clicks / total_impressions, 4) if total_impressions > 0 else 0.0,
        "impressions": total_impressions,
        "clicks": total_clicks,
        "estimated_sales_revenue": float(stats["revenue"] or 0.0)
    }

@router.get("/campaigns", response_model=List[dict])
async def list_campaigns(
    partner_id: str = Depends(get_partner_id),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(SponsorCampaignDB).where(SponsorCampaignDB.partner_name == partner_id)
    result = await db.execute(stmt)
    campaigns = result.scalars().all()
    return [
        {
            "campaign_id": c.campaign_id,
            "category_target": c.category_target,
            "daily_budget": c.daily_budget,
            "total_budget": c.total_budget,
            "bid_per_click": c.bid_per_click,
            "priority_weight": c.priority_weight,
            "status": c.status,
            "active_from": c.active_from.isoformat() if c.active_from else None,
            "active_to": c.active_to.isoformat() if c.active_to else None
        }
        for c in campaigns
    ]

@router.post("/campaigns", response_model=dict)
async def create_campaign(
    payload: dict,
    partner_id: str = Depends(get_partner_id),
    db: AsyncSession = Depends(get_db)
):
    import uuid
    campaign_id = f"camp_{partner_id}_{uuid.uuid4().hex[:8]}"

    campaign = SponsorCampaignDB(
        campaign_id=campaign_id,
        partner_name=partner_id,
        category_target=payload.get("category_target"),
        daily_budget=payload.get("daily_budget"),
        total_budget=payload.get("total_budget"),
        bid_per_click=payload.get("bid_per_click", 0),
        priority_weight=payload.get("priority_weight", 1),
        status="active",
        active_from=payload.get("active_from"),
        active_to=payload.get("active_to")
    )
    db.add(campaign)
    await db.commit()
    return {"status": "created", "campaign_id": campaign_id}

@router.post("/products", response_model=dict)
async def add_sponsored_product(
    payload: dict,
    partner_id: str = Depends(get_partner_id),
    db: AsyncSession = Depends(get_db)
):
    campaign_id = payload.get("campaign_id")

    stmt = select(SponsorCampaignDB).where(
        SponsorCampaignDB.campaign_id == campaign_id,
        SponsorCampaignDB.partner_name == partner_id
    )
    result = await db.execute(stmt)
    campaign = result.scalars().first()

    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    prod = SponsorProductDB(
        campaign_id=campaign_id,
        product_id=payload["product_id"],
        boosted_score=payload.get("boosted_score", 0)
    )
    db.add(prod)
    await db.commit()
    return {"status": "added", "product_id": payload["product_id"]}

@router.get("/products", response_model=List[dict])
async def list_sponsored_products(
    partner_id: str = Depends(get_partner_id),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(SponsorProductDB, SponsorCampaignDB).join(
        SponsorCampaignDB, SponsorProductDB.campaign_id == SponsorCampaignDB.campaign_id
    ).where(SponsorCampaignDB.partner_name == partner_id)
    result = await db.execute(stmt)
    rows = result.mappings().all()

    return [
        {
            "product_id": r.product_id,
            "campaign_id": r.campaign_id,
            "boosted_score": r.boosted_score
        }
        for r in rows
    ]
