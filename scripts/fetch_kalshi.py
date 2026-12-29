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
PROBE = os.environ.get("PROBE", "") == "true"   # short diagnostic run: print response shapes, publish nothing


def _num(d: dict, name: str) -> float:
    """Kalshi has sent counts as integers (volume) and as fixed-point strings (volume_fp); accept both."""
    for k in (name, f"{name}_fp"):
        v = d.get(k)
        if v not in (None, ""):
            try:
                return float(v)
            except (TypeError, ValueError):
                pass
    return 0.0


# The series Crystal Ball actually bets on live (its practice ledger, Dec 21 to 28) come first. The download stops at
# its time budget, and in API order it never reached them: the Dec 2026 history had no NFL, college football or NBA
# game markets at all, so the backtest tested a weather-and-awards bot (research 19, Dec 29).
PRIORITY_SERIES = ("KXNFLSPREAD", "KXNFLGAME", "KXNFLTOTAL", "KXNCAAFGAME", "KXNCAAFSPREAD", "KXNCAAFTOTAL",
                   "KXNBAGAME", "KXNBASPREAD", "KXNBATOTAL", "KXNCAAMBGAME", "KXNCAAWBGAME", "KXNHLGAME", "KXEPLGAME",
                   "KXITFMATCH", "KXBTCD")


def ordered_series(series: dict[str, str]) -> dict[str, str]:
    """Priority series first (in PRIORITY_SERIES order), then the rest as the API listed them."""
    first = {k: series[k] for k in PRIORITY_SERIES if k in series}
    return {**first, **{k: v for k, v in series.items() if k not in first}}


def _shape(x, depth: int = 0):
    """Field names and value types only (public market data, but keep the log short)."""
    if isinstance(x, dict) and depth < 2:
        return {k: _shape(v, depth + 1) for k, v in list(x.items())[:40]}
    if isinstance(x, list):
        return [_shape(x[0], depth + 1)] if x else []
    return type(x).__name__ if depth else x


