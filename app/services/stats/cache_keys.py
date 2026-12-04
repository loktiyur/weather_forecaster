"""What the stats service caches. Only popular places: they are the same for everyone all day.

A user's own statistics are not cached: their searches must show up at once.
"""

import datetime as dt

from app.core.language import Language


def popular_key(
    today: dt.date, days: int, country: str | None, language: Language, limit: int
) -> str:
    # The date makes a new key every day, so yesterday's list is never served after midnight.
    return f"stats:popular:{today.isoformat()}:{days}:{country or ''}:{language}:{limit}"


def seconds_until_midnight(now: dt.datetime) -> int:
    """Until the next midnight UTC, when the counted days move on (at least 1)."""
    utc = now.astimezone(dt.UTC)
    midnight = dt.datetime.combine(utc.date() + dt.timedelta(days=1), dt.time(), dt.UTC)
    return max(1, int((midnight - utc).total_seconds()))
