from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any, Optional

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.config.manager import ConfigManager
from core.database.models import AnalyticsEventDB

_CONFIG = ConfigManager.get_instance()
_SALT = _CONFIG.get("security.rpil_salt", "RPIL_RUSSIA_SECURE_SALT_2026")


def _hash_session(session_id: Optional[str]) -> str:
    if not session_id:
        return "anonymous_session"
    return hashlib.sha256((session_id + _SALT).encode()).hexdigest()


async def track(
    *,
    event_type: str,
    event_category: str,
    payload: Optional[dict[str, Any]] = None,
    session_id: Optional[str] = None,
    user_hash: Optional[str] = None,
    db: AsyncSession,
    timestamp: Optional[datetime] = None,
    event_schema_version: int = 1,
) -> AnalyticsEventDB:
    """Append analytics event. Non-blocking contract: caller should not depend on delivery."""
    event = AnalyticsEventDB(
        timestamp=timestamp or datetime.utcnow(),
        user_hash=user_hash or _hash_session(session_id),
        session_id=session_id,
        event_type=event_type,
        event_category=event_category,
        event_schema_version=event_schema_version,
        payload_json=payload or {},
    )
    db.add(event)
    try:
        await db.commit()
    except Exception:
        # Analytics must never break user flow.
        try:
            await db.rollback()
        except Exception:
            pass
    return event
