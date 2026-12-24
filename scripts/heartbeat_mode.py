"""Which heartbeat mode applies now: the one shared market-hours window for heartbeat.yml.

Market mode (a tick every 15 minutes) runs 9:00 AM ET to 50 minutes after the close (4:50 PM ET, 1:50 PM ET on
early-close days) on NYSE trading days, in New York local time (numbers from config/schedule.json, "heartbeat"), so daylight saving needs no change. Everything else,
nights, weekends and market holidays, is off-hours mode: a tick every 30 minutes, to mark crypto holdings and check
their trailing stops and margin (every 60 minutes until Dec 24: Moonshot holds margined crypto overnight, and an hour
between margin checks was the real exposure, architecture review P1-10).

Prints shell assignments for `eval`:
    mode=market|offhours   interval=<seconds between ticks>   until=<unix time this mode ends>
NOW_UTC (e.g. 2026-12-21T14:00Z) fakes the current time for tests. Standard library only; reads no secrets.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from arena.calendar import ET, close_time, is_trading_day  # noqa: E402
from arena import schedule  # noqa: E402  (config/schedule.json, the one expected-schedule table; defaults if broken)

_HB = schedule.load()["heartbeat"]
OPEN = schedule.hm(_HB["market_from"])
AFTER_CLOSE = timedelta(minutes=_HB["after_close_min"])
MARKET_INTERVAL = int(_HB["market_every_min"]) * 60
OFFHOURS_INTERVAL = int(_HB["offhours_every_min"]) * 60


def _window(d) -> tuple[datetime, datetime]:
    start = datetime.combine(d, OPEN, ET)
    return start, datetime.combine(d, close_time(d), ET) + AFTER_CLOSE


def mode(now: datetime) -> tuple[str, int, datetime]:
    """(mode, seconds between ticks, when this mode ends) at the aware datetime `now`."""
    t = now.astimezone(ET)
    if is_trading_day(t.date()):
        start, end = _window(t.date())
        if start <= t < end:
            return "market", MARKET_INTERVAL, end
    d = t.date()
    for _ in range(15):                     # the next market window that starts after now
        if is_trading_day(d):
            start, _end = _window(d)
            if start > t:
                return "offhours", OFFHOURS_INTERVAL, start
        d += timedelta(days=1)
    return "offhours", OFFHOURS_INTERVAL, t + timedelta(days=1)   # calendar ran out: re-check a day later


def now_utc() -> datetime:
    raw = os.environ.get("NOW_UTC", "").strip()
    if not raw:
        return datetime.now(timezone.utc)
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def main() -> None:
    m, interval, until = mode(now_utc())
    print(f"mode={m}\ninterval={interval}\nuntil={int(until.timestamp())}")


if __name__ == "__main__":
    main()
