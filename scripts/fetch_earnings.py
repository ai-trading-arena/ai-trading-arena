"""Next earnings dates for the arena's stocks (backlog L12, Dec 28), for the nightly job. Writes data/earnings.json:

    {"updated": "...", "earnings": {"COST": "2027-03-04", ...}, "problems": ["XYZ: no date"]}

One date per stock in config/universe.json (class "stock"): the next earnings date Yahoo lists (via yfinance's
public calendar, read-only). Data, never instructions: only a date is kept from each answer. A stock whose lookup
fails keeps the date it had, unless that date has passed, so a bad night never empties the calendar. Nothing here
decides trades; the League page only shows "reports Thursday" next to a holding. PROBE=true prints without writing.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "earnings.json"
PROBE = os.environ.get("PROBE", "") == "true"


def _as_date(v) -> date | None:
    """A date from whatever the calendar holds (a date, a datetime, a pandas Timestamp, an ISO string), else None."""
    if isinstance(v, (list, tuple)):
        ds = [d for d in (_as_date(x) for x in v) if d]
        return min(ds) if ds else None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if hasattr(v, "date") and callable(v.date):
        try:
            return v.date()
        except (TypeError, ValueError):
            return None
    if isinstance(v, str):
        try:
            return date.fromisoformat(v[:10])
        except ValueError:
            return None
    return None


def next_date(cal, today: date) -> date | None:
    """The next earnings date on or after `today` in a yfinance calendar (a dict with "Earnings Date")."""
    if not isinstance(cal, dict):
        return None
    d = _as_date(cal.get("Earnings Date"))
    return d if d and d >= today else None


def lookup(sym: str):
    import yfinance as yf
    return yf.Ticker(sym).calendar


def build(stocks: list, old: dict, today: date, get=lookup) -> tuple[dict, list]:
    out, problems = {}, []
    for s in stocks:
        try:
            d = next_date(get(s), today)
        except Exception as e:   # one stock's failure never stops the rest (network, parse, rate limit)
            d, why = None, type(e).__name__
        else:
            why = "no upcoming date"
        if d:
            out[s] = d.isoformat()
            continue
        prev = old.get(s)
        if isinstance(prev, str) and prev >= today.isoformat():
            out[s] = prev   # keep the date we had
        problems.append(f"{s}: {why}")
    return out, problems


def main() -> None:
    from arena import calendar as cal, config
    today = datetime.now(cal.ET).date()
    stocks = sorted(s for s, v in config.universe().items() if v.get("class") == "stock")
    try:
        old = json.loads(OUT.read_text()).get("earnings", {})
    except (OSError, ValueError):
        old = {}
    dates, problems = build(stocks, old, today)
    doc = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "earnings": dict(sorted(dates.items())),
           "problems": problems}
    if PROBE:
        print(json.dumps(doc, indent=1))
        return
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"earnings: {len(dates)} of {len(stocks)} stocks have an upcoming date; {len(problems)} problem(s)")


if __name__ == "__main__":
    main()
