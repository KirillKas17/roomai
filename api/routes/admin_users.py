import secrets
from fastapi import APIRouter, Depends, HTTPException, Query, Header
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from core.database.session import get_db
from core.database.repositories.admin_repository import AdminRepository
from core.config.manager import ConfigManager
from core.logging.logger import get_logger

router = APIRouter(prefix="/admin/users", tags=["Admin Users"])
logger = get_logger()
config = ConfigManager.get_instance()

async def verify_admin(x_admin_token: Optional[str] = Header(None)):
    expected = config.get("security.admin_token")
    # SECURITY FIX: Use constant-time comparison to prevent timing attacks
    if not expected or not x_admin_token or not secrets.compare_digest(x_admin_token, expected):
        logger.warning("Admin access denied: Invalid or missing token")
        raise HTTPException(status_code=403, detail="Invalid admin token")

@router.get("/")
async def list_users(
    query: Optional[str] = Query(None),
    is_pro: Optional[int] = Query(None),
    is_blocked: Optional[int] = Query(None),
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    _ = Depends(verify_admin)
):
    repo = AdminRepository(db)
    users = await repo.search_users(query, is_pro, is_blocked, limit, offset)
    total = await repo.get_user_count()
    return {"users": users, "total": total}

@router.get("/{user_id}")
async def get_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    _ = Depends(verify_admin)
):
    repo = AdminRepository(db)
    user = await repo.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@router.post("/{user_id}/adjust-credits")
async def adjust_credits(
    user_id: str,
    amount: int,
    reason: str,
    admin_id: str = Header(...),
    db: AsyncSession = Depends(get_db),
    _ = Depends(verify_admin)
):
    repo = AdminRepository(db)
    tx = await repo.add_credit_transaction(user_id, amount, "admin_adjustment", reason)
    await repo.log_admin_action(user_id, "adjust_credits", admin_id, {"amount": amount, "reason": reason})
    await db.commit()
    return {"status": "ok", "transaction_id": tx.id}

@router.post("/{user_id}/block")
async def block_user(
    user_id: str,
    admin_id: str = Header(...),
    db: AsyncSession = Depends(get_db),
    _ = Depends(verify_admin)
):
    repo = AdminRepository(db)
    await repo.update_user(user_id, is_blocked=1)
    await repo.log_admin_action(user_id, "block", admin_id)
    await db.commit()
    return {"status": "ok"}

@router.post("/{user_id}/unblock")
async def unblock_user(
    user_id: str,
    admin_id: str = Header(...),
    db: AsyncSession = Depends(get_db),
    _ = Depends(verify_admin)
):
    repo = AdminRepository(db)
    await repo.update_user(user_id, is_blocked=0)
    await repo.log_admin_action(user_id, "unblock", admin_id)
    await db.commit()
    return {"status": "ok"}
