"""`SearchEventRepository` and `stats.search_events`, on the real test Postgres."""

import datetime as dt
import uuid

import pytest
from sqlalchemy import text

from app.core.auth.models import UserRow
from app.core.db import Database
from app.core.events import LocationSearched
from app.services.stats.repository import SearchEventRepository
from app.services.stats.service import RETENTION, StatsService

pytestmark = pytest.mark.postgres

PRAGUE_ID = 3067696


@pytest.fixture
def repository(clean_database: Database) -> SearchEventRepository:
    return SearchEventRepository(clean_database.sessions)


async def rows(database: Database) -> list[tuple[str | None, int | None, uuid.UUID | None]]:
    async with database.engine.connect() as connection:
        result = await connection.execute(
            text("SELECT query, location_id, user_id FROM stats.search_events ORDER BY id")
        )
        return [tuple(row) for row in result]


async def add_user(database: Database) -> uuid.UUID:
    async with database.sessions.begin() as session:
        user = UserRow(email="anna@example.com", password_hash="x")
        session.add(user)
    return user.id


async def age(database: Database, days: int) -> None:
    """Moves every stored search `days` into the past."""
    async with database.engine.begin() as connection:
        await connection.execute(
            text("UPDATE stats.search_events SET created_at = now() - make_interval(days => :d)"),
            {"d": days},
        )


async def test_a_guest_search_is_stored(
    repository: SearchEventRepository, clean_database: Database
) -> None:
    await repository.add(LocationSearched("Prague", PRAGUE_ID, None))
    await repository.add(LocationSearched("Pragu", None, None))

    assert await rows(clean_database) == [("Prague", PRAGUE_ID, None), ("Pragu", None, None)]


async def test_a_user_search_keeps_the_user(
    repository: SearchEventRepository, clean_database: Database
) -> None:
    user_id = await add_user(clean_database)

    await repository.add(LocationSearched("Prague", PRAGUE_ID, user_id))

    assert await rows(clean_database) == [("Prague", PRAGUE_ID, user_id)]


async def test_a_token_of_a_deleted_account_is_stored_as_a_guest(
    repository: SearchEventRepository, clean_database: Database
) -> None:
    await repository.add(LocationSearched("Prague", PRAGUE_ID, uuid.uuid4()))

    assert await rows(clean_database) == [("Prague", PRAGUE_ID, None)]


async def test_deleting_an_account_keeps_its_searches_without_the_user(
    repository: SearchEventRepository, clean_database: Database
) -> None:
    user_id = await add_user(clean_database)
    await repository.add(LocationSearched("Prague", PRAGUE_ID, user_id))

    async with clean_database.engine.begin() as connection:
        await connection.execute(text("DELETE FROM auth.users"))

    assert await rows(clean_database) == [("Prague", PRAGUE_ID, None)]


async def test_old_searches_are_deleted_in_batches(
    repository: SearchEventRepository, clean_database: Database
) -> None:
    for _ in range(5):
        await repository.add(LocationSearched("Prague", PRAGUE_ID, None))
    await age(clean_database, 10)
    await repository.add(LocationSearched("Brno", None, None))  # new: stays

    cutoff = dt.datetime.now(dt.UTC) - dt.timedelta(days=5)
    deleted = await repository.delete_older_than(cutoff, batch_size=2)

    assert deleted == 5
    assert await rows(clean_database) == [("Brno", None, None)]


async def test_the_service_keeps_searches_for_90_days(
    repository: SearchEventRepository, clean_database: Database
) -> None:
    service = StatsService(repository)
    await service.record(LocationSearched("Prague", PRAGUE_ID, None))
    await age(clean_database, RETENTION.days - 1)

    assert await service.delete_expired() == 0

    await age(clean_database, RETENTION.days + 1)

    assert await service.delete_expired() == 1
    assert await rows(clean_database) == []
