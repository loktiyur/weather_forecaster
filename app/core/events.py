"""In-process events: one part of the app tells others that something happened, without
importing them and without waiting for them (ARCHITECTURE.md §6.2).

`publish` starts the subscribed handlers as background tasks and returns at once, so the
request that published is answered without waiting. A failing handler is logged and does not
affect the publisher. Events live in memory only: a crash loses the ones still being handled,
which is acceptable for what goes through here (statistics).
"""

import asyncio
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, cast

import structlog
from fastapi import Request

log = structlog.get_logger(__name__)

Handler = Callable[[Any], Awaitable[None]]


@dataclass(frozen=True)
class LocationSearched:
    """Someone asked for the weather of a place. Published by weather, recorded by stats."""

    query: str | None  # the name as typed; None when only an id was given
    location_id: int | None  # the place found; None when nothing matched
    user_id: uuid.UUID | None  # None for guests


class EventBus:
    def __init__(self, max_pending: int = 1000) -> None:
        self._handlers: defaultdict[type, list[Handler]] = defaultdict(list)
        self._tasks: set[asyncio.Task[None]] = set()
        # When handlers fall behind (a slow database), new events are dropped instead of
        # piling up in memory.
        self._max_pending = max_pending

    def subscribe[E](self, event_type: type[E], handler: Callable[[E], Awaitable[None]]) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, event: object) -> None:
        for handler in self._handlers[type(event)]:
            if len(self._tasks) >= self._max_pending:
                log.warning("event_dropped", event_type=type(event).__name__)
                continue
            task = asyncio.create_task(self._run(handler, event))
            # The loop keeps only weak references to tasks: without this set, one could be
            # garbage-collected before it finishes.
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def drain(self, timeout_seconds: float) -> None:
        """On shutdown: lets the running handlers finish, cancels those still running after
        `timeout_seconds`."""
        if not self._tasks:
            return
        _, pending = await asyncio.wait(set(self._tasks), timeout=timeout_seconds)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)

    @staticmethod
    async def _run(handler: Handler, event: object) -> None:
        try:
            await handler(event)
        except Exception:
            log.exception("event_handler_failed", event_type=type(event).__name__)


def get_events(request: Request) -> EventBus:
    """Created with the app; the services subscribe in the lifespan."""
    return cast(EventBus, request.app.state.events)
