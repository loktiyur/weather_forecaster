"""Query parameter models. FastAPI reads each model's fields from the query string."""

from enum import IntEnum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.language import Language
from app.services.stats.service import RETENTION


class PopularDays(IntEnum):
    """Two fixed windows: few cache entries per day, and the two choices the page offers."""

    WEEK = 7
    MONTH = 30


class _QueryModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class PopularQuery(_QueryModel):
    days: PopularDays = Field(
        default=PopularDays.WEEK,
        description="The last 7 or 30 complete days (UTC), today not included",
    )
    country: str | None = Field(
        default=None,
        pattern=r"^[A-Za-z]{2}$",
        description="Only places in this country (ISO-3166 alpha-2 code)",
        examples=["CZ"],
    )
    lang: Language = Field(default=Language.EN, description="Language of the place names")
    limit: int = Field(default=10, ge=1, le=20, description="Maximum number of places")

    @field_validator("country")
    @classmethod
    def _upper_country(cls, value: str | None) -> str | None:
        return value.upper() if value else value


class MyStatsQuery(_QueryModel):
    days: int = Field(
        default=30,
        ge=1,
        le=RETENTION.days,
        description="The last N days, today included (searches are kept 90 days)",
    )
    tz: str = Field(
        default="UTC",
        description="IANA time zone the days are counted in",
        examples=["Europe/Prague"],
    )
    lang: Language = Field(default=Language.EN, description="Language of the place names")

    @field_validator("tz")
    @classmethod
    def _known_time_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:  # ValueError: "../x" and the like
            raise ValueError("unknown time zone") from exc
        return value
