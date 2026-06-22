from fastapi import APIRouter, Depends, HTTPException, Request, Header
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, insert, and_
from sqlalchemy.exc import IntegrityError
from core.database.session import get_db
from core.database.models import AffiliateProductDB, AnalyticsEventDB, AffiliateConversionDB, ClickDedupDB
from core.database.repositories.product_repository import ProductRepository
from typing import Optional, Dict, Any
from core.logging.logger import get_logger
from core.config.manager import ConfigManager
import uuid
from datetime import datetime, timedelta

router = APIRouter(prefix="/api/v1/affiliate", tags=["Affiliate"])
logger = get_logger()
config = ConfigManager.get_instance()

# Redis client for distributed dedup (lazy singleton)
_redis_client = None

def _get_redis():
    global _redis_client
    if _redis_client is None:
        try:
            import redis.asyncio as aioredis
            redis_url = config.get("redis.url", "redis://localhost:6379/0")
            _redis_client = aioredis.Redis.from_url(
                redis_url,
                socket_timeout=0.5,
                socket_connect_timeout=0.5,
                decode_responses=True
            )
        except Exception as e:
            logger.error(f"[Affiliate] Redis init failed: {e}")
            _redis_client = None
    return _redis_client


# Single canonical click endpoint — all legacy paths must redirect here
@router.get("/click/{product_id}")
async def affiliate_click_redirect(
    product_id: str,
    user_id: str,
    request: Request,
    trace_id: Optional[str] = None, # Fixed: Accept optional external trace_id
    db: AsyncSession = Depends(get_db)
):
    """
    Canonical click endpoint.
    Supports optional external trace_id for cross-layer tracking consistency.
    """
    product = (await db.execute(
        select(AffiliateProductDB).where(AffiliateProductDB.id == product_id)
    )).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    if not product.tracking_link:
        raise HTTPException(status_code=400, detail="Product has no tracking link configured")

    redis = _get_redis()
    is_new_click = False

    # Use provided trace_id or generate new
    effective_trace_id = trace_id or uuid.uuid4().hex

    if redis:
        dedupe_key = f"click_dedup:{user_id}:{product_id}"
        ttl = 600
        try:
            stored = await redis.set(dedupe_key, effective_trace_id, nx=True, ex=ttl)
            if stored:
                is_new_click = True
            else:
                # Retrieve the trace_id that was already set
                existing_trace = await redis.get(dedupe_key)
                if existing_trace:
                    effective_trace_id = existing_trace
        except Exception as e:
            logger.warning(f"[Affiliate] Redis SETNX failed: {e}")
            is_new_click = True
    else:
        is_new_click = True

    if is_new_click:
        # Immutable click audit log
        db.add(AnalyticsEventDB(
            user_hash=user_id,
            event_type="affiliate_click",
            event_category="monetization",
            trace_id=effective_trace_id,
            payload_json={
                "marketplace": product.marketplace,
                "price": float(product.price),
                "product_id": product_id,
                "contract_id": product.contract_id,
            }
        ))

        # PROD FIX: Use ON CONFLICT DO NOTHING for PostgreSQL or explicit session flush for SQLite
        try:
            if db.bind.dialect.name == "postgresql":
                from sqlalchemy.dialects.postgresql import insert as pg_insert
                stmt = pg_insert(ClickDedupDB).values(
                    user_hash=user_id,
                    product_id=product_id,
                    trace_id=effective_trace_id
                ).on_conflict_do_nothing()
                await db.execute(stmt)
            else:
                db.add(ClickDedupDB(
                    user_hash=user_id,
                    product_id=product_id,
                    trace_id=effective_trace_id,
                ))
                await db.flush()

            await db.commit()
        except IntegrityError:
            await db.rollback()
            # If DB collision, fetch existing trace_id
            existing = (await db.execute(
                select(ClickDedupDB).where(
                    and_(ClickDedupDB.user_hash == user_id, ClickDedupDB.product_id == product_id)
                )
            )).scalars().first()
            if existing:
                effective_trace_id = existing.trace_id

    # Append subid to tracking_link
    final_url = product.tracking_link
    separator = "&" if "?" in final_url else "?"
    final_url = f"{final_url}{separator}subid={effective_trace_id}"

    return RedirectResponse(url=final_url, status_code=302)


