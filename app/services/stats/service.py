import asyncio
import datetime as dt
import uuid
from collections.abc import Callable
from zoneinfo import ZoneInfo

import structlog
from pydantic import TypeAdapter
from sqlalchemy.exc import SQLAlchemyError

from app.core.cache.aside import get_or_load
from app.core.cache.base import Cache
from app.core.events import LocationSearched
from app.core.language import Language
from app.services.stats import cache_keys
from app.services.stats.repository import SearchEventRepository
from app.services.stats.schemas import MyStatsResponse, PopularResponse

log = structlog.get_logger(__name__)

# Searches are kept this long: what people typed is personal, and no statistic looks further back.
RETENTION = dt.timedelta(days=90)
CLEANUP_INTERVAL = dt.timedelta(days=1)

# A place is listed as popular only after this many searches in the window, so one person's
# single lookup of their village never shows up in a public list.
MIN_POPULAR_SEARCHES = 3
MY_TOP_PLACES = 5
MY_UNRESOLVED = 10

_popular_adapter = TypeAdapter(PopularResponse)


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class StatsService:
    """Records searches (an event handler), deletes the expired ones, and counts them.

    Statistics never break the app: when Postgres is down, a search is not recorded and the
    cleanup tries again the next day; both are only logged. Reading statistics then fails
    with `StatsUnavailableError` (`503`).
    """

    def __init__(
        self,
        events: SearchEventRepository,
        cache: Cache | None = None,
        clock: Callable[[], dt.datetime] = _utc_now,
    ) -> None:
        self._events = events
        self._cache = cache
        self._clock = clock  # tests pass a fixed time

    async def popular(
        self, days: int, *, country: str | None, language: Language, limit: int
    ) -> tuple[PopularResponse, int]:
        """The most searched places of the last `days` complete UTC days, and how many seconds
        the answer stays valid (until midnight UTC, when the window moves on).

        Today is left out, so the answer is the same whenever it is computed during the day:
        it is cached until midnight, and a recomputation (a flushed cache) gives the same list.
        """
        now = self._clock()
        today = now.astimezone(dt.UTC).date()
        first_day = today - dt.timedelta(days=days)

        async def load() -> PopularResponse:
            places = await self._events.popular(
                _midnight(first_day, dt.UTC),
                _midnight(today, dt.UTC),
                country=country,
                language=language,
                min_searches=MIN_POPULAR_SEARCHES,
                limit=limit,
            )
            last_day = today - dt.timedelta(days=1)
            return PopularResponse(first_day=first_day, last_day=last_day, places=places)

        ttl = cache_keys.seconds_until_midnight(now)
        result, _ = await get_or_load(
            self._cache,
            cache_keys.popular_key(today, days, country, language, limit),
            ttl,
            _popular_adapter,
            load,
        )
        return result, ttl

    async def my_stats(
        self, user_id: uuid.UUID, days: int, *, tz: str, language: Language
    ) -> MyStatsResponse:
        """The user's own searches of the last `days` days, today included, counted in `tz`.
        Not cached: a search shows up at once."""
        zone = ZoneInfo(tz)
        today = self._clock().astimezone(zone).date()
        first_day = today - dt.timedelta(days=days - 1)
        start = _midnight(first_day, zone)
        per_day = await self._events.my_searches_per_day(user_id, start, today, tz)
        return MyStatsResponse(
            first_day=first_day,
            last_day=today,
            total=sum(day.searches for day in per_day),
            top_places=await self._events.my_top_places(user_id, start, language, MY_TOP_PLACES),
            per_day=per_day,
            unresolved=await self._events.my_unresolved(user_id, start, MY_UNRESOLVED),
        )

    async def record(self, event: LocationSearched) -> None:
        try:
            await self._events.add(event)
        except (SQLAlchemyError, OSError) as exc:  # OSError: refused or timed out
            log.warning("search_event_not_saved", error=str(exc))

    async def delete_expired(self, now: dt.datetime | None = None) -> int:
        cutoff = (now or self._clock()) - RETENTION
        try:
            deleted = await self._events.delete_older_than(cutoff)
        except (SQLAlchemyError, OSError) as exc:
            log.warning("search_events_cleanup_failed", error=str(exc))
            return 0
        log.info("search_events_deleted", count=deleted, before=cutoff.isoformat())
        return deleted

    async def run_cleanup(self) -> None:
        """Runs for as long as the app: a cleanup at startup, then once a day."""
        while True:
            await self.delete_expired()
            await asyncio.sleep(CLEANUP_INTERVAL.total_seconds())


def _midnight(day: dt.date, zone: dt.tzinfo) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(), zone)
