from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Header, File, UploadFile
from api.dto.affiliate import (
    AffiliateProductDTO,
    AffiliateCategoryMappingDTO,
    AffiliateImportRequest,
    GeoSessionDTO,
    AffiliateContractDTO
)
from core.product_intelligence.affiliate_manager import AffiliateManager
from core.storage.asset_manager import AssetManager
from sqlalchemy import select, func
from core.database.models import (
    AffiliateProductDB,
    AffiliateCategoryMappingDB,
    GlobalGeoConfigDB,
    AffiliateContractDB,
    AffiliateConversionDB,
    AnalyticsEventDB,
    SponsorCampaignDB
)
from core.database.session import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from core.config.manager import ConfigManager
from core.logging.logger import get_logger

router = APIRouter()
manager = AffiliateManager()
logger = get_logger()

async def verify_admin_access(x_admin_token: Optional[str] = Header(None)):
    """Security gate for production admin."""
    config = ConfigManager.get_instance()
    expected = config.get("security.admin_token")
    if not expected or x_admin_token != expected:
        logger.warning(f"Unauthorized admin affiliate access attempt with token: {x_admin_token[:4] if x_admin_token else 'None'}...")
        raise HTTPException(status_code=403, detail="Forbidden: Invalid Admin Token")

@router.post("/products/{product_id}/upload-photo", dependencies=[Depends(verify_admin_access)])
async def upload_product_photo(
    product_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    """Uploads a high-quality photo of a product to be used as an AI reference."""
    asset_mgr = AssetManager.get_instance()

    # Create a permanent system URI for the product photo
    uri = asset_mgr.create_uri(None, "products", file.filename.split('.')[-1])
    saved_uri = await asset_mgr.save_asset(uri, file.file)

    # Update product in DB
    stmt = select(AffiliateProductDB).where(AffiliateProductDB.id == product_id)
    product = (await db.execute(stmt)).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    product.image_url = saved_uri
    await db.commit()

    return {
        "status": "success",
        "uri": saved_uri,
        "public_url": asset_mgr.get_public_url(saved_uri)
    }

@router.get("/dashboard", dependencies=[Depends(verify_admin_access)])
async def get_dashboard(db: AsyncSession = Depends(get_db)):
    product_count = (await db.execute(select(func.count(AffiliateProductDB.id)))).scalar() or 0
    active_count = (await db.execute(
        select(func.count(AffiliateProductDB.id)).where(AffiliateProductDB.status == "active")
    )).scalar() or 0
    contract_count = (await db.execute(select(func.count(AffiliateContractDB.id)))).scalar() or 0

    # Financial metrics
    total_revenue = (await db.execute(
        select(func.sum(AffiliateConversionDB.amount)).where(AffiliateConversionDB.status == "approved")
    )).scalar() or 0.0
    total_commission = (await db.execute(
        select(func.sum(AffiliateConversionDB.commission)).where(AffiliateConversionDB.status == "approved")
    )).scalar() or 0.0
    total_clicks = (await db.execute(
        select(func.count(AnalyticsEventDB.id)).where(AnalyticsEventDB.event_type == "affiliate_click")
    )).scalar() or 0

    return {
        "active_products": active_count,
        "total_products": product_count,
        "active_contracts": contract_count,
        "revenue_total_usd": float(total_revenue),
        "commission_total_usd": float(total_commission),
        "clicks_total": total_clicks,
        "epc_usd": round(float(total_commission) / total_clicks, 3) if total_clicks > 0 else 0.0,
        "admitad_status": "connected"
    }

@router.get("/contracts", response_model=List[AffiliateContractDTO], dependencies=[Depends(verify_admin_access)])
async def list_contracts(db: AsyncSession = Depends(get_db)):
    stmt = select(AffiliateContractDB)
    res = (await db.execute(stmt)).scalars().all()
    return [AffiliateContractDTO.model_validate(c, from_attributes=True) for c in res]

@router.post("/contracts", dependencies=[Depends(verify_admin_access)])
async def create_contract(contract: AffiliateContractDTO, db: AsyncSession = Depends(get_db)):
    db_contract = AffiliateContractDB(**contract.model_dump())
    await db.merge(db_contract)
    await db.commit()
    return {"status": "success"}

@router.get("/geo/config", dependencies=[Depends(verify_admin_access)])
async def get_geo_config(db: AsyncSession = Depends(get_db)):
    stmt = select(GlobalGeoConfigDB)
    res = (await db.execute(stmt)).scalars().all()
    return res

@router.post("/geo/config", dependencies=[Depends(verify_admin_access)])
async def update_geo_config(region_id: str, is_allowed: bool, db: AsyncSession = Depends(get_db)):
    stmt = select(GlobalGeoConfigDB).where(GlobalGeoConfigDB.region_id == region_id)
    config = (await db.execute(stmt)).scalar_one_or_none()
    if not config:
        config = GlobalGeoConfigDB(region_id=region_id, name=region_id)
        db.add(config)
    config.is_allowed = 1 if is_allowed else 0
    await db.commit()
    return {"status": "success"}

@router.post("/import", dependencies=[Depends(verify_admin_access)])
async def trigger_import(req: AffiliateImportRequest):
    count = await manager.import_products_from_admitad(
        marketplace=req.marketplace,
        limit=req.limit
    )
    return {"status": "success", "imported": count}

@router.get("/mappings", response_model=List[AffiliateCategoryMappingDTO], dependencies=[Depends(verify_admin_access)])
async def get_mappings():
    return await manager.get_all_mappings()

@router.post("/mappings", dependencies=[Depends(verify_admin_access)])
async def create_mapping(mapping: AffiliateCategoryMappingDTO):
    await manager.update_mapping(mapping)
    return {"status": "success"}

@router.get("/products", response_model=List[AffiliateProductDTO], dependencies=[Depends(verify_admin_access)])
async def list_products(status: str = "active", db: AsyncSession = Depends(get_db)):
    stmt = select(AffiliateProductDB).where(AffiliateProductDB.status == status).limit(100)
    res = (await db.execute(stmt)).scalars().all()
    return [AffiliateProductDTO.model_validate(p, from_attributes=True) for p in res]

@router.patch("/products/{product_id}", dependencies=[Depends(verify_admin_access)])
async def update_product(product_id: str, updates: dict, db: AsyncSession = Depends(get_db)):
    stmt = select(AffiliateProductDB).where(AffiliateProductDB.id == product_id)
    product = (await db.execute(stmt)).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    for key, val in updates.items():
        if hasattr(product, key):
            setattr(product, key, val)

    await db.commit()
    return {"status": "success"}

@router.get("/campaigns", dependencies=[Depends(verify_admin_access)])
async def list_campaigns(db: AsyncSession = Depends(get_db)):
    """List all sponsored injection campaigns."""
    stmt = select(SponsorCampaignDB).order_by(SponsorCampaignDB.created_at.desc())
    res = await db.execute(stmt)
    campaigns = res.scalars().all()
    return campaigns

@router.get("/injections/log", dependencies=[Depends(verify_admin_access)])
async def get_injection_log(db: AsyncSession = Depends(get_db)):
    """Fetch recent product injections for analytics."""
    # This queries the Task metadata or a dedicated log table if created
    # For now, return mock/empty but ready for real data
    return []
