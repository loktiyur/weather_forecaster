import asyncio
import datetime as dt

import structlog
from sqlalchemy.exc import SQLAlchemyError

from app.core.events import LocationSearched
from app.services.stats.repository import SearchEventRepository

log = structlog.get_logger(__name__)

# Searches are kept this long: what people typed is personal, and no statistic looks further back.
RETENTION = dt.timedelta(days=90)
CLEANUP_INTERVAL = dt.timedelta(days=1)


class StatsService:
    """Records searches (an event handler) and deletes the expired ones.

    Statistics never break the app: when Postgres is down, a search is not recorded and the
    cleanup tries again the next day; both are only logged.
    """

    def __init__(self, events: SearchEventRepository) -> None:
        self._events = events

    async def record(self, event: LocationSearched) -> None:
        try:
            await self._events.add(event)
        except (SQLAlchemyError, OSError) as exc:  # OSError: refused or timed out
            log.warning("search_event_not_saved", error=str(exc))

    async def delete_expired(self, now: dt.datetime | None = None) -> int:
        cutoff = (now or dt.datetime.now(dt.UTC)) - RETENTION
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
