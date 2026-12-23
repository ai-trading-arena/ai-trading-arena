"""Download daily OHLCV history for the universe into data/history/<SYMBOL>.csv.

Runs in GitHub Actions (Yahoo is reachable there). Raw (unadjusted for dividends,
split-adjusted) prices are used so fills look like real quotes.
"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "history"
sys.path.insert(0, str(ROOT))
from arena import calendar as cal  # noqa: E402


def last_closed_day(now: datetime | None = None):
    """The latest NYSE trading day whose close is at least an hour in the past (New York time)."""
    now = (now or datetime.now(cal.ET)).astimezone(cal.ET)
    d = now.date()
    while True:
        if cal.is_trading_day(d):
            close = datetime.combine(d, cal.close_time(d), cal.ET)
            if now >= close + timedelta(hours=1):
                return d
        d -= timedelta(days=1)


def fill_recent(s: str, df: pd.DataFrame, now: datetime | None = None) -> pd.DataFrame:
    """Yahoo's full-history download sometimes stops a day short for stocks while its 5-day history has the
    missing session (Dec 23, 2026: every stock ended Dec 21 for 12 hours, crypto was current). Add any newer
    finished trading days from the short history; the next full download replaces them anyway."""
    want = last_closed_day(now)
    if df.empty or df.index[-1].date() >= want:
        return df
    try:
        recent = yf.Ticker(s).history(period="5d", interval="1d", auto_adjust=False)
    except Exception as e:   # the full history is still good; keep it
        print(f"{s}: short history failed ({type(e).__name__})")
        return df
    if recent is None or recent.empty:
        return df
    recent = recent[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
    recent.index = pd.DatetimeIndex([pd.Timestamp(t.date()) for t in recent.index])
    last = df.index[-1].date()
    new = recent[[last < t.date() <= want and cal.is_trading_day(t.date()) for t in recent.index]]
    if new.empty:
        return df
    print(f"{s}: added {len(new)} day(s) from the short history ({new.index[-1].date()})")
    return pd.concat([df, new])


def main(start: str = "2014-01-01") -> None:
    uni = json.loads((ROOT / "config" / "universe.json").read_text())
    syms = list(uni["symbols"]) + uni.get("reference", [])
    OUT.mkdir(parents=True, exist_ok=True)
    failed = []
    for s in syms:
        df = yf.download(s, start=start, progress=False, auto_adjust=False, multi_level_index=False)
        if df is None or df.empty:
            failed.append(s)
            continue
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        if not s.endswith("-USD"):   # crypto trades every day and comes back current
            df = fill_recent(s, df)
        df.index.name = "Date"
        df.round(6).to_csv(OUT / f"{s.replace('^', '_')}.csv")
        print(f"{s}: {len(df)} rows {df.index[0].date()} -> {df.index[-1].date()}")
    if failed:
        print("FAILED:", failed)
        sys.exit(1 if len(failed) > 3 else 0)


if __name__ == "__main__":
    main(*sys.argv[1:])
