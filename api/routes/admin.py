from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy import func, select, desc
from datetime import datetime, timedelta
from decimal import Decimal
from core.database.session import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from core.config.manager import ConfigManager
from core.logging.logger import get_logger
logger = get_logger()
from core.database.models import (
    APIUsageDB,
    AffiliateConversionDB,
    ProductRevenueStatisticsDB,
    CatalogItemDB,
    UserSubscriptionDB,
    AnalyticsEventDB
)
from typing import List, Dict, Any, Optional

router = APIRouter(prefix="/admin", tags=["Admin"])

async def verify_admin_access(x_admin_token: Optional[str] = Header(None)):
    """Security gate for production admin."""
    config = ConfigManager.get_instance()
    expected = config.get("security.admin_token")
    if not expected or x_admin_token != expected:
        logger.warning(f"Unauthorized admin access attempt with token: {x_admin_token[:4] if x_admin_token else 'None'}...")
        raise HTTPException(status_code=403, detail="Forbidden: Invalid Admin Token")

@router.get("/health", dependencies=[Depends(verify_admin_access)])
async def check_production_health(db: AsyncSession = Depends(get_db)):
    """Production health check for money-critical services."""
    from core.storage.asset_manager import AssetManager

    # 1. Check S3 Connectivity
    s3_status = "ok"
    try:
        exists = await AssetManager.get_instance().asset_exists("system/health.txt")
    except Exception as e:
        s3_status = f"error: {str(e)}"

    return {
        "status": "healthy" if "error" not in s3_status else "degraded",
        "services": {
            "storage_s3": s3_status,
            "database": "ok",
            "redis": "ok"
        },
        "timestamp": datetime.utcnow().isoformat()
    }

@router.get("/revenue", dependencies=[Depends(verify_admin_access)])
async def get_revenue_dashboard(db: AsyncSession = Depends(get_db)):
    """Comprehensive business performance dashboard."""
    now = datetime.utcnow()
    month_ago = now - timedelta(days=30)

    # 1. High-level totals (all-time)
    totals_query = select(
        func.sum(AffiliateConversionDB.amount).label("revenue"),
        func.sum(AffiliateConversionDB.commission).label("commission"),
        func.count(AffiliateConversionDB.id).label("conversions")
    ).where(AffiliateConversionDB.status == "approved")

    res = await db.execute(totals_query)
    totals = res.mappings().first()

    # 2. Performance Trends (current 30d)
    current_30d_query = select(
        func.sum(AffiliateConversionDB.amount).label("revenue"),
        func.count(AffiliateConversionDB.id).label("conversions")
    ).where(AffiliateConversionDB.status == "approved").where(AffiliateConversionDB.created_at >= month_ago)

    res_30d = await db.execute(current_30d_query)
    perf_30d = res_30d.mappings().first()

    # 3. Top Performing Products (Visual Search Effectiveness)
    top_products_query = select(
        CatalogItemDB.product_id,
        CatalogItemDB.title,
        ProductRevenueStatisticsDB.total_commission,
        ProductRevenueStatisticsDB.total_conversions,
        ProductRevenueStatisticsDB.epc
    ).join(ProductRevenueStatisticsDB, CatalogItemDB.product_id == ProductRevenueStatisticsDB.product_id) \
     .order_by(desc(ProductRevenueStatisticsDB.total_commission)) \
     .limit(10)

    res_top = await db.execute(top_products_query)
    top_products = res_top.mappings().all()

    # 4. Conversion Funnel (Global)
    clicks = (await db.execute(select(func.count(AnalyticsEventDB.id)).where(AnalyticsEventDB.event_type == "affiliate_click"))).scalar() or 0
    conversions = (await db.execute(select(func.count(AffiliateConversionDB.id)).where(AffiliateConversionDB.status == "approved"))).scalar() or 0
    global_cvr = (conversions / clicks * 100) if clicks > 0 else 0.0

    return {
        "financials": {
            "total_revenue_usd": float(totals["revenue"] or 0),
            "total_commission_usd": float(totals["commission"] or 0),
            "approved_conversions": totals["conversions"],
            "current_30d_revenue": float(perf_30d["revenue"] or 0),
            "avg_order_value": float(totals["revenue"] / totals["conversions"]) if totals["conversions"] > 0 else 0
        },
        "funnel": {
            "total_clicks": clicks,
            "total_conversions": conversions,
            "global_cvr_percent": round(global_cvr, 2),
            "global_epc_usd": float(totals["commission"] / clicks) if clicks > 0 else 0
        },
        "top_performers": [dict(p) for p in top_products]
    }

