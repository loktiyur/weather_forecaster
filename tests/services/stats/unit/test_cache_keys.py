import datetime as dt

from app.core.language import Language
from app.services.stats.cache_keys import popular_key, seconds_until_midnight


def test_popular_key_changes_every_day() -> None:
    key = popular_key(dt.date(2026, 12, 4), 7, "CZ", Language.UK, 10)

    assert key == "stats:popular:2026-12-04:7:CZ:uk:10"
    assert popular_key(dt.date(2026, 12, 4), 30, None, Language.EN, 5) == (
        "stats:popular:2026-12-04:30::en:5"
    )


def test_seconds_until_midnight_utc() -> None:
    assert seconds_until_midnight(dt.datetime(2026, 12, 4, 23, 0, tzinfo=dt.UTC)) == 3600
    assert seconds_until_midnight(dt.datetime(2026, 12, 4, 0, 0, tzinfo=dt.UTC)) == 86400
    # 23:30 in Prague is 22:30 UTC: midnight UTC is 1.5 hours away.
    prague = dt.timezone(dt.timedelta(hours=1))
    assert seconds_until_midnight(dt.datetime(2026, 12, 4, 23, 30, tzinfo=prague)) == 5400


def test_never_zero() -> None:
    almost = dt.datetime(2026, 12, 4, 23, 59, 59, 999999, tzinfo=dt.UTC)
    assert seconds_until_midnight(almost) == 1
