from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.core.auth.router import CurrentUser
from app.services.stats.dependencies import StatsServiceDep
from app.services.stats.errors import error_docs
from app.services.stats.queries import MyStatsQuery, PopularQuery
from app.services.stats.schemas import MyStatsResponse, PopularResponse

router = APIRouter(tags=["stats"])


@router.get(
    "/stats/popular",
    response_model=PopularResponse,
    summary="The most searched places",
    responses=error_docs(422, 503),
)
async def popular(
    query: Annotated[PopularQuery, Query()], service: StatsServiceDep, response: Response
) -> PopularResponse:
    """The places searched most in the last 7 or 30 complete days (UTC), anonymous counts
    only. A place is listed after at least 3 searches.

    The answer changes once a day, at midnight UTC, and may be reused until then.
    """
    result, max_age = await service.popular(
        query.days, country=query.country, language=query.lang, limit=query.limit
    )
    response.headers["Cache-Control"] = f"public, max-age={max_age}"
    return result


@router.get(
    "/me/stats",
    response_model=MyStatsResponse,
    summary="My search statistics",
    responses=error_docs(401, 422, 503),
)
async def my_stats(
    query: Annotated[MyStatsQuery, Query()],
    user: CurrentUser,
    service: StatsServiceDep,
    response: Response,
) -> MyStatsResponse:
    """My most searched places, my searches per day (in `tz`, days without searches as 0)
    and my recent searches that found nothing. Up to date: today's searches are included."""
    result = await service.my_stats(user.id, query.days, tz=query.tz, language=query.lang)
    # Personal and changing with every search: never stored by a browser or a proxy.
    response.headers["Cache-Control"] = "private, no-store"
    return result