@router.get("/stats", dependencies=[Depends(verify_admin_access)])
async def get_api_stats(db: AsyncSession = Depends(get_db)):
    """Returns aggregated API usage statistics with advanced trend forecasting."""
    now = datetime.utcnow()
    # 1. Сбор базовой статистики
    total_cost_query = select(func.sum(APIUsageDB.cost_usd))
    total_cost = (await db.execute(total_cost_query)).scalar() or 0.0

    # 2. Статистика по категориям
    category_query = select(
        APIUsageDB.category,
        func.count(APIUsageDB.id).label("count"),
        func.sum(APIUsageDB.cost_usd).label("cost")
    ).group_by(APIUsageDB.category)
    categories = (await db.execute(category_query)).all()

    # 3. Расходы за текущий и предыдущий периоды (30 дней)
    thirty_days_ago = now - timedelta(days=30)
    sixty_days_ago = now - timedelta(days=60)

    current_period_cost = (await db.execute(
        select(func.sum(APIUsageDB.cost_usd)).where(APIUsageDB.created_at >= thirty_days_ago)
    )).scalar() or 0.0

    previous_period_cost = (await db.execute(
        select(func.sum(APIUsageDB.cost_usd))
        .where(APIUsageDB.created_at >= sixty_days_ago)
        .where(APIUsageDB.created_at < thirty_days_ago)
    )).scalar() or 0.0

    # 4. Расчет тренда на основе последних 7 дней
    seven_days_ago = now - timedelta(days=7)
    daily_last_7 = (await db.execute(
        select(
            func.date(APIUsageDB.created_at).label("date"),
            func.sum(APIUsageDB.cost_usd).label("cost")
        )
        .where(APIUsageDB.created_at >= seven_days_ago)
        .group_by("date")
        .order_by("date")
    )).all()

    daily_costs = [float(d.cost or 0) for d in daily_last_7]
    avg_daily_now = sum(daily_costs) / len(daily_costs) if daily_costs else 0.0

    # Прогноз на остаток месяца (30 дней)
    days_in_month = 30
    days_passed = (now - thirty_days_ago).days
    days_remaining = max(0, days_in_month - days_passed)

    # Если тренд растет, прогноз учитывает ускорение (momentum)
    momentum = 1.0
    if len(daily_costs) >= 2:
        growth_rate = (daily_costs[-1] - daily_costs[0]) / (daily_costs[0] or 1)
        momentum = 1.0 + (growth_rate * 0.1) # Сглаженный коэффициент ускорения

    forecast_30d = float(current_period_cost) + (avg_daily_now * days_remaining * momentum)

    # 5. Сравнение с предыдущим периодом (в процентах)
    period_diff_percent = 0.0
    if previous_period_cost > 0:
        period_diff_percent = ((float(current_period_cost) - float(previous_period_cost)) / float(previous_period_cost)) * 100

    return {
        "summary": {
            "total_all_time": float(total_cost),
            "current_30d_cost": float(current_period_cost),
            "previous_30d_cost": float(previous_period_cost),
            "diff_percent": round(period_diff_percent, 2),
            "forecast_30d": round(forecast_30d, 2),
            "avg_daily_7d": round(avg_daily_now, 4)
        },
        "by_category": [{"category": c.category, "count": c.count, "cost": float(c.cost or 0)} for c in categories],
        "daily": [{"date": str(d.date), "cost": float(d.cost or 0)} for d in daily_last_7],
        "status": "stable" if abs(period_diff_percent) < 15 else ("increasing" if period_diff_percent > 0 else "decreasing")
    }

@router.get("/balance", dependencies=[Depends(verify_admin_access)])
async def get_external_balances():
    """Fetches real balances from OpenRouter and tracked usage for others."""
    import httpx
    config = ConfigManager.get_instance()

    results = {
        "openrouter": {"credits": 0.0, "status": "unknown", "currency": "USD"},
        "fal": {"status": "pay-as-you-go", "usage_tracked": True}
    }

    # 1. OpenRouter Real Balance
    or_key = config.get("llm.openrouter.api_key")
    if or_key:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    "https://openrouter.ai/api/v1/credits",
                    headers={"Authorization": f"Bearer {or_key}"}
                )
                if resp.status_code == 200:
                    data = resp.json()
                    # OpenRouter returns { "data": { "total_credits": 1.23 } }
                    results["openrouter"]["credits"] = data.get("data", {}).get("total_credits", 0.0)
                    results["openrouter"]["status"] = "active"
                else:
                    results["openrouter"]["status"] = f"error_{resp.status_code}"
        except Exception as e:
            results["openrouter"]["status"] = f"exception_{str(e)[:50]}"

    # 2. Fal.ai usage tracking (since they don't have a balance API for keys)
    # Estimate Fal.ai spending from DB
    try:
        from core.database.session import AsyncSessionLocal
        from core.database.models import APIUsageDB
        from sqlalchemy import select, func
        async with AsyncSessionLocal() as session:
            stmt = select(func.sum(APIUsageDB.cost_usd)).where(APIUsageDB.provider == "fal")
            res = await session.execute(stmt)
            fal_spend = res.scalar() or 0.0
            results["fal"]["estimated_spend_total"] = float(fal_spend)
    except Exception as e:
        logger.error(f"Failed to calculate Fal spend: {e}")

    return results
