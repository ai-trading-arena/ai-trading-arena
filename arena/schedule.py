"""The expected schedule (config/schedule.json): what should happen when, for every recurring process.

    python -m arena.schedule [YYYY-MM-DD]     # today's (or that day's) timeline in New York time

One table replaces the constants that used to be spread over monitor.py, health.py and heartbeat_mode.py, so the
alarms, the run-log health check and the heartbeat's clock always agree. Standard library only (the heartbeat runs
it without installing anything). If the file is missing or broken, the built-in defaults below (the same numbers)
keep everything running, and `problems()` says so.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

from . import calendar as cal

PATH = Path(__file__).resolve().parents[1] / "config" / "schedule.json"

# The same numbers as config/schedule.json: used only when that file can't be read.
DEFAULTS = {
    "heartbeat": {"market_from": "09:00", "after_close_min": 50, "market_every_min": 15, "offhours_every_min": 30},
    "tick": {"market": {"every_min": 15, "warn_gap_min": 25, "fail_gap_min": 45},
             "offhours": {"every_min": 30, "warn_gap_min": 90, "fail_gap_min": 150},
             "first_tick": {"days": "trading", "by": "09:05", "warn": "09:15", "fail": "09:30"},
             "slow_seconds": 90, "warn_seconds": 240, "data_commit_fail_hours": {"market": 3, "offhours": 6},
             "market_hours_for_commits": {"from": "09:30", "until": "16:15"}},
    "decisions": {"stock": {"days": "trading", "at": "09:45", "by": "09:50", "warn": "10:05", "fail": "10:30"},
                  "crystal_ball": {"days": "every", "from": "10:00", "until": "16:00", "warn": "10:30", "fail": "11:00",
                                   "skipped_scans_fail_share": 0.5, "min_scans": 2, "settle_grace_hours": 36}},
    "bot_skips": {"warn_in_a_row": 1, "fail_in_a_row": 2},
    "prices": {"backup_fail_per_day": 3, "history_due_hours_after_close": 10, "stale_history_days": 4},
    "nightly": {"days": "Mon-Fri", "starts": "20:37", "by": "22:00", "window_from": "19:00", "fail_next_day": "04:00"},
    "official_finals": {"warn_hours_after_end": 30, "fail_hours_after_end": 54},
    "family_card": {"days": "Sat", "at": "09:41", "by": "09:55", "warn": "10:00"},
    "claude_pick": {"warn_trading_days": 2, "fail_after_trading_days": 2},
    "content": {"events_warn_days": 4, "backtest_warn_days": 4, "changelog_warn_days": 2},
    "data_releases": {"insider_recent_warn_days": 4, "kalshi_warn_days": 40},
    "live_vs_main": {"grace_min": 30, "season_start_fail_hours": 16},
    "website": {"site_data_warn_min": 20, "site_data_fail_min": 60, "site_live_warn_min": 30, "site_live_fail_min": 60},
    "status": {"market_max_age_min": 20, "offhours_max_age_min": 75, "warn_factor": 1.5, "fail_factor": 3},
    "other_runs": {"workflows": ["kalshi.yml", "insiders.yml", "codeql.yml", "roster-check.yml"], "warn_days": 2},
    "workflows": {},
    "owner_only": {"keys": ["roster", "entries_closed"]},
}

_cache: dict | None = None
_problem: str | None = None


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def load(path: Path | None = None, fresh: bool = False) -> dict:
    """The schedule: config/schedule.json over the defaults (a key missing from the file keeps its default)."""
    global _cache, _problem
    if _cache is not None and not fresh and path is None:
        return _cache
    p = path or PATH
    try:
        raw = json.loads(p.read_text())
        if not isinstance(raw, dict):
            raise ValueError("not an object")
        out, prob = _merge(DEFAULTS, raw), None
    except (OSError, ValueError) as e:
        out, prob = DEFAULTS, f"{p.name} could not be read ({type(e).__name__}), so the built-in schedule is used"
    if path is None:
        _cache, _problem = out, prob
    return out


def problems() -> list[str]:
    load()
    return [_problem] if _problem else []


def hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def at(d: date, s: str) -> datetime:
    """The aware New York datetime of 'HH:MM' on day d."""
    return datetime.combine(d, hm(s), cal.ET)


def day_kind(d: date) -> str:
    if d.weekday() >= 5:
        return "weekend"
    if not cal.is_trading_day(d):
        return "holiday"
    return "half day" if cal.close_time(d) != time(16, 0) else "trading day"


def market_window(d: date) -> tuple[datetime, datetime] | None:
    """The heartbeat's market mode on day d (9:00 AM ET to 50 minutes after the close), or None off a trading day."""
    if not cal.is_trading_day(d):
        return None
    hb = load()["heartbeat"]
    end = datetime.combine(d, cal.close_time(d), cal.ET) + timedelta(minutes=hb["after_close_min"])
    return at(d, hb["market_from"]), end


def in_market_mode(now: datetime) -> bool:
    t = now.astimezone(cal.ET)
    w = market_window(t.date())
    return bool(w and w[0] <= t < w[1])


def _days_match(spec: str, d: date) -> bool:
    if spec == "trading":
        return cal.is_trading_day(d)
    if spec == "every":
        return True
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    if "-" in spec:
        a, b = (names.index(x) for x in spec.split("-"))
        return a <= d.weekday() <= b
    return names[d.weekday()] in spec.split(",")


def plan(d: date) -> list[dict]:
    """What should happen on day d, in time order (New York time): the arena's day, from the table."""
    sc = load()
    out = []
    w = market_window(d)
    kind = day_kind(d)
    if w:
        out.append({"at": "00:00", "what": f"{kind}: a tick every {sc['heartbeat']['offhours_every_min']} minutes until market mode"})
        out.append({"at": w[0].strftime("%H:%M"), "what": f"market mode: a tick every {sc['heartbeat']['market_every_min']} minutes "
                    f"(first by {sc['tick']['first_tick']['by']}) until {w[1]:%H:%M}"})
        st = sc["decisions"]["stock"]
        out.append({"at": st["at"], "what": f"every live stock bot decides (done by {st['by']}; FAIL at {st['fail']})"})
        out.append({"at": cal.close_time(d).strftime("%H:%M"), "what": "the market closes"
                    + (" early (half day)" if kind == "half day" else "")})
        out.append({"at": w[1].strftime("%H:%M"), "what": f"off-hours: a tick every {sc['heartbeat']['offhours_every_min']} minutes"})
    else:
        out.append({"at": "00:00", "what": f"{kind}: off-hours all day, a tick every {sc['heartbeat']['offhours_every_min']} minutes (crypto marks and stops)"})
    cb = sc["decisions"]["crystal_ball"]
    if _days_match(cb["days"], d):
        out.append({"at": cb["from"], "what": f"Crystal Ball scans for bets until {cb['until']} (first scan FAIL at {cb['fail']})"})
    fc = sc["family_card"]
    if _days_match(fc["days"], d):
        out.append({"at": fc["at"], "what": f"family card (done by {fc['by']})"})
    ni = sc["nightly"]
    if _days_match(ni["days"], d):
        out.append({"at": ni["starts"], "what": f"nightly data and backtest (done by {ni['by']}; FAIL if not by {ni['fail_next_day']} next day)"})
    return sorted(out, key=lambda e: e["at"])


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    d = date.fromisoformat(argv[0]) if argv else datetime.now(cal.ET).date()
    print(f"{d:%a %b %d, %Y} ({day_kind(d)}), New York time:")
    for e in plan(d):
        print(f"  {e['at']}  {e['what']}")
    for p in problems():
        print("  note: " + p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
