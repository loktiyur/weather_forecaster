"""The stats service's errors and how they map to HTTP responses."""

from typing import Any

import structlog
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.core import errors
from app.core.errors import error_response
from app.services.stats.repository import StatsUnavailableError

log = structlog.get_logger(__name__)

ERROR_DESCRIPTIONS = {
    401: "Not logged in, or the login expired (`UNAUTHORIZED`)",
    503: "The statistics database is unavailable (`STATS_UNAVAILABLE`)",
}


def error_docs(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return errors.error_docs(*statuses, descriptions=ERROR_DESCRIPTIONS)


async def _stats_unavailable(_: Request, exc: Exception) -> JSONResponse:
    # The cause goes to the logs; the client gets a message without internal details.
    log.warning("stats_unavailable", error=str(exc))
    return error_response(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "STATS_UNAVAILABLE",
        "Statistics are unavailable right now. Please try again later.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StatsUnavailableError, _stats_unavailable)
