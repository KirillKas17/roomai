from typing import List, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from core.database.models import EventLogDB

class EventRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add_event(self, channel: str, message: str) -> int:
        db_event = EventLogDB(
            channel=channel,
            message=message
        )
        self.session.add(db_event)
        await self.session.commit()
        await self.session.refresh(db_event)
        return db_event.id

    async def get_events_from_seq(self, channel: str, from_seq_id: int) -> List[Tuple[int, str]]:
        result = await self.session.execute(
            select(EventLogDB)
            .where(EventLogDB.channel == channel, EventLogDB.id >= from_seq_id)
            .order_by(EventLogDB.id.asc())
        )
        return [(event.id, event.message) for event in result.scalars().all()]
