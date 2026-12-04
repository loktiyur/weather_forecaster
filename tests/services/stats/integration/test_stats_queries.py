"""The statistics queries on the real test Postgres, with a fixed "now".

Searches are inserted with explicit times, so the window edges are tested exactly.
"""

import datetime as dt
import uuid

import pytest
from sqlalchemy import text

from app.core.db import Database
from app.core.language import Language
from app.services.stats.repository import SearchEventRepository
from app.services.stats.service import StatsService
from app.services.weather.repository import LocationRepository
from app.services.weather.schemas import Location

pytestmark = pytest.mark.postgres

NOW = dt.datetime(2026, 12, 4, 10, 0, tzinfo=dt.UTC)  # a Friday, 11:00 in Prague
TODAY = NOW.date()
PRAGUE = Location(
    id=3067696, name="Prague", country="Czechia", country_code="CZ", latitude=50.1, longitude=14.4
)
PRAGUE_UK = PRAGUE.model_copy(update={"name": "Прага", "country": "Чехія"})
BRNO = Location(id=3078610, name="Brno", country_code="CZ", latitude=49.2, longitude=16.6)
KYIV_UK = Location(
    id=703448, name="Київ", country="Україна", country_code="UA", latitude=50.5, longitude=30.5
)
BRATISLAVA = Location(
    id=3060972, name="Bratislava", country_code="SK", latitude=48.1, longitude=17.1
)


@pytest.fixture
async def service(clean_database: Database) -> StatsService:
    places = LocationRepository(clean_database.sessions)
    await places.save([PRAGUE, BRNO, BRATISLAVA], Language.EN)
    await places.save([PRAGUE_UK, KYIV_UK], Language.UK)  # Kyiv only has a Ukrainian name
    return StatsService(SearchEventRepository(clean_database.sessions), clock=lambda: NOW)


async def search(
    database: Database,
    at: dt.datetime,
    location_id: int | None,
    *,
    times: int = 1,
    query: str = "x",
    user_id: uuid.UUID | None = None,
) -> None:
    async with database.engine.begin() as connection:
        for _ in range(times):
            await connection.execute(
                text(
                    "INSERT INTO stats.search_events (query, location_id, user_id, created_at) "
                    "VALUES (:query, :location_id, :user_id, :at)"
                ),
                {"query": query, "location_id": location_id, "user_id": user_id, "at": at},
            )


async def add_user(database: Database, email: str) -> uuid.UUID:
    async with database.engine.begin() as connection:
        user_id = await connection.scalar(
            text("INSERT INTO auth.users (email, password_hash) VALUES (:e, 'x') RETURNING id"),
            {"e": email},
        )
    assert isinstance(user_id, uuid.UUID)
    return user_id


def days_ago(days: int, hour: int = 12) -> dt.datetime:
    return dt.datetime.combine(TODAY - dt.timedelta(days=days), dt.time(hour), dt.UTC)


# --- Popular places ---------------------------------------------------------------------


async def ranking(
    service: StatsService, days: int = 7, country: str | None = None, limit: int = 10
) -> list[tuple[int, str, int]]:
    result, _ = await service.popular(days, country=country, language=Language.EN, limit=limit)
    return [(place.rank, place.name, place.searches) for place in result.places]


async def test_popular_counts_complete_days_only(
    service: StatsService, clean_database: Database
) -> None:
    await search(clean_database, NOW, PRAGUE.id, times=5)  # today: not counted yet
    await search(clean_database, days_ago(7, hour=0), BRNO.id, times=3)  # first day: counted
    await search(clean_database, days_ago(8, hour=23), BRATISLAVA.id, times=3)  # too early

    result, _ = await service.popular(7, country=None, language=Language.EN, limit=10)

    assert (result.first_day, result.last_day) == (
        TODAY - dt.timedelta(days=7),
        TODAY - dt.timedelta(days=1),
    )
    assert [(place.name, place.searches) for place in result.places] == [("Brno", 3)]


async def test_a_place_needs_three_searches(
    service: StatsService, clean_database: Database
) -> None:
    await search(clean_database, days_ago(1), PRAGUE.id, times=3)
    await search(clean_database, days_ago(1), BRNO.id, times=2)
    await search(clean_database, days_ago(1), None, times=5)  # found nothing: never popular

    assert await ranking(service) == [(1, "Prague", 3)]


async def test_most_searched_first_and_ties_share_a_rank(
    service: StatsService, clean_database: Database
) -> None:
    await search(clean_database, days_ago(1), PRAGUE.id, times=3)
    await search(clean_database, days_ago(2), BRNO.id, times=5)
    await search(clean_database, days_ago(3), BRATISLAVA.id, times=3)

    # Ties in a fixed order (by id), so the list does not change between computations.
    assert await ranking(service) == [(1, "Brno", 5), (2, "Bratislava", 3), (2, "Prague", 3)]
    assert await ranking(service, limit=1) == [(1, "Brno", 5)]


async def test_thirty_days(service: StatsService, clean_database: Database) -> None:
    await search(clean_database, days_ago(20), PRAGUE.id, times=3)

    assert await ranking(service) == []
    assert await ranking(service, days=30) == [(1, "Prague", 3)]


