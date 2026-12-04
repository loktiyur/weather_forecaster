"""Response models of the statistics endpoints: the API contract."""

import datetime as dt

from pydantic import BaseModel, Field


class PlaceCount(BaseModel):
    """A place and how often it was searched. `id` opens exactly this place in the weather
    endpoints (`?id=`)."""

    id: int = Field(examples=[3067696])
    name: str = Field(examples=["Prague"])
    country: str | None = Field(default=None, examples=["Czechia"])
    country_code: str | None = Field(default=None, examples=["CZ"])
    region: str | None = Field(default=None, examples=["Prague"])
    searches: int = Field(examples=[42])


class PopularPlace(PlaceCount):
    rank: int = Field(description="1 = most searched; places with as many searches share it")


class PopularResponse(BaseModel):
    first_day: dt.date = Field(description="First day counted (UTC)", examples=["2026-11-27"])
    last_day: dt.date = Field(description="Last day counted: yesterday", examples=["2026-12-03"])
    places: list[PopularPlace] = Field(
        description="Places searched at least 3 times in these days, most searched first"
    )


class DayCount(BaseModel):
    date: dt.date
    searches: int


class UnresolvedSearch(BaseModel):
    query: str = Field(description="The most recent spelling", examples=["Xqzzv"])
    searches: int
    last_searched: dt.datetime


class MyStatsResponse(BaseModel):
    first_day: dt.date = Field(description="First day counted, in `tz`")
    last_day: dt.date = Field(description="Today, in `tz`")
    total: int = Field(description="All my searches in these days")
    top_places: list[PlaceCount] = Field(description="My 5 most searched places")
    per_day: list[DayCount] = Field(
        description="Every day of the window, days without searches as 0"
    )
    unresolved: list[UnresolvedSearch] = Field(
        description="My 10 most recent names that found nothing (the same name in any case once)"
    )
