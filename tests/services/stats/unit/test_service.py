"""`StatsService` never lets statistics break the app: database failures are only logged."""

import asyncio
import datetime as dt

from sqlalchemy.exc import OperationalError

from app.core.events import LocationSearched
from app.services.stats.repository import SearchEventRepository
from app.services.stats.service import RETENTION, StatsService
from tests.logs import json_logs

DOWN = OperationalError("INSERT", {}, Exception("connection refused"))


class FakeRepository(SearchEventRepository):
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.added: list[LocationSearched] = []
        self.cutoffs: list[dt.datetime] = []
        self.cleaned = asyncio.Event()

    async def add(self, event: LocationSearched) -> None:
        if self.fail:
            raise DOWN
        self.added.append(event)

    async def delete_older_than(self, cutoff: dt.datetime, batch_size: int = 10_000) -> int:
        self.cleaned.set()
        if self.fail:
            raise DOWN
        self.cutoffs.append(cutoff)
        return 3


async def test_a_search_is_recorded() -> None:
    repository = FakeRepository()

    await StatsService(repository).record(LocationSearched("Prague", 3067696, None))

    assert repository.added == [LocationSearched("Prague", 3067696, None)]


async def test_a_search_that_cannot_be_saved_is_only_logged() -> None:
    with json_logs() as lines:
        await StatsService(FakeRepository(fail=True)).record(LocationSearched("Prague", 1, None))

    [warning] = [line for line in lines() if line["event"] == "search_event_not_saved"]
    assert "connection refused" in warning["error"]


async def test_the_cleanup_deletes_what_is_older_than_the_retention() -> None:
    repository = FakeRepository()
    now = dt.datetime(2026, 12, 3, tzinfo=dt.UTC)

    with json_logs() as lines:
        deleted = await StatsService(repository).delete_expired(now)

    assert deleted == 3
    assert repository.cutoffs == [now - RETENTION]
    [info] = [line for line in lines() if line["event"] == "search_events_deleted"]
    assert info["count"] == 3


async def test_a_failed_cleanup_is_only_logged() -> None:
    with json_logs() as lines:
        deleted = await StatsService(FakeRepository(fail=True)).delete_expired()

    assert deleted == 0
    assert [line for line in lines() if line["event"] == "search_events_cleanup_failed"]


async def test_the_cleanup_loop_starts_at_once_and_stops_when_cancelled() -> None:
    repository = FakeRepository()
    task = asyncio.create_task(StatsService(repository).run_cleanup())

    await asyncio.wait_for(repository.cleaned.wait(), timeout=1)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)

    assert len(repository.cutoffs) == 1
    assert task.cancelled()
