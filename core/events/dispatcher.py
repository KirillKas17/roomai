import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class EventType(str, Enum):
    TASK_CREATED = "task.created"
    TASK_STARTED = "task.started"
    TASK_PROGRESS = "task.progress"
    TASK_COMPLETED = "task.completed"
    TASK_FAILED = "task.failed"
    ASSET_CREATED = "asset.created"
    MASK_CREATED = "mask.created"
    MASK_UPDATED = "mask.updated"
    VERSION_CREATED = "version.created"
    GENERATION_STARTED = "generation.started"
    GENERATION_COMPLETED = "generation.completed"
    GENERATION_FAILED = "generation.failed"


class BaseEvent(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: EventType
    timestamp: datetime = Field(default_factory=datetime.now)
    payload: dict[str, Any] = Field(default_factory=dict)
    trace_id: str | None = None


HandlerFunc = Callable[[BaseEvent], Awaitable[None]]


class EventDispatcher:
    def __init__(self) -> None:
        self._handlers: dict[EventType, list[HandlerFunc]] = {}

    def subscribe(self, event_type: EventType, handler: HandlerFunc) -> None:
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)

    async def dispatch(self, event: BaseEvent) -> None:
        if event.event_type in self._handlers:
            for handler in self._handlers[event.event_type]:
                await handler(event)
                
        try:
            task_id = event.payload.get("task_id")
            if task_id:
                from core.events.event_bus import get_event_bus
                bus = get_event_bus()
                event_json = event.model_dump_json(mode="json")
                await bus.publish(f"task:{task_id}", event_json)
                
                session_id = event.payload.get("session_id") or _task_to_session.get(task_id)
                if session_id:
                    await bus.publish(f"session:{session_id}", event_json)
        except Exception:
            pass


_dispatcher_instance = None
_task_to_session: dict[str, str] = {}

def register_task_session(task_id: str, session_id: str) -> None:
    _task_to_session[task_id] = session_id

def get_session_for_task(task_id: str) -> str | None:
    return _task_to_session.get(task_id)

def get_dispatcher() -> EventDispatcher:
    global _dispatcher_instance
    if _dispatcher_instance is None:
        _dispatcher_instance = EventDispatcher()
    return _dispatcher_instance
