from typing import Annotated, cast

from fastapi import Depends, Request

from app.services.stats.service import StatsService


def get_stats_service(request: Request) -> StatsService:
    """Built once in the app lifespan; tests replace it via dependency_overrides."""
    return cast(StatsService, request.app.state.stats_service)


StatsServiceDep = Annotated[StatsService, Depends(get_stats_service)]
