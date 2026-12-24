"""NYSE trading calendar (holidays and early closes) and session detection."""
from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

# NYSE full-day closures, with the plain name the site shows ("Stock market closed today (Christmas).").
HOLIDAY_NAMES = {
    "2026-01-01": "New Year's Day", "2026-01-19": "Martin Luther King Jr. Day", "2026-02-16": "Presidents Day",
    "2026-04-03": "Good Friday", "2026-05-25": "Memorial Day", "2026-06-19": "Juneteenth",
    "2026-07-03": "Independence Day, observed", "2026-09-07": "Labor Day", "2026-11-26": "Thanksgiving",
    "2026-12-25": "Christmas",
    "2027-01-01": "New Year's Day", "2027-01-18": "Martin Luther King Jr. Day", "2027-02-15": "Presidents Day",
    "2027-03-26": "Good Friday", "2027-05-31": "Memorial Day", "2027-06-18": "Juneteenth, observed",
    "2027-07-05": "Independence Day, observed", "2027-09-06": "Labor Day", "2027-11-25": "Thanksgiving",
    "2027-12-24": "Christmas, observed",
}
HOLIDAYS = set(HOLIDAY_NAMES)
EARLY_CLOSE = {"2026-11-27", "2026-12-24", "2027-11-26"}  # 1:00 PM ET


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def close_time(d: date) -> time:
    return time(13, 0) if d.isoformat() in EARLY_CLOSE else time(16, 0)


def session(now: datetime) -> str:
    """'regular', 'pre', 'post' or 'closed' for US equities at `now`."""
    t = now.astimezone(ET)
    d = t.date()
    if not is_trading_day(d):
        return "closed"
    if time(9, 30) <= t.time() < close_time(d):
        return "regular"
    if time(4, 0) <= t.time() < time(9, 30):
        return "pre"
    if close_time(d) <= t.time() < time(20, 0):
        return "post"
    return "closed"


def day_status(d: date) -> dict:
    """What the stock market does on day `d`: {"status": "open" | "half" | "holiday" | "weekend"}, plus the
    holiday's name or the early close time ("13:00")."""
    if d.weekday() >= 5:
        return {"status": "weekend"}
    if d.isoformat() in HOLIDAYS:
        return {"status": "holiday", "name": HOLIDAY_NAMES[d.isoformat()]}
    if d.isoformat() in EARLY_CLOSE:
        return {"status": "half", "close": close_time(d).strftime("%H:%M")}
    return {"status": "open"}


def next_open(now: datetime) -> datetime:
    """The next regular-session opening bell (9:30 AM ET) strictly after `now`."""
    from datetime import timedelta
    t = now.astimezone(ET)
    d = t.date() if t.time() < time(9, 30) else t.date() + timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return datetime.combine(d, time(9, 30), ET)
