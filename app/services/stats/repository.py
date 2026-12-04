"""SQL for the stats service's table. The only module of the service that writes SQL.

The read queries are plain SQL (`text()`): they are what this service is about, and reading
them as SQL is easier than as Python. They join `weather.locations` and
`weather.location_names` for the names and countries of places, read-only: the one place
where a service reads another service's tables (ARCHITECTURE.md §8.3). No weather code is
imported, and the integration tests run these queries against the real tables.
"""

import datetime as dt
import uuid
from typing import Any, cast

from sqlalchemy import CursorResult, delete, insert, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.auth.models import UserRow
from app.core.events import LocationSearched
from app.core.language import Language
from app.services.stats.models import SearchEventRow
from app.services.stats.schemas import DayCount, PlaceCount, PopularPlace, UnresolvedSearch


class StatsUnavailableError(Exception):
    """The statistics cannot be read (Postgres down, timeout, ...)."""


# The place's name in the requested language; otherwise in English; otherwise in any language
# it was stored in (a place is stored in the languages it was searched in).
_PLACE_NAMES = """
    JOIN weather.locations l ON l.id = c.location_id
    JOIN LATERAL (
        SELECT name, country, region FROM weather.location_names
        WHERE location_id = l.id
        ORDER BY language = :lang DESC, language = 'en' DESC, language
        LIMIT 1
    ) n ON true
"""

_POPULAR = text(f"""
    WITH c AS (
        SELECT location_id, count(*) AS searches
        FROM stats.search_events
        WHERE created_at >= :start AND created_at < :end AND location_id IS NOT NULL
        GROUP BY location_id
        HAVING count(*) >= :min_searches
    )
    SELECT rank() OVER (ORDER BY c.searches DESC) AS rank, c.searches,
           l.id, l.country_code, n.name, n.country, n.region
    FROM c {_PLACE_NAMES}
    WHERE CAST(:country AS text) IS NULL OR l.country_code = CAST(:country AS text)
    ORDER BY c.searches DESC, l.id
    LIMIT :limit
""")

_MY_TOP_PLACES = text(f"""
    WITH c AS (
        SELECT location_id, count(*) AS searches
        FROM stats.search_events
        WHERE user_id = :user_id AND created_at >= :start AND location_id IS NOT NULL
        GROUP BY location_id
    )
    SELECT c.searches, l.id, l.country_code, n.name, n.country, n.region
    FROM c {_PLACE_NAMES}
    ORDER BY c.searches DESC, l.id
    LIMIT :limit
""")

# Every day of the window from generate_series, so days without searches are 0, not missing.
# A search counts on its day in the user's time zone.
_MY_PER_DAY = text("""
    SELECT d.day::date AS date, count(e.id) AS searches
    FROM generate_series(CAST(:first_day AS date), CAST(:last_day AS date), interval '1 day')
         AS d(day)
    LEFT JOIN stats.search_events e
        ON e.user_id = :user_id AND e.created_at >= :start
        AND (e.created_at AT TIME ZONE :tz)::date = d.day::date
    GROUP BY d.day
    ORDER BY d.day
""")

# "Xqzzv" and "xqzzv" are one entry, shown in the spelling used last.
_MY_UNRESOLVED = text("""
    SELECT (array_agg(query ORDER BY created_at DESC))[1] AS query,
           count(*) AS searches, max(created_at) AS last_searched
    FROM stats.search_events
    WHERE user_id = :user_id AND created_at >= :start
          AND location_id IS NULL AND query IS NOT NULL
    GROUP BY lower(query)
    ORDER BY last_searched DESC
    LIMIT :limit
""")


class SearchEventRepository:
    """Opens one short session per call, so it can live as long as the app."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def add(self, event: LocationSearched) -> None:
        # The id comes from the login token, which can outlive its account: a user who no
        # longer exists is stored as a guest instead of failing the foreign key.
        user_id = (
            select(UserRow.id).where(UserRow.id == event.user_id).scalar_subquery()
            if event.user_id
            else None
        )
        row = {"query": event.query, "location_id": event.location_id, "user_id": user_id}
        async with self._sessions.begin() as session:
            await session.execute(insert(SearchEventRow).values(row))

    async def delete_older_than(self, cutoff: dt.datetime, batch_size: int = 10_000) -> int:
        """Deletes in batches, each its own short transaction, so a large cleanup never holds
        many rows locked at once. SKIP LOCKED: two app instances cleaning up at the same time
        take different rows instead of waiting for each other."""
        batch = (
            select(SearchEventRow.id)
            .where(SearchEventRow.created_at < cutoff)
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        deleted = 0
        while True:
            async with self._sessions.begin() as session:
                result = cast(
                    CursorResult[Any],
                    await session.execute(
                        delete(SearchEventRow).where(SearchEventRow.id.in_(batch))
                    ),
                )
            deleted += result.rowcount
            if result.rowcount < batch_size:
                return deleted

    async def popular(
        self,
        start: dt.datetime,
        end: dt.datetime,
        *,
        country: str | None,
        language: Language,
        min_searches: int,
        limit: int,
    ) -> list[PopularPlace]:
        """The most searched places in [start, end), ranked; ties share a rank."""
        params = {
            "start": start,
            "end": end,
            "country": country,
            "lang": language.value,
            "min_searches": min_searches,
            "limit": limit,
        }
        rows = await self._read(_POPULAR, params)
        return [PopularPlace.model_validate(row) for row in rows]

    async def my_top_places(
        self, user_id: uuid.UUID, start: dt.datetime, language: Language, limit: int
    ) -> list[PlaceCount]:
        params = {"user_id": user_id, "start": start, "lang": language.value, "limit": limit}
        rows = await self._read(_MY_TOP_PLACES, params)
        return [PlaceCount.model_validate(row) for row in rows]

    async def my_searches_per_day(
        self, user_id: uuid.UUID, start: dt.datetime, last_day: dt.date, tz: str
    ) -> list[DayCount]:
        """`start` is midnight of the first day in `tz`; every day up to `last_day` is listed."""
        first_day = start.date()
        params = {
            "user_id": user_id,
            "first_day": first_day,
            "last_day": last_day,
            "start": start,
            "tz": tz,
        }
        rows = await self._read(_MY_PER_DAY, params)
        return [DayCount.model_validate(row) for row in rows]

    async def my_unresolved(
        self, user_id: uuid.UUID, start: dt.datetime, limit: int
    ) -> list[UnresolvedSearch]:
        rows = await self._read(
            _MY_UNRESOLVED, {"user_id": user_id, "start": start, "limit": limit}
        )
        return [UnresolvedSearch.model_validate(row) for row in rows]

    async def _read(self, query: Any, params: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            async with self._sessions() as session:
                result = await session.execute(query, params)
                return [dict(row) for row in result.mappings()]
        except (SQLAlchemyError, OSError) as exc:  # OSError: refused or timed out
            raise StatsUnavailableError(str(exc)) from exc
