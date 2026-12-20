"""NYSE trading calendar (holidays and early closes) and session detection."""
from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

HOLIDAYS = {
    # 2026
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19",
    "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    # 2027
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18",
    "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
}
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
