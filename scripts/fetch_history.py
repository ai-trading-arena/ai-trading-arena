"""Download daily OHLCV history for the universe into data/history/<SYMBOL>.csv.

Runs in GitHub Actions (Yahoo is reachable there). Raw (unadjusted for dividends,
split-adjusted) prices are used so fills look like real quotes.
"""
import json
import sys
from pathlib import Path

import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "history"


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
        df.index.name = "Date"
        df.round(6).to_csv(OUT / f"{s.replace('^', '_')}.csv")
        print(f"{s}: {len(df)} rows {df.index[0].date()} -> {df.index[-1].date()}")
    if failed:
        print("FAILED:", failed)
        sys.exit(1 if len(failed) > 3 else 0)


if __name__ == "__main__":
    main(*sys.argv[1:])
