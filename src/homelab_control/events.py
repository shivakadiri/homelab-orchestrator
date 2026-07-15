"""In-process event bus used to surface agent activity via ``/events``.

Vendored (trimmed) from ``homelab_core.events.bus`` — no JSONL persistence,
since the orchestrator has no ``data_dir`` concept of its own.
"""

from __future__ import annotations

import asyncio
import uuid
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field


class Event(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    type: str
    source: str
    target: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    duration_ms: float | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def to_graph_edge(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "source": self.source,
            "target": self.target or "unknown",
            "payload": self.payload,
            "error": self.error,
            "duration_ms": self.duration_ms,
            "timestamp": self.timestamp.isoformat(),
        }


Subscriber = Callable[[Event], Awaitable[None]]


class EventBus:
    """In-process event bus with a bounded ring buffer."""

    def __init__(self, max_events: int = 2000) -> None:
        self._events: deque[Event] = deque(maxlen=max_events)
        self._subscribers: list[Subscriber] = []
        self._queues: list[asyncio.Queue[Event]] = []
        self._lock = asyncio.Lock()

    def subscribe(self, callback: Subscriber) -> None:
        self._subscribers.append(callback)

    def add_queue(self) -> asyncio.Queue[Event]:
        q: asyncio.Queue[Event] = asyncio.Queue(maxsize=500)
        self._queues.append(q)
        return q

    def remove_queue(self, q: asyncio.Queue[Event]) -> None:
        if q in self._queues:
            self._queues.remove(q)

    async def emit(self, event: Event) -> Event:
        async with self._lock:
            self._events.append(event)

        for callback in list(self._subscribers):
            try:
                await callback(event)
            except Exception:
                pass

        for q in list(self._queues):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    q.put_nowait(event)
                except asyncio.QueueFull:
                    pass
        return event

    async def emit_type(
        self,
        type: str,
        source: str,
        *,
        target: str | None = None,
        payload: dict[str, Any] | None = None,
        error: str | None = None,
        duration_ms: float | None = None,
    ) -> Event:
        return await self.emit(
            Event(
                type=type,
                source=source,
                target=target,
                payload=payload or {},
                error=error,
                duration_ms=duration_ms,
            )
        )

    def recent(self, limit: int = 100, event_type: str | None = None) -> list[Event]:
        items = list(self._events)
        if event_type:
            items = [e for e in items if e.type == event_type or e.type.startswith(event_type)]
        return items[-limit:]

    async def stream(self) -> AsyncIterator[Event]:
        q = self.add_queue()
        try:
            while True:
                event = await q.get()
                yield event
        finally:
            self.remove_queue(q)


_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    global _bus
    if _bus is None:
        _bus = EventBus()
    return _bus


def reset_event_bus() -> EventBus:
    """Used by tests to avoid leaking events between cases."""
    global _bus
    _bus = EventBus()
    return _bus
