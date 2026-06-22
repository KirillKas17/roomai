from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .tracker import track
from core.database.models import AnalyticsEventDB
from core.database.session import get_db

router = APIRouter(tags=["Analytics"])


class EventIn(BaseModel):
    event_type: str = Field(max_length=64)
    event_category: str = Field(max_length=32)
    payload: Optional[dict[str, Any]] = Field(default=None)
    event_schema_version: int = Field(default=1)


@router.post("/events")
async def ingest_event(
    payload: EventIn,
    session_id: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    await track(
        event_type=payload.event_type,
        event_category=payload.event_category,
        payload=payload.payload,
        session_id=session_id,
        db=db,
        event_schema_version=payload.event_schema_version,
    )
    return {"status": "accepted"}


@router.get("/events/count")
async def event_count(
    event_type: Optional[str] = Query(default=None),
    event_category: Optional[str] = Query(default=None),
    since: Optional[datetime] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(func.count()).select_from(AnalyticsEventDB)
    if event_type:
        stmt = stmt.where(AnalyticsEventDB.event_type == event_type)
    if event_category:
        stmt = stmt.where(AnalyticsEventDB.event_category == event_category)
    if since:
        stmt = stmt.where(AnalyticsEventDB.timestamp >= since)
    result = await db.execute(stmt)
    count = result.scalar_one()
    return {"count": count}


__all__ = ["track", "track_async", "router"]
