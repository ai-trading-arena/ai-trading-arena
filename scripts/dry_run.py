"""Dress rehearsal: run real trading ticks with every bot against a throwaway store, with no network.

Quotes come from the last daily close in data/history; prediction markets are a small sample (including a
sports market the kid-friendly filter must skip). Used by tests/test_tick_dryrun.py and scripts/ui_smoke.py.

    python scripts/dry_run.py <store_dir>
    python scripts/dry_run.py <store_dir> --at 2026-12-23T10:00   # one tick at that ET time, exit 1 if nothing saved

The --at form is the offline tick that tests give scripts/tick_update.sh (ARENA_DRY_RUN_AT), so the release check
(scripts/release_check.py) can be tested on a dress-rehearsal store without the network.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SAMPLE_LEAGUE = ('{"competitors":{"p01":{"name":"Test Pilot","goal":null,"params":{"type":"recipe","holdings":'
                 '{"QQQ":0.5,"SPY":0.5},"rebalance":"monthly","trailing_stop":0.15,"stop_basis":"purchase","park_in":"SPY"}}}}')


def run(store: str, days: int = 2, times: list | None = None) -> list[dict]:
    """Ticks on `days` consecutive days from Dec 21, 2026 10:00 ET, or at the given ET datetimes (opening-day tests)."""
    os.environ["STORE_DIR"] = store
    os.environ.setdefault("FAMILY_LEAGUE", SAMPLE_LEAGUE)
    import pandas as pd
    from arena import calendar as cal, data, kalshi, live

    def quotes(syms):
        out = {}
        for s in syms:
            for d in (data.config.HISTORY_DIR, data.INSIDER_DIR / "prices"):
                f = d / f"{s.replace('^', '_')}.csv"
                if f.exists():
                    out[s] = float(pd.read_csv(f)["Close"].dropna().iloc[-1])
                    break
        return out, "dry-run"

    live.live_quotes = quotes
    live._insider_data_ok = lambda: True   # CI has no insider-data download: Whale Watcher uses its fallback, as before
    start = datetime(2026, 12, 21, 10, 0, tzinfo=cal.ET)
    base = max(times).replace(tzinfo=cal.ET) if times else start   # sample markets stay open past the last tick
    close = (base + timedelta(days=1)).astimezone(timezone.utc).replace(hour=20).isoformat().replace("+00:00", "Z")
    sample = [kalshi.normalize({"ticker": f"KXHIGHCHI-T{t}", "title": f"Will Chicago's high be above {t}F tomorrow?", "yes_bid": b,
                               "yes_ask": b + 2, "volume_24h": 80000, "close_time": close, "status": "open"}, "Climate and Weather")
              for t, b in ((30, 47), (35, 20))]
    sample.append(kalshi.normalize({"ticker": "KXARREST", "title": "Will anyone be arrested at the parade?", "yes_bid": 48, "yes_ask": 50,
                                    "volume_24h": 9_000_000, "close_time": close}, "World"))
    kalshi.series_in = lambda cats: {"KXHIGHCHI": "Climate and Weather"}
    kalshi.markets = lambda series, status="open", limit_pages=20, budget_s=None: sample
    kalshi.closing_soon = lambda series, min_hours, max_days, budget_s=45, limit_pages=40: sample
    kalshi.by_ticker = lambda t: {}
    if times:
        return [live.tick(t.replace(tzinfo=cal.ET) if t.tzinfo is None else t) for t in times]
    reports = [live.tick(start)]
    kalshi.by_ticker = lambda t: {x: kalshi.normalize({"ticker": x, "title": "", "status": "settled", "result": "yes"}, None) for x in t}
    for k in range(1, days):
        reports.append(live.tick(start + timedelta(days=k)))
    return reports


if __name__ == "__main__":
    import tempfile
    if len(sys.argv) == 4 and sys.argv[2] == "--at":
        import json
        from arena import live
        rep = run(sys.argv[1], times=[datetime.fromisoformat(sys.argv[3])])[0]
        print(json.dumps(live.public_report(rep), indent=1))   # as arena.live prints it
        sys.exit(1 if rep.get("nothing_saved") else 0)
    for r in run(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="arena-dry-")):
        print(r["time"], "warnings:", r["warnings"])
