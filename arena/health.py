"""Weekly health summary from the run log (runs/YYYY-MM.jsonl on the data branch).

    STORE_DIR=../store python -m arena.health [days]

Prints JSON: ticks seen vs expected during market hours, market days with no tick, slowest tick, price sources,
trades, the most common warnings (ranked by days seen, with update counts), and any account that no longer matches its trade ledger. The nightly session writes it to the Control room on Fridays.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta

from . import calendar as cal, schedule, store

# Limits come from config/schedule.json (the one expected-schedule table): "tick" and "prices".
SLOW_SECONDS = schedule.load()["tick"]["slow_seconds"]   # tick budget (performance review, Dec 21); hard limit 10 minutes (the tick job, rollback included)
EXPECTED_PER_DAY = (16 * 60 - (9 * 60 + 30)) // schedule.load()["tick"]["market"]["every_min"]   # 26 on a full day


def expected_ticks(d) -> int:
    """Market-hour ticks expected on trading day d: one every 15 minutes (schedule.json) from 9:30 AM ET to the close
    (26 on a full day, 14 on a 1 PM early close such as Dec 24)."""
    close = cal.close_time(d)
    every = schedule.load()["tick"]["market"]["every_min"]
    return max(0, (close.hour * 60 + close.minute - (9 * 60 + 30)) // every)


_NUMBER = re.compile(r"(?<![A-Za-z0-9_])\d[\d.,:%$-]*")


def warning_key(w: str) -> str:
    """A warning with its numbers (prices, dates, counts) replaced by #, so the same condition groups together.
    Digits glued to a letter stay, so League players keep their ids (p01, p02 ...) and are never merged."""
    return _NUMBER.sub("#", w)


_NO_PRICE = re.compile(r"(?:^no quote for |held off trading: no live price for )(.+)$")


def _is_crypto(sym: str) -> bool:
    from . import config
    try:
        return config.sym_info(sym)["class"] == "crypto"
    except (KeyError, TypeError):
        return sym.endswith("-USD")


def expected_offhours(w: str, run: dict) -> bool:
    """A missing-price warning that is normal (owner approved, Control room P-20261226-1): logged by an update outside
    market hours, and naming only stocks, funds or options. No stock has a live price overnight, on weekends or on
    holidays, and holding still is right. Crypto and Crystal Ball warnings still count around the clock."""
    if run.get("session") in (None, "", "regular"):   # market hours, or an old row that doesn't say: it counts
        return False
    m = _NO_PRICE.search(w)
    if not m:
        return False
    syms = [x.strip() for x in m.group(1).replace("...", "").split(",") if x.strip()]
    return bool(syms) and not any(_is_crypto(x) for x in syms)


def phase_medians(runs: list[dict]) -> dict:
    """Median seconds per tick phase (the run log's "phases", Dec 24), over the updates that ran it, slowest first."""
    by: dict[str, list[float]] = {}
    for r in runs:
        for k, v in (r.get("phases") or {}).items():
            if isinstance(v, (int, float)):
                by.setdefault(k, []).append(float(v))
    med = {k: round(sorted(v)[len(v) // 2], 2) for k, v in by.items()}
    return dict(sorted(med.items(), key=lambda kv: (-kv[1], kv[0])))


def summary(days: int = 7, now: datetime | None = None) -> dict:
    now = (now or datetime.now(cal.ET)).astimezone(cal.ET)
    start = now - timedelta(days=days)
    months = sorted({(start + timedelta(days=k)).strftime("%Y-%m") for k in range(days + 1)})
    runs = [r for r in store.read_runs(months) if start <= datetime.fromisoformat(r["t"]) <= now]
    market = [r for r in runs if r.get("session") == "regular"]
    tdays = [d for d in (start.date() + timedelta(days=k) for k in range(1, days + 1)) if cal.is_trading_day(d)]
    et_now = now.astimezone(cal.ET)
    if et_now.hour < 16:                       # today isn't over: it can't be "missed" or "thin" before the close
        tdays = [d for d in tdays if d != et_now.date()]
    # The run log began mid-day on Dec 21, 2026: days before the log's first entry (and a first day it only caught
    # part of) were never recorded, so they can't count as missed. Without this, Dec 21 read "no updates at all".
    earlier = [r for r in store.read_runs(sorted({(start - timedelta(days=k)).strftime("%Y-%m") for k in range(0, 40, 28)}))
               if datetime.fromisoformat(r["t"]) < start]
    log_start = None if earlier or not runs else min(datetime.fromisoformat(r["t"]) for r in runs)
    if log_start:
        first_full = log_start.date() if log_start.astimezone(cal.ET).hour < 10 else log_start.date() + timedelta(days=1)
        tdays = [d for d in tdays if d >= first_full]
    # Count only updates on the days that are being judged (not today before the close, not before the log began),
    # so "ran" and "expected" cover the same days.
    kept = {d.isoformat() for d in tdays}
    market = [r for r in market if r["t"][:10] in kept]
    by_day = Counter(r["t"][:10] for r in market)
    warn, warn_days, quiet = Counter(), {}, 0
    for r in runs:
        for w in r.get("warnings", []):
            if expected_offhours(w, r):
                quiet += 1   # tallied, not ranked: an off-hours missing stock price is expected
            elif w != "no active season":
                key = warning_key(w)
                warn[key] += 1
                warn_days.setdefault(key, set()).add(r["t"][:10])
    slow = max(runs, key=lambda r: r.get("seconds") or 0, default=None)
    expected = sum(expected_ticks(d) for d in tdays)
    out = {
        "updated": now.isoformat(timespec="seconds"), "days": days,
        "market_ticks": len(market), "expected_market_ticks": expected,
        "coverage": round(len(market) / expected, 3) if expected else None,
        "missed_days": [d.isoformat() for d in tdays if not by_day.get(d.isoformat())],
        "thin_days": sorted(d for d, n in by_day.items() if datetime.fromisoformat(d).date() in tdays
                            and n < expected_ticks(datetime.fromisoformat(d).date()) * 0.6),
        "all_ticks": len(runs), "trades": sum(r.get("trades", 0) for r in runs),
        "log_started": log_start.isoformat(timespec="minutes") if log_start else None,
        "sources": dict(Counter(r.get("source") or "none" for r in runs)),
        "slowest": {"t": slow["t"], "seconds": slow.get("seconds")} if slow else None,
        # Ranked by days seen, so one condition repeated every tick for a day can't crowd out the rest.
        # "count" is still the number of updates that logged it; "days" is how many days it showed up on.
        "top_warnings": [{"text": w, "count": warn[w], "days": len(warn_days[w])}
                         for w in sorted(warn, key=lambda k: (-len(warn_days[k]), -warn[k], k))[:5]],
        # Missing stock prices outside market hours (P-20261226-1): normal, so counted here instead of ranked above.
        "expected_offhours": quiet,
    }
    gaps = sorted(o["model_gap_median"] for r in runs for o in (r.get("options") or {}).values() if o.get("model_gap_median") is not None)
    out["option_model_gap"] = round(gaps[len(gaps) // 2], 3) if gaps else None   # real option price / model price - 1
    out["phase_medians"] = phase_medians(runs)
    slow_n = sum(1 for r in runs if (r.get("seconds") or 0) > SLOW_SECONDS)
    out["slow_ticks"] = slow_n
    ok = (out["coverage"] is None or (out["coverage"] >= 0.8 and not out["missed_days"])) and slow_n <= len(runs) * 0.1
    backup = out["sources"].get("yahoo (backup)", 0)
    # One Yahoo-backup update is normal (Alpaca blips): only more than schedule.json's prices.backup_fail_per_day
    # a day needs a look. Before Dec 24 a single one made the monitor FAIL for 24 hours (architecture review).
    backup_bad = backup > schedule.load()["prices"]["backup_fail_per_day"] * max(1, days)
    out["verdict"] = ("Healthy" if ok and not backup_bad else "Needs a look") + (
        (f": {len(market)} of {expected} market-hour updates ran" if len(market) < expected
         else f": all {expected} expected market-hour updates ran ({len(market)} in all)") if expected else ": no market days in this window")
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
