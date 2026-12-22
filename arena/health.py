"""Weekly health summary from the run log (runs/YYYY-MM.jsonl on the data branch).

    STORE_DIR=../store python -m arena.health [days]

Prints JSON: ticks seen vs expected during market hours, market days with no tick, slowest tick, price sources,
trades, the most common warnings, and any account that no longer matches its trade ledger. The nightly session writes it to the Control room on Fridays.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta

from . import calendar as cal, store

EXPECTED_PER_DAY = 26   # every 15 minutes, 9:30 AM to 4 PM ET on a full day (fewer on an early-close day)
SLOW_SECONDS = 90       # tick budget (performance review, Dec 21); the tick workflow's hard limit is 8 minutes


def expected_ticks(d) -> int:
    """Market-hour ticks expected on trading day d: one every 15 minutes from 9:30 AM ET to the close (26 on a
    full day, 14 on a 1 PM early close such as Dec 24)."""
    close = cal.close_time(d)
    return max(0, (close.hour * 60 + close.minute - (9 * 60 + 30)) // 15)


def summary(days: int = 7, now: datetime | None = None) -> dict:
    now = (now or datetime.now(cal.ET)).astimezone(cal.ET)
    start = now - timedelta(days=days)
    months = sorted({(start + timedelta(days=k)).strftime("%Y-%m") for k in range(days + 1)})
    runs = [r for r in store.read_runs(months) if start <= datetime.fromisoformat(r["t"]) <= now]
    market = [r for r in runs if r.get("session") == "regular"]
    tdays = [d for d in (start.date() + timedelta(days=k) for k in range(1, days + 1)) if cal.is_trading_day(d)]
    by_day = Counter(r["t"][:10] for r in market)
    warn = Counter(re.sub(r"\d[\d.,:%$-]*", "#", w) for r in runs for w in r.get("warnings", []) if w != "no active season")
    slow = max(runs, key=lambda r: r.get("seconds") or 0, default=None)
    expected = sum(expected_ticks(d) for d in tdays)
    out = {
        "updated": now.isoformat(timespec="seconds"), "days": days,
        "market_ticks": len(market), "expected_market_ticks": expected,
        "coverage": round(len(market) / expected, 3) if expected else None,
        "missed_days": [d.isoformat() for d in tdays if not by_day.get(d.isoformat())],
        "thin_days": sorted(d for d, n in by_day.items() if n < expected_ticks(datetime.fromisoformat(d).date()) * 0.6),
        "all_ticks": len(runs), "trades": sum(r.get("trades", 0) for r in runs),
        "sources": dict(Counter(r.get("source") or "none" for r in runs)),
        "slowest": {"t": slow["t"], "seconds": slow.get("seconds")} if slow else None,
        "top_warnings": [{"text": w, "count": n} for w, n in warn.most_common(5)],
    }
    gaps = sorted(o["model_gap_median"] for r in runs for o in (r.get("options") or {}).values() if o.get("model_gap_median") is not None)
    out["option_model_gap"] = round(gaps[len(gaps) // 2], 3) if gaps else None   # real option price / model price - 1
    slow_n = sum(1 for r in runs if (r.get("seconds") or 0) > SLOW_SECONDS)
    out["slow_ticks"] = slow_n
    ok = (out["coverage"] is None or (out["coverage"] >= 0.8 and not out["missed_days"])) and slow_n <= len(runs) * 0.1
    backup = out["sources"].get("yahoo (backup)", 0)
    out["verdict"] = ("Healthy" if ok and not backup else "Needs a look") + (
        f": {len(market)} of {expected} market-hour updates ran" if expected else ": no market days in this window")
    if out["missed_days"]:
        out["verdict"] += f"; no updates at all on {', '.join(out['missed_days'])}"
    if backup:
        out["verdict"] += f"; Alpaca was down for {backup} updates"
    if slow_n:
        out["verdict"] += f"; {slow_n} updates took over {SLOW_SECONDS} s"
    from . import replay
    out["ledger_mismatches"] = sorted(replay.check())
    if out["ledger_mismatches"]:
        out["verdict"] = out["verdict"].replace("Healthy", "Needs a look", 1) + \
            f"; {len(out['ledger_mismatches'])} accounts don't match their trade ledgers (python -m arena.replay)"
    return out


if __name__ == "__main__":
    print(json.dumps(summary(int(sys.argv[1]) if len(sys.argv) > 1 else 7), indent=1))
