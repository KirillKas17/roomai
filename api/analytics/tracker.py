import hashlib
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.config.manager import ConfigManager
from core.database.models import AnalyticsEventDB
from core.logging.logger import get_logger

logger = get_logger()
config = ConfigManager.get_instance()

EVENT_CATEGORIES = {
    "generation": ["generation_started", "generation_completed", "generation_failed"],
    "user": ["object_selected", "style_selected", "reroll", "subscription_started", "subscription_cancelled"],
    "vision": ["scene_analyzed", "object_detected", "surface_segmented"],
    "products": ["product_clicked", "product_impression", "product_saved"],
    "system": ["api_error", "fallback_triggered", "model_loaded", "model_unloaded"],
    "project": ["room_saved", "room_updated", "version_created"]
}

def _hash_session(session_id: Optional[str]) -> str:
    if not session_id:
        return "anonymous"
    salt = config.get("security.rpil_salt", "RPIL_RUSSIA_SECURE_SALT_2026")
    return hashlib.sha256((session_id + salt).encode()).hexdigest()

async def track(
    event_type: str,
    event_category: str,
    payload: Optional[dict[str, Any]] = None,
    session_id: Optional[str] = None,
    db: Optional[AsyncSession] = None,
    event_schema_version: int = 1
) -> dict[str, Any]:
    user_hash = _hash_session(session_id)
    now = datetime.utcnow()
    
    event = {
        "timestamp": now,
        "user_hash": user_hash,
        "session_id": session_id[:128] if session_id else None,
        "event_type": event_type[:64],
        "event_category": event_category[:32],
        "payload_json": payload,
        "event_schema_version": event_schema_version
    }
    
    if db:
        try:
            stmt = insert(AnalyticsEventDB).values(event)
            result = await db.execute(stmt)
            await db.commit()
            return {"status": "recorded", "id": result.inserted_primary_key[0] if result.inserted_primary_key else None}
        except Exception as e:
            logger.error(f"Analytics track failed: {e}")
            try:
                await db.rollback()
            except Exception:
                pass
            return {"status": "failed", "error": str(e)}
    
    return {"status": "accepted_no_db"}

async def track_async(
    event_type: str,
    event_category: str,
    payload: Optional[dict[str, Any]] = None,
    session_id: Optional[str] = None,
    event_schema_version: int = 1
) -> None:
    from core.product_intelligence.learning import FeedbackBatchBuffer
    user_hash = _hash_session(session_id)
    now = datetime.utcnow()
    
    event = {
        "timestamp": now.isoformat(),
        "user_hash": user_hash,
        "session_id": session_id[:128] if session_id else None,
        "event_type": event_type[:64],
        "event_category": event_category[:32],
        "payload_json": payload,
        "event_schema_version": event_schema_version
    }
    
    buffer = FeedbackBatchBuffer.get_instance()
    await buffer.start_loop()
    async with buffer.lock:
        buffer.buffer.append(event)
