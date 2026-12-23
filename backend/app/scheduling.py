from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
MAX_DAYS_AHEAD = 3
SUNDAY = 6


def today_ist(now: datetime | None = None) -> date:
    """The delivery day in India, whatever timezone the server runs in."""
    return (now or datetime.now(IST)).astimezone(IST).date()


def bookable_dates(today: date) -> list[date]:
    """Today to 3 days ahead, without Sundays."""
    days = (today + timedelta(days=n) for n in range(MAX_DAYS_AHEAD + 1))
    return [day for day in days if day.weekday() != SUNDAY]
