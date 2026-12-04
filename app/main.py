import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from urllib.parse import urlsplit

import structlog
from fastapi import APIRouter, FastAPI

from app.core import errors
from app.core.auth.router import router as auth_router
from app.core.cache.redis import RedisCache, create_redis_client
from app.core.config import DEV_JWT_SECRET, Settings, get_settings
from app.core.db import Database
from app.core.events import EventBus, LocationSearched
from app.core.health import router as health_router
from app.core.http import create_http_client
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.services.stats import errors as stats_errors
from app.services.stats.repository import SearchEventRepository
from app.services.stats.router import router as stats_router
from app.services.stats.service import StatsService
from app.services.weather import errors as weather_errors
from app.services.weather.cache_keys import CacheTtls
from app.services.weather.providers.factory import create_geocoding_client
from app.services.weather.providers.open_meteo_weather import OpenMeteoWeatherClient
from app.services.weather.repository import LocationRepository
from app.services.weather.router import router as weather_router
from app.services.weather.service import WeatherService

log = structlog.get_logger(__name__)

API_V1_PREFIX = "/api/v1"

# On shutdown, events still being handled get this long to finish.
EVENTS_DRAIN_SECONDS = 5

TAGS_METADATA = [
    {"name": "weather", "description": "Current weather and daily forecast for a city."},
    {"name": "locations", "description": "Resolve and disambiguate place names."},
    {"name": "auth", "description": "Accounts and login (a cookie)."},
    {"name": "stats", "description": "Popular places and my own search statistics."},
    {"name": "health", "description": "Service status checks."},
]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create long-lived resources on startup and close them on shutdown.

    The one place that wires `core` and the services together (the composition root).
    """
    settings: Settings = app.state.settings
    if settings.app_env == "prod" and settings.jwt_secret == DEV_JWT_SECRET:
        # Anyone could sign login tokens with the public development secret.
        raise RuntimeError("Set JWT_SECRET: the development secret is not allowed in prod")
    redis_client = create_redis_client(settings)
    cache = RedisCache(redis_client)
    app.state.cache = cache
    if not await cache.ping():
        # Not fatal: the app works without the cache and reconnects when Redis is back.
        log.warning("redis_unreachable", redis=_without_credentials(settings.redis_url))
    database = Database(settings)
    app.state.database = database
    if not await database.ping():
        # Not fatal: places are then looked up at the provider only. Readiness reports it.
        log.warning("postgres_unreachable", postgres=_without_credentials(settings.database_url))

    # Statistics hear about searches through events; weather does not know they exist.
    events: EventBus = app.state.events
    stats = StatsService(SearchEventRepository(database.sessions), cache=cache)
    app.state.stats_service = stats
    events.subscribe(LocationSearched, stats.record)

    async with create_http_client(settings) as http:
        app.state.weather_service = WeatherService(
            geocoding=create_geocoding_client(settings, http),
            weather=OpenMeteoWeatherClient(http, settings.open_meteo_forecast_url),
            cache=cache,
            ttls=CacheTtls.from_settings(settings),
            locations=LocationRepository(database.sessions),
        )
        cleanup = asyncio.create_task(stats.run_cleanup())
        try:
            yield
        finally:
            cleanup.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup
            await events.drain(EVENTS_DRAIN_SECONDS)
            await database.dispose()
            await redis_client.aclose()


def _without_credentials(url: str) -> str:
    """`redis://:secret@host:6379/0` → `redis://host:6379/0`: passwords stay out of logs.

    The same for the database URL (`postgresql+asyncpg://user:secret@host/db`).
    """
    parts = urlsplit(url)
    return parts._replace(netloc=parts.netloc.rpartition("@")[2]).geturl()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    # Before uvicorn logs "Started server process": it imports the app first.
    configure_logging(settings.log_level, settings.log_format)

    app = FastAPI(
        title="Weather Forecaster",
        description="Current weather and daily forecast for a city.",
        version="1.9.1",  # x-release-please-version (release-please bumps it)
        openapi_tags=TAGS_METADATA,
        lifespan=lifespan,
    )
    app.state.settings = settings
    # With the app, not in the lifespan: it holds no resources, and tests that skip the
    # lifespan can still publish (to no subscribers) and subscribe their own handlers.
    app.state.events = EventBus()

    errors.register_exception_handlers(app)
    weather_errors.register_exception_handlers(app)
    stats_errors.register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)

    api_v1 = APIRouter(prefix=API_V1_PREFIX)
    api_v1.include_router(weather_router)
    api_v1.include_router(auth_router)
    api_v1.include_router(stats_router)
    app.include_router(api_v1)
    app.include_router(health_router)
    return app


app = create_app()