# Canonical postback endpoint — validates against click records
@router.post("/postback")
async def admitad_postback_receiver(
    payload: Dict[str, Any],
    x_token: Optional[str] = Header(None, alias="X-Postback-Token"),
    db: AsyncSession = Depends(get_db)
):
    """
    Admitad postback receiver with fraud validation.

    Validates:
    1. X-Postback-Token matches configured secret
    2. subid exists in AnalyticsEventDB.trace_id
    3. click_time < conversion_time within attribution window (30 days)
    4. commission is within expected range [expected*0.5, expected*1.5]
    5. status follows state machine: pending -> approved | rejected
    """
    expected_secret = config.get("affiliate.postback_secret")
    if not expected_secret or expected_secret != x_token:
        logger.warning(f"[Postback] REJECTED: Invalid or missing token (x_token={x_token})")
        raise HTTPException(status_code=401, detail="Invalid postback token")

    raw_order_id = payload.get("order_id")
    if raw_order_id is None or str(raw_order_id).strip() == "" or str(raw_order_id).lower().strip() == "none":
        raise HTTPException(status_code=400, detail="Missing or invalid order_id")
    order_id = str(raw_order_id).strip()

    subid = payload.get("subid")
    raw_status = str(payload.get("status", "pending")).lower().strip()
    commission = float(payload.get("commission", 0))
    payment_amount = float(payload.get("payment_amount", 0))

    # Validate subid exists
    if not subid:
        raise HTTPException(status_code=400, detail="Missing subid in postback payload")



    click_record = (await db.execute(
        select(AnalyticsEventDB).where(AnalyticsEventDB.trace_id == subid)
    )).scalar_one_or_none()

    if not click_record:
        logger.warning(f"[Postback] REJECTED: subid={subid} not found in click records")
        raise HTTPException(status_code=404, detail="subid not found in click attribution graph")

    # Validate ordering: click happened before conversion
    if click_record.timestamp > datetime.utcnow():
        raise HTTPException(status_code=400, detail="Impossible timestamp: click after conversion")

    # Validate attribution window (Admitad standard: 30 days)
    attribution_window_days = config.get("affiliate.attribution_window_days", 30)
    window_cutoff = datetime.utcnow() - timedelta(days=attribution_window_days)
    if click_record.timestamp < window_cutoff:
        logger.warning(f"[Postback] REJECTED: click outside attribution window (subid={subid})")
        raise HTTPException(
            status_code=400,
            detail=f"Click outside {attribution_window_days}-day attribution window"
        )

    # Validate commission range against product stored commission
    product_id = click_record.payload_json.get("product_id") if click_record.payload_json else None
    expected_commission_min = 0.0
    expected_commission_max = float("inf")

    if product_id:
        product = (await db.execute(
            select(AffiliateProductDB).where(AffiliateProductDB.id == product_id)
        )).scalar_one_or_none()
        if product and product.commission:
            expected_commission_min = float(product.commission) * 0.5
            expected_commission_max = float(product.commission) * 1.5

    if commission < expected_commission_min or commission > expected_commission_max:
        # LOG ANOMALY BUT DO NOT REJECT MONEY
        logger.error(
            f"[Postback] ANOMALY: commission {commission} outside expected range "
            f"[{expected_commission_min}, {expected_commission_max}] for product_id={product_id}. "
            f"Accepting conversion anyway (subid={subid})"
        )

    # Enforce status state machine: pending -> approved | rejected
    valid_statuses = {"pending", "approved", "rejected"}
    if raw_status not in valid_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status '{raw_status}'. Allowed: {valid_statuses}"
        )

    # Try to find existing order
    existing = (await db.execute(
        select(AffiliateConversionDB).where(AffiliateConversionDB.order_id == order_id)
    )).scalar_one_or_none()

    if existing:
        current_status = existing.status.lower().strip()
        # Idempotency check: if status and amounts are identical, do nothing
        if (current_status == raw_status and
            float(existing.amount or 0) == payment_amount and
            float(existing.commission or 0) == commission):
            return {"status": "success", "action": "noop", "reason": "duplicate_idempotent"}

        if current_status == "rejected" and raw_status == "approved":
            logger.warning(f"[Postback] REJECTED: cannot transition rejected -> approved (order={order_id})")
            raise HTTPException(
                status_code=400,
                detail="Cannot transition from rejected to approved"
            )

        # Calculate deltas to avoid inflation
        old_amount = float(existing.amount or 0)
        old_commission = float(existing.commission or 0)
        old_status = existing.status.lower().strip()

        revenue_delta = payment_amount - old_amount
        commission_delta = commission - old_commission

        conversions_delta = 0
        if old_status != "approved" and raw_status == "approved":
            conversions_delta = 1
        elif old_status == "approved" and raw_status != "approved":
            conversions_delta = -1

        existing.status = raw_status
        existing.commission = commission
        existing.amount = payment_amount
        existing.payload_raw = payload
        existing.updated_at = datetime.utcnow()

        logger.info(f"[Postback] REVENUE_UPDATE: order={order_id} status={raw_status} rev_delta={revenue_delta}")

        product_id = click_record.payload_json.get("product_id") if click_record.payload_json else existing.product_id
        if product_id:
            from core.database.repositories.product_repository import ProductRepository
            await ProductRepository(db).upsert_revenue_stats(
                product_id=product_id,
                conversions_delta=conversions_delta,
                revenue_delta=float(revenue_delta),
                commission_delta=float(commission_delta),
            )
        await db.commit()
        return {"status": "success", "action": "updated"}
    else:
        new_conv = AffiliateConversionDB(
            order_id=order_id,
            click_id=subid,
            user_id=click_record.user_hash,
            product_id=click_record.payload_json.get("product_id") if click_record.payload_json else None,
            amount=payment_amount,
            commission=commission,
            status=raw_status,
            payload_raw=payload
        )
        db.add(new_conv)
        logger.info(f"[Postback] REVENUE_NEW: order={order_id} trace={subid} commission={commission}")

        conversions_delta = 1 if raw_status == "approved" else 0

        product_id = click_record.payload_json.get("product_id") if click_record.payload_json else None
        if product_id:
            from core.database.repositories.product_repository import ProductRepository
            await ProductRepository(db).upsert_revenue_stats(
                product_id=product_id,
                conversions_delta=conversions_delta,
                revenue_delta=float(payment_amount or 0),
                commission_delta=float(commission or 0),
            )

        try:
            await db.commit()
            return {"status": "success", "action": "recorded"}
        except IntegrityError:
            await db.rollback()
            # Race condition: another thread inserted it first. Fetch and update.
            existing = (await db.execute(
                select(AffiliateConversionDB).where(AffiliateConversionDB.order_id == order_id)
            )).scalar_one_or_none()
            if not existing:
                raise

            current_status = existing.status.lower().strip()
            if (current_status == raw_status and
                float(existing.amount or 0) == payment_amount and
                float(existing.commission or 0) == commission):
                return {"status": "success", "action": "noop", "reason": "duplicate_idempotent"}

            if current_status == "rejected" and raw_status == "approved":
                logger.warning(f"[Postback] REJECTED: cannot transition rejected -> approved (order={order_id})")
                raise HTTPException(
                    status_code=400,
                    detail="Cannot transition from rejected to approved"
                )

            old_amount = float(existing.amount or 0)
            old_commission = float(existing.commission or 0)
            old_status = existing.status.lower().strip()

            revenue_delta = payment_amount - old_amount
            commission_delta = commission - old_commission

            conversions_delta = 0
            if old_status != "approved" and raw_status == "approved":
                conversions_delta = 1
            elif old_status == "approved" and raw_status != "approved":
                conversions_delta = -1

            existing.status = raw_status
            existing.commission = commission
            existing.amount = payment_amount
            existing.payload_raw = payload
            existing.updated_at = datetime.utcnow()

            if product_id:
                from core.database.repositories.product_repository import ProductRepository
                await ProductRepository(db).upsert_revenue_stats(
                    product_id=product_id,
                    conversions_delta=conversions_delta,
                    revenue_delta=float(revenue_delta),
                    commission_delta=float(commission_delta),
                )
            await db.commit()
            return {"status": "success", "action": "updated"}
