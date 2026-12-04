"""SQL for the stats service's table. The only module of the service that writes SQL."""

import datetime as dt
from typing import Any, cast

from sqlalchemy import CursorResult, delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.auth.models import UserRow
from app.core.events import LocationSearched
from app.services.stats.models import SearchEventRow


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
