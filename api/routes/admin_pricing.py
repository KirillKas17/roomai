import secrets
from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from pydantic import BaseModel
from core.database.session import get_db
from core.database.repositories.admin_repository import AdminRepository
from core.config.manager import ConfigManager
from core.logging.logger import get_logger

router = APIRouter(prefix="/admin/pricing", tags=["Admin Pricing"])
logger = get_logger()
config = ConfigManager.get_instance()

async def verify_admin(x_admin_token: Optional[str] = Header(None)):
    expected = config.get("security.admin_token")
    # SECURITY FIX: Use constant-time comparison to prevent timing attacks
    if not expected or not x_admin_token or not secrets.compare_digest(x_admin_token, expected):
        logger.warning("Admin access denied: Invalid or missing token")
        raise HTTPException(status_code=403, detail="Invalid admin token")

class PricingPlanUpdate(BaseModel):
    id: str
    name: str
    description: str
    price_rub: float
    credits_amount: int
    duration_days: int = 30
    is_active: int = 1
    is_subscription: int = 1

@router.get("/")
async def list_plans(
    active_only: bool = False,
    db: AsyncSession = Depends(get_db),
    _ = Depends(verify_admin)
):
    repo = AdminRepository(db)
    plans = await repo.get_all_plans(active_only)
    return plans

@router.post("/")
async def create_or_update_plan(
    plan: PricingPlanUpdate,
    db: AsyncSession = Depends(get_db),
    _ = Depends(verify_admin)
):
    repo = AdminRepository(db)
    new_plan = await repo.upsert_plan(plan.model_dump())
    await db.commit()
    return new_plan

@router.get("/analytics")
async def get_business_analytics(
    db: AsyncSession = Depends(get_db),
    _ = Depends(verify_admin)
):
    repo = AdminRepository(db)
    return await repo.get_business_analytics()