async def test_one_country(service: StatsService, clean_database: Database) -> None:
    await search(clean_database, days_ago(1), PRAGUE.id, times=4)
    await search(clean_database, days_ago(1), BRATISLAVA.id, times=3)

    # Ranked within the country.
    assert await ranking(service, country="SK") == [(1, "Bratislava", 3)]


async def test_names_in_the_language_else_english_else_any(
    service: StatsService, clean_database: Database
) -> None:
    await search(clean_database, days_ago(1), PRAGUE.id, times=5)
    await search(clean_database, days_ago(1), BRNO.id, times=4)
    await search(clean_database, days_ago(1), KYIV_UK.id, times=3)

    result, _ = await service.popular(7, country=None, language=Language.UK, limit=10)
    assert [(p.name, p.country) for p in result.places] == [
        ("Прага", "Чехія"),  # Ukrainian
        ("Brno", None),  # no Ukrainian name: English
        ("Київ", "Україна"),  # no English name either: the one there is
    ]
    assert result.places[0].id == PRAGUE.id
    assert result.places[0].country_code == "CZ"


async def test_a_place_that_was_never_stored_is_left_out(
    service: StatsService, clean_database: Database
) -> None:
    # Storing the place failed at search time: there is no name to show.
    await search(clean_database, days_ago(1), 999, times=3)

    assert await ranking(service) == []


# --- My statistics ----------------------------------------------------------------------


async def test_my_stats_counts_only_my_searches(
    service: StatsService, clean_database: Database
) -> None:
    anna = await add_user(clean_database, "anna@example.com")
    boris = await add_user(clean_database, "boris@example.com")
    await search(clean_database, NOW, PRAGUE.id, times=2, user_id=anna)  # today counts
    await search(clean_database, days_ago(2), BRNO.id, user_id=anna)
    await search(clean_database, days_ago(1), BRATISLAVA.id, times=4, user_id=boris)
    await search(clean_database, days_ago(1), BRATISLAVA.id, times=4)  # guests

    stats = await service.my_stats(anna, 3, tz="UTC", language=Language.EN)

    assert (stats.first_day, stats.last_day, stats.total) == (
        TODAY - dt.timedelta(days=2),
        TODAY,
        3,
    )
    assert [(p.name, p.searches) for p in stats.top_places] == [("Prague", 2), ("Brno", 1)]
    assert [(d.date, d.searches) for d in stats.per_day] == [
        (TODAY - dt.timedelta(days=2), 1),
        (TODAY - dt.timedelta(days=1), 0),  # no searches: still listed
        (TODAY, 2),
    ]


async def test_my_days_are_counted_in_my_time_zone(
    service: StatsService, clean_database: Database
) -> None:
    anna = await add_user(clean_database, "anna@example.com")
    # 23:30 UTC yesterday is already today in Prague (UTC+1 in December).
    await search(
        clean_database, days_ago(1, hour=23) + dt.timedelta(minutes=30), PRAGUE.id, user_id=anna
    )

    utc = await service.my_stats(anna, 2, tz="UTC", language=Language.EN)
    prague = await service.my_stats(anna, 2, tz="Europe/Prague", language=Language.EN)

    assert [d.searches for d in utc.per_day] == [1, 0]
    assert [d.searches for d in prague.per_day] == [0, 1]


async def test_my_window_starts_at_midnight_of_the_first_day(
    service: StatsService, clean_database: Database
) -> None:
    anna = await add_user(clean_database, "anna@example.com")
    await search(clean_database, days_ago(1, hour=0), PRAGUE.id, user_id=anna)
    await search(clean_database, days_ago(2, hour=23), BRNO.id, user_id=anna)

    stats = await service.my_stats(anna, 2, tz="UTC", language=Language.EN)

    assert [p.name for p in stats.top_places] == ["Prague"]
    assert stats.total == 1


async def test_my_top_places_are_five(service: StatsService, clean_database: Database) -> None:
    anna = await add_user(clean_database, "anna@example.com")
    places = LocationRepository(clean_database.sessions)
    extra = [Location(id=100 + i, name=f"Place {i}", latitude=10, longitude=10) for i in range(6)]
    await places.save(extra, Language.EN)
    for i, place in enumerate(extra):
        await search(clean_database, days_ago(1), place.id, times=i + 1, user_id=anna)

    stats = await service.my_stats(anna, 7, tz="UTC", language=Language.EN)

    assert [p.name for p in stats.top_places] == [f"Place {i}" for i in (5, 4, 3, 2, 1)]


async def test_my_unresolved_searches_once_per_name_latest_first(
    service: StatsService, clean_database: Database
) -> None:
    anna = await add_user(clean_database, "anna@example.com")
    await search(clean_database, days_ago(3), None, query="xqzzv", user_id=anna)
    await search(clean_database, days_ago(1), None, query="Xqzzv", user_id=anna)
    await search(clean_database, days_ago(2), None, query="Atlantis", user_id=anna)
    await search(clean_database, days_ago(1), PRAGUE.id, query="Prague", user_id=anna)
    await search(clean_database, days_ago(1), None, query="Boris typed this")  # a guest

    stats = await service.my_stats(anna, 7, tz="UTC", language=Language.EN)

    assert [(u.query, u.searches, u.last_searched) for u in stats.unresolved] == [
        ("Xqzzv", 2, days_ago(1)),  # the latest spelling
        ("Atlantis", 1, days_ago(2)),
    ]