def _candles(st: str, m: dict, fails: dict) -> list:
    """Daily candles for the two weeks before close. Tries the live endpoint, then the historical one
    (Kalshi may move older settled markets to separate historical endpoints)."""
    params = {"start_ts": int(m["close_dt"].timestamp()) - 14 * 86400,
              "end_ts": int(m["close_dt"].timestamp()), "period_interval": 1440}
    for path in (f"/series/{st}/markets/{m['ticker']}/candlesticks", f"/historical/markets/{m['ticker']}/candlesticks"):
        try:
            j = kalshi._get(path, params)
        except Exception as e:
            code = getattr(getattr(e, "response", None), "status_code", type(e).__name__)
            fails[f"{path.split('/')[1]} {code}"] = fails.get(f"{path.split('/')[1]} {code}", 0) + 1
            continue
        if PROBE and fails.get("_shown", 0) < 2:
            fails["_shown"] = fails.get("_shown", 0) + 1
            print("candles response shape:", _shape(j))
        c = j.get("candlesticks") or []
        if c:
            return c
        fails[f"{path.split('/')[1]} empty"] = fails.get(f"{path.split('/')[1]} empty", 0) + 1
    return []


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
    series = ordered_series(kalshi.series_in(r["allowed_categories"]))
    print(f"{len(series)} series ({sum(1 for k in PRIORITY_SERIES if k in series)} priority series first)")
    if PROBE:   # the live tick's one-sweep scan (Dec 21): how many markets, how fast
        st_ = r["strategy"]
        t1 = time.time()
        soon = kalshi.closing_soon(series, st_["min_hours_to_close"], st_["max_days_to_close"], 45)
        print(f"closing_soon: {len(soon)} markets in {time.time() - t1:.1f}s; "
              f"{sum(1 for m in soon if (m['volume_24h'] or 0) >= st_['min_volume_24h'])} with enough volume")
    rows, seen_markets, per_cat, stopped_early = [], 0, {}, False
    since_ts = datetime.fromisoformat(SINCE).replace(tzinfo=timezone.utc)
    fails: dict = {}
    n_raw = n_dated = n_kid = n_vol = 0
    shown_market = False
    for st, cat in series.items():
        if (time.time() - t0) / 60 > MAX_MINUTES:
            stopped_early = True
            break
        try:
            raw = kalshi.markets({st: cat}, status="settled", limit_pages=5)
        except Exception as e:
            print(f"{st}: skipped ({type(e).__name__})")
            continue
        if PROBE and raw and not shown_market:
            shown_market = True
            print("first settled market (normalized):", {k: (str(v)[:60]) for k, v in raw[0].items()})
        n_raw += len(raw)
        settled = [m for m in raw if m["close_dt"] and m["close_dt"] >= since_ts and m["result"] in ("yes", "no")]
        n_dated += len(settled)
        settled = [m for m in settled if kid_friendly(m, r)]
        n_kid += len(settled)
        # Skip thin markets before asking for their candles (one call per market is the slow part).
        settled = [m for m in settled if m.get("volume") is None or m["volume"] >= MIN_VOLUME]
        n_vol += len(settled)
        settled = sorted(settled, key=lambda m: m["close_dt"], reverse=True)[:MAX_PER_SERIES]
        for m in settled:
            if (time.time() - t0) / 60 > MAX_MINUTES:
                stopped_early = True
                break
            candles = _candles(st, m, fails)
            if PROBE and candles and fails.get("_vol_shown", 0) < 6:
                # Volume check (Dec 29, backlog): the history's daily volumes look 100x smaller than live 24-hour
                # volume. Print the market's own lifetime volume next to each candle's raw volume fields.
                fails["_vol_shown"] = fails.get("_vol_shown", 0) + 1
                raw_fields = [{k: c.get(k) for k in c if "volume" in k or "interest" in k} for c in candles[-3:]]
                print(f"volume check {m['ticker'][:40]}: market volume {m.get('volume')}, "
                      f"sum of candle volume {sum(_num(c, 'volume') for c in candles):.0f} over {len(candles)} candles, "
                      f"last 3 candles {raw_fields}")
            if not candles or sum(_num(c, "volume") for c in candles) < MIN_VOLUME:
                continue
            seen_markets += 1
            per_cat[cat] = per_cat.get(cat, 0) + 1
            for c in candles:
                rows.append({"date": datetime.fromtimestamp(c["end_period_ts"], timezone.utc).date().isoformat(),
                             "ticker": m["ticker"], "series": st, "category": cat, "title": m["title"][:160],
                             "close_time": m["close_time"], "yes_bid": _c(c, "yes_bid"), "yes_ask": _c(c, "yes_ask"),
                             "volume": _num(c, "volume"), "result": m["result"]})
        print(f"{st} ({cat}): {seen_markets} markets so far, {len(rows)} rows, {(time.time() - t0) / 60:.0f} min", flush=True)
    funnel = (f"Settled markets listed: {n_raw:,}; closed since {SINCE} with a yes/no result: {n_dated:,}; "
              f"kid-friendly: {n_kid:,}; {MIN_VOLUME}+ traded: {n_vol:,}; with usable daily prices: {seen_markets:,}")
    problems = ", ".join(f"{k}: {v:,}" for k, v in sorted(fails.items()) if not k.startswith("_")) or "none"
    print(funnel)
    print("Candle request problems:", problems)
    df = pd.DataFrame(rows)
    if seen_markets == 0 and not PROBE:
        print("No usable markets: refusing to publish an empty release (the old one stays).")
        sys.exit(1)
    # Add to the history instead of replacing it (Dec 21: an all-topics run overwrote the earlier topics' rows).
    # Earlier rows come from the current release (downloaded into data/kalshi by the workflow); a row for the same market and day from this run wins.
    new_rows, prev_rows = len(df), 0
    for prev in (ROOT / "data" / "kalshi" / "kalshi_daily.csv.gz",):
        if prev.exists() and prev.stat().st_size > 64:
            old = pd.read_csv(prev)
            prev_rows = len(old)
            df = pd.concat([old, df], ignore_index=True)
    if len(df):
        df = df.drop_duplicates(subset=["date", "ticker"], keep="last").sort_values(["date", "ticker"])
    if not PROBE and len(df) < prev_rows:
        print(f"History would shrink ({prev_rows:,} to {len(df):,} rows): refusing to publish (the old one stays).")
        sys.exit(1)
    print(f"this run: {new_rows:,} rows; history after merging: {len(df):,} rows, {df['ticker'].nunique() if len(df) else 0:,} markets")
    df.to_csv(OUT / "kalshi_daily.csv.gz", index=False)
    (OUT / "SUMMARY.md").write_text(
        f"Kid-friendly series: {len(series)}\n\nSettled markets with {MIN_VOLUME}+ contracts traded: {seen_markets:,}\n\n"
        f"By category: {', '.join(f'{k} {v:,}' for k, v in sorted(per_cat.items())) or 'none'}\n\n"
        f"Daily rows: {len(df):,}" + (f" ({df['date'].min()} to {df['date'].max()})" if len(df) else "") + "\n\n"
        f"{funnel}\n\nCandle request problems: {problems}\n\n"
        f"Stopped at the {MAX_MINUTES:.0f}-minute budget: {'yes' if stopped_early else 'no'}\n\n"
        f"Built {datetime.now(timezone.utc).date()} by scripts/fetch_kalshi.py\n")
    print((OUT / "SUMMARY.md").read_text())


if __name__ == "__main__":
    main()
