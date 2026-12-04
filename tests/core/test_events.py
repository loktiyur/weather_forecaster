"""The in-process event bus: handlers run in the background, failures stay with them."""

import asyncio
from dataclasses import dataclass

from app.core.events import EventBus
from tests.logs import json_logs


@dataclass(frozen=True)
class Happened:
    what: str


@dataclass(frozen=True)
class Other:
    pass


async def test_publish_returns_before_the_handler_runs() -> None:
    bus = EventBus()
    seen: list[Happened] = []

    async def handler(event: Happened) -> None:
        seen.append(event)

    bus.subscribe(Happened, handler)
    bus.publish(Happened("search"))

    assert seen == []  # not yet: publishing does not wait for the handlers
    await bus.drain(1)
    assert seen == [Happened("search")]


async def test_only_the_handlers_of_that_event_type_run() -> None:
    bus = EventBus()
    seen: list[tuple[str, object]] = []

    async def first(event: Happened) -> None:
        seen.append(("first", event))

    async def second(event: Happened) -> None:
        seen.append(("second", event))

    async def other(event: Other) -> None:
        seen.append(("other", event))

    bus.subscribe(Happened, first)
    bus.subscribe(Happened, second)
    bus.subscribe(Other, other)
    bus.publish(Happened("x"))
    await bus.drain(1)

    assert sorted(seen) == [("first", Happened("x")), ("second", Happened("x"))]


async def test_publishing_without_subscribers_does_nothing() -> None:
    bus = EventBus()
    bus.publish(Happened("nobody listens"))
    await bus.drain(1)


async def test_a_failing_handler_is_logged_and_the_others_still_run() -> None:
    bus = EventBus()
    seen: list[Happened] = []

    async def broken(event: Happened) -> None:
        raise RuntimeError("boom")

    async def working(event: Happened) -> None:
        seen.append(event)

    bus.subscribe(Happened, broken)
    bus.subscribe(Happened, working)
    with json_logs() as lines:
        bus.publish(Happened("x"))
        await bus.drain(1)

    assert seen == [Happened("x")]
    [failure] = [line for line in lines() if line["event"] == "event_handler_failed"]
    assert failure["event_type"] == "Happened"
    assert "boom" in failure["exception"]


async def test_events_beyond_the_limit_are_dropped() -> None:
    bus = EventBus(max_pending=2)
    release = asyncio.Event()
    handled: list[str] = []

    async def slow(event: Happened) -> None:
        await release.wait()
        handled.append(event.what)

    bus.subscribe(Happened, slow)
    with json_logs() as lines:
        for what in ("a", "b", "c"):
            bus.publish(Happened(what))
        release.set()
        await bus.drain(1)

    assert sorted(handled) == ["a", "b"]
    [dropped] = [line for line in lines() if line["event"] == "event_dropped"]
    assert dropped["event_type"] == "Happened"


async def test_drain_cancels_handlers_that_take_too_long() -> None:
    bus = EventBus()
    cancelled = asyncio.Event()

    async def stuck(event: Happened) -> None:
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    bus.subscribe(Happened, stuck)
    bus.publish(Happened("x"))
    await asyncio.sleep(0)  # let the handler start

    await bus.drain(0.01)

    assert cancelled.is_set()
