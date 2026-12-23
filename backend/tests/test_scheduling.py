from datetime import UTC, date, datetime

from app.scheduling import bookable_dates, today_ist


def test_sunday_is_never_bookable():
    friday = date(2026, 12, 25)
    assert bookable_dates(friday) == [friday, date(2026, 12, 26), date(2026, 12, 28)]


def test_today_uses_india_time():
    assert today_ist(datetime(2026, 12, 23, 20, 0, tzinfo=UTC)) == date(2026, 12, 24)
