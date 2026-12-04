"""`/weather/current` tells statistics about each search through a `LocationSearched` event."""

import uuid

import pytest
import respx
from fastapi import FastAPI
from httpx import AsyncClient

from app.core.auth.router import COOKIE_NAME
from app.core.auth.security import create_token
from app.core.config import Settings
from app.core.events import EventBus, LocationSearched
from tests.services.weather.api.upstream import PLACE_URL, mock_forecast, mock_geocoding, mock_place

CURRENT = "/api/v1/weather/current"
FORECAST = "/api/v1/weather/forecast"
PRAGUE_ID = 3067696
KYIV_ID = 703448


@pytest.fixture
def published(app: FastAPI) -> list[LocationSearched]:
    """The events the app publishes, in order. Read them after `settle()`."""
    events: list[LocationSearched] = []

    async def record(event: LocationSearched) -> None:
        events.append(event)

    app.state.events.subscribe(LocationSearched, record)
    return events


async def settle(app: FastAPI) -> None:
    """Handlers run in the background: wait for them."""
    bus: EventBus = app.state.events
    await bus.drain(1)


async def test_a_found_place_is_published(
    app: FastAPI,
    client: AsyncClient,
    respx_mock: respx.MockRouter,
    published: list[LocationSearched],
) -> None:
    mock_geocoding(respx_mock)
    mock_forecast(respx_mock, "forecast_current")

    response = await client.get(CURRENT, params={"city": "Prague"})
    await settle(app)

    assert response.status_code == 200
    assert published == [LocationSearched("Prague", PRAGUE_ID, None)]


async def test_a_name_that_matches_nothing_is_published_without_a_place(
    app: FastAPI,
    client: AsyncClient,
    respx_mock: respx.MockRouter,
    published: list[LocationSearched],
) -> None:
    mock_geocoding(respx_mock, "geocoding_not_found")

    response = await client.get(CURRENT, params={"city": "Pragu"})
    await settle(app)

    assert response.status_code == 404
    assert published == [LocationSearched("Pragu", None, None)]


async def test_a_search_by_id_is_published_without_a_name(
    app: FastAPI,
    client: AsyncClient,
    respx_mock: respx.MockRouter,
    published: list[LocationSearched],
) -> None:
    mock_place(respx_mock, "place_kyiv_en")
    mock_forecast(respx_mock, "forecast_current")

    response = await client.get(CURRENT, params={"id": KYIV_ID})
    await settle(app)

    assert response.status_code == 200
    assert published == [LocationSearched(None, KYIV_ID, None)]


async def test_an_unknown_id_is_published_without_a_place(
    app: FastAPI,
    client: AsyncClient,
    respx_mock: respx.MockRouter,
    published: list[LocationSearched],
) -> None:
    respx_mock.get(PLACE_URL).respond(400, json={"error": True, "reason": "Location ID not found."})

    response = await client.get(CURRENT, params={"id": 999999999})
    await settle(app)

    assert response.status_code == 404
    assert published == [LocationSearched(None, None, None)]


async def test_a_logged_in_search_carries_the_user_id(
    app: FastAPI,
    client: AsyncClient,
    settings: Settings,
    respx_mock: respx.MockRouter,
    published: list[LocationSearched],
) -> None:
    mock_geocoding(respx_mock)
    mock_forecast(respx_mock, "forecast_current")
    user_id = uuid.uuid4()
    client.cookies.set(COOKIE_NAME, create_token(user_id, settings.jwt_secret, ttl_minutes=5))

    response = await client.get(CURRENT, params={"city": "Prague", "units": "metric"})
    await settle(app)

    assert response.status_code == 200
    assert published == [LocationSearched("Prague", PRAGUE_ID, user_id)]


async def test_an_invalid_token_counts_as_a_guest(
    app: FastAPI,
    client: AsyncClient,
    respx_mock: respx.MockRouter,
    published: list[LocationSearched],
) -> None:
    mock_geocoding(respx_mock)
    mock_forecast(respx_mock, "forecast_current")
    client.cookies.set(COOKIE_NAME, "not-a-token")

    await client.get(CURRENT, params={"city": "Prague", "units": "metric"})
    await settle(app)

    assert published == [LocationSearched("Prague", PRAGUE_ID, None)]


async def test_the_forecast_is_not_counted_again(
    app: FastAPI,
    client: AsyncClient,
    respx_mock: respx.MockRouter,
    published: list[LocationSearched],
) -> None:
    mock_geocoding(respx_mock)
    mock_forecast(respx_mock, "forecast_daily")

    response = await client.get(FORECAST, params={"city": "Prague"})
    await settle(app)

    assert response.status_code == 200
    assert published == []


async def test_an_upstream_failure_is_not_counted(
    app: FastAPI,
    client: AsyncClient,
    respx_mock: respx.MockRouter,
    published: list[LocationSearched],
) -> None:
    # The geocoder is down: we do not know whether the name exists, so nothing is recorded.
    mock_geocoding(respx_mock).respond(500)

    response = await client.get(CURRENT, params={"city": "Prague"})
    await settle(app)

    assert response.status_code == 502
    assert published == []
