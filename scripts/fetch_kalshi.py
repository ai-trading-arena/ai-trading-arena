"""Crystal Ball history: daily prices and results of settled, kid-friendly Kalshi markets.

Runs in GitHub Actions (Kalshi's public API is reachable there; Claude's sandbox can't reach it).
Read-only: every URL goes through arena.safety.check_url, which refuses order and portfolio paths.
Output (published as the `kalshi-data` release):
  out/kalshi_daily.csv.gz  one row per market per day: date, ticker, series, category, title,
                           close_time, yes_bid, yes_ask, volume, result
  out/SUMMARY.md           what was fetched
Prices are each day's closing bid and ask, so a backtest decides with what was known that day.
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arena import kalshi  # noqa: E402
from arena.predict import kid_friendly, rules  # noqa: E402

OUT = ROOT / "out"
SINCE = os.environ.get("KALSHI_SINCE", "2021-07-01")
MAX_MINUTES = float(os.environ.get("MAX_MINUTES", "240"))
MAX_PER_SERIES = int(os.environ.get("MAX_PER_SERIES", "1500"))
MIN_VOLUME = int(os.environ.get("MIN_VOLUME", "1000"))


def _c(candle: dict, side: str) -> float | None:
    d = candle.get(side) or {}
    if d.get("close_dollars") not in (None, ""):
        return float(d["close_dollars"])
    v = d.get("close")
    return None if v in (None, "") else float(v) / 100


def main() -> None:
    t0 = time.time()
    OUT.mkdir(exist_ok=True)
    r = rules()
    series = kalshi.series_in(r["allowed_categories"])
    print(f"{len(series)} kid-friendly series")
    rows, seen_markets, per_cat, stopped_early = [], 0, {}, False
    since_ts = datetime.fromisoformat(SINCE).replace(tzinfo=timezone.utc)
    for st, cat in series.items():
        if (time.time() - t0) / 60 > MAX_MINUTES:
            stopped_early = True
            break
        try:
            settled = [m for m in kalshi.markets({st: cat}, status="settled", limit_pages=5)
                       if m["close_dt"] and m["close_dt"] >= since_ts and m["result"] in ("yes", "no")]
        except Exception as e:
            print(f"{st}: skipped ({type(e).__name__})")
            continue
        raw_vol = {}
        settled = [m for m in settled if kid_friendly(m, r)]
        settled = sorted(settled, key=lambda m: m["close_dt"], reverse=True)[:MAX_PER_SERIES]
        for m in settled:
            if (time.time() - t0) / 60 > MAX_MINUTES:
                stopped_early = True
                break
            try:
                j = kalshi._get(f"/series/{st}/markets/{m['ticker']}/candlesticks",
                                {"start_ts": int(m["close_dt"].timestamp()) - 14 * 86400,
                                 "end_ts": int(m["close_dt"].timestamp()), "period_interval": 1440})
            except Exception:
                continue
            candles = j.get("candlesticks") or []
            if sum(c.get("volume") or 0 for c in candles) < MIN_VOLUME:
                continue
            seen_markets += 1
            per_cat[cat] = per_cat.get(cat, 0) + 1
            for c in candles:
                rows.append({"date": datetime.fromtimestamp(c["end_period_ts"], timezone.utc).date().isoformat(),
                             "ticker": m["ticker"], "series": st, "category": cat, "title": m["title"][:160],
                             "close_time": m["close_time"], "yes_bid": _c(c, "yes_bid"), "yes_ask": _c(c, "yes_ask"),
                             "volume": c.get("volume") or 0, "result": m["result"]})
        print(f"{st} ({cat}): {seen_markets} markets so far, {len(rows)} rows, {(time.time() - t0) / 60:.0f} min", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "kalshi_daily.csv.gz", index=False)
    (OUT / "SUMMARY.md").write_text(
        f"Kid-friendly series: {len(series)}\n\nSettled markets with {MIN_VOLUME}+ contracts traded: {seen_markets:,}\n\n"
        f"By category: {', '.join(f'{k} {v:,}' for k, v in sorted(per_cat.items())) or 'none'}\n\n"
        f"Daily rows: {len(df):,}" + (f" ({df['date'].min()} to {df['date'].max()})" if len(df) else "") + "\n\n"
        f"Stopped at the {MAX_MINUTES:.0f}-minute budget: {'yes' if stopped_early else 'no'}\n\n"
        f"Built {datetime.now(timezone.utc).date()} by scripts/fetch_kalshi.py\n")
    print((OUT / "SUMMARY.md").read_text())


if __name__ == "__main__":
    main()
