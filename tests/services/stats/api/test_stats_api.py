"""The statistics endpoints over HTTP, on the real test Postgres with a fixed "now"."""

import datetime as dt
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import Settings
from app.core.db import Database, get_database
from app.core.language import Language
from app.main import create_app
from app.services.stats.dependencies import get_stats_service
from app.services.stats.repository import SearchEventRepository
from app.services.stats.service import StatsService
from app.services.weather.repository import LocationRepository
from app.services.weather.schemas import Location
from tests.doubles import InMemoryCache

POPULAR = "/api/v1/stats/popular"
MY_STATS = "/api/v1/me/stats"
REGISTER = "/api/v1/auth/register"

NOW = dt.datetime(2026, 12, 4, 22, 0, tzinfo=dt.UTC)  # 2 hours before midnight UTC
YESTERDAY = NOW - dt.timedelta(days=1)
PRAGUE = Location(
    id=3067696, name="Prague", country="Czechia", country_code="CZ", latitude=50.1, longitude=14.4
)


@pytest.fixture
def cache() -> InMemoryCache:
    return InMemoryCache()


@pytest.fixture
def app(settings: Settings, clean_database: Database, cache: InMemoryCache) -> FastAPI:
    application = create_app(settings)
    service = StatsService(SearchEventRepository(clean_database.sessions), cache, lambda: NOW)
    application.dependency_overrides[get_database] = lambda: clean_database
    application.dependency_overrides[get_stats_service] = lambda: service
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    # https: the login cookie is Secure.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as ac:
        yield ac


@pytest.fixture
async def offline_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    """A client for an app whose database is unreachable (see conftest)."""
    app = create_app(settings)
    database = Database(settings)
    service = StatsService(SearchEventRepository(database.sessions))
    app.dependency_overrides[get_stats_service] = lambda: service
    app.dependency_overrides[get_database] = lambda: database
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as ac:
        yield ac
    await database.dispose()


async def search(database: Database, times: int, *, at: dt.datetime = YESTERDAY) -> None:
    async with database.engine.begin() as connection:
        for _ in range(times):
            await connection.execute(
                text("INSERT INTO stats.search_events (location_id, created_at) VALUES (:id, :at)"),
                {"id": PRAGUE.id, "at": at},
            )


@pytest.mark.postgres
async def test_popular_places(client: AsyncClient, clean_database: Database) -> None:
    await LocationRepository(clean_database.sessions).save([PRAGUE], Language.EN)
    await search(clean_database, 3)

    response = await client.get(POPULAR, params={"country": "cz"})

    assert response.status_code == 200
    assert response.json() == {
        "first_day": "2026-11-27",
        "last_day": "2026-12-03",
        "places": [
            {
                "id": PRAGUE.id,
                "name": "Prague",
                "country": "Czechia",
                "country_code": "CZ",
                "region": None,
                "searches": 3,
                "rank": 1,
            }
        ],
    }
    # Valid until midnight UTC, for everyone.
    assert response.headers["Cache-Control"] == "public, max-age=7200"


@pytest.mark.postgres
async def test_popular_places_are_cached_until_midnight(
    client: AsyncClient, clean_database: Database, cache: InMemoryCache
) -> None:
    await LocationRepository(clean_database.sessions).save([PRAGUE], Language.EN)
    first = await client.get(POPULAR)
    await search(clean_database, 3)  # new searches do not change today's answer

    second = await client.get(POPULAR)

    assert first.json()["places"] == second.json()["places"] == []
    assert cache.ttls == {"stats:popular:2026-12-04:7::en:10": 7200}


@pytest.mark.postgres
async def test_my_stats_need_a_login(client: AsyncClient) -> None:
    response = await client.get(MY_STATS)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.postgres
async def test_my_stats(client: AsyncClient, clean_database: Database) -> None:
    await LocationRepository(clean_database.sessions).save([PRAGUE], Language.EN)
    registered = await client.post(
        REGISTER, json={"email": "anna@example.com", "password": "correct horse"}
    )
    user_id = registered.json()["id"]
    async with clean_database.engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO stats.search_events (query, location_id, user_id, created_at) "
                "VALUES ('Prague', :id, :user_id, :at), ('Xqzzv', NULL, :user_id, :at)"
            ),
            {"id": PRAGUE.id, "user_id": user_id, "at": NOW},
        )

    # 22:00 UTC is already the next day in Tokyo (UTC+9).
    response = await client.get(MY_STATS, params={"days": 2, "tz": "Asia/Tokyo"})

    assert response.status_code == 200
    body = response.json()
    assert (body["first_day"], body["last_day"], body["total"]) == ("2026-12-04", "2026-12-05", 2)
    assert body["per_day"] == [
        {"date": "2026-12-04", "searches": 0},
        {"date": "2026-12-05", "searches": 2},
    ]
    assert [p["name"] for p in body["top_places"]] == ["Prague"]
    assert [u["query"] for u in body["unresolved"]] == ["Xqzzv"]
    assert response.headers["Cache-Control"] == "private, no-store"


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"days": 5}, "days"),
        ({"country": "CZE"}, "country"),
        ({"limit": 21}, "limit"),
        ({"lang": "de"}, "lang"),
    ],
)
async def test_invalid_popular_parameters(
    offline_client: AsyncClient, params: dict[str, str | int], field: str
) -> None:
    response = await offline_client.get(POPULAR, params=params)

    assert response.status_code == 422
    assert [d["field"] for d in response.json()["error"]["details"]] == [field]


@pytest.mark.postgres
@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"days": 91}, "days"),  # searches are kept 90 days
        ({"days": 0}, "days"),
        ({"tz": "Mars/Olympus"}, "tz"),
        ({"tz": "../etc/passwd"}, "tz"),
    ],
)
async def test_invalid_my_stats_parameters(
    client: AsyncClient, params: dict[str, str | int], field: str
) -> None:
    await client.post(REGISTER, json={"email": "anna@example.com", "password": "correct horse"})

    response = await client.get(MY_STATS, params=params)

    assert response.status_code == 422
    assert [d["field"] for d in response.json()["error"]["details"]] == [field]


async def test_unavailable_statistics_are_a_503(offline_client: AsyncClient) -> None:
    response = await offline_client.get(POPULAR)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "STATS_UNAVAILABLE"
    assert "Cache-Control" not in response.headers
