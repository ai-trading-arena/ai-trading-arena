"""Download daily OHLCV history for the universe into data/history/<SYMBOL>.csv.

Runs in GitHub Actions (Yahoo is reachable there). Raw (unadjusted for dividends,
split-adjusted) prices are used so fills look like real quotes.

The same download also brings each stock and fund's cash payouts (dividends: ex-date and dollars per share,
split-adjusted like the prices), saved to data/history/actions/dividends.csv for the payout credit (owner approved
Dec 23, P-20261223-4). A failed or empty payout download never wipes what the file already has.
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


def alpaca_bars(symbols: list[str], start, end, now: datetime | None = None) -> dict[str, pd.DataFrame]:
    """Daily bars from Alpaca's market-data API (read-only; owner approved the keys in the nightly, Dec 23) for
    finished trading days from `start` to `end`, split-adjusted like the Yahoo history. {} without keys."""
    import os
    from arena.safety import safe_get
    k, sec = os.environ.get("ALPACA_API_KEY"), os.environ.get("ALPACA_SECRET_KEY")
    if not (k and sec and symbols):
        return {}
    hdr = {"APCA-API-KEY-ID": k, "APCA-API-SECRET-KEY": sec}
    rows: dict[str, list] = {}
    for feed in ("sip", "iex"):    # sip (all exchanges) for past days; iex if the plan refuses sip
        rows, token, ok = {}, None, True
        while True:
            params = {"symbols": ",".join(symbols), "timeframe": "1Day", "start": start.isoformat(),
                      "end": end.isoformat(), "adjustment": "split", "feed": feed, "limit": 10000}
            if token:
                params["page_token"] = token
            try:
                r = safe_get("https://data.alpaca.markets/v2/stocks/bars", headers=hdr, params=params, timeout=30)
            except Exception as e:
                print(f"Alpaca bars failed ({type(e).__name__})")
                return {}
            if r.status_code in (401, 403) and feed == "sip":
                ok = False
                break
            if r.status_code != 200:
                print(f"Alpaca bars: HTTP {r.status_code}")
                return {}
            js = r.json()
            for sym, bars in (js.get("bars") or {}).items():
                rows.setdefault(sym, []).extend(bars)
            token = js.get("next_page_token")
            if not token:
                break
        if ok:
            break
    want = last_closed_day(now)
    out = {}
    for sym, bars in rows.items():
        recs = []
        for b in bars:
            d = pd.Timestamp(b["t"]).tz_convert(cal.ET).date()
            if start <= d <= min(end, want) and cal.is_trading_day(d) and b.get("c"):
                recs.append((pd.Timestamp(d), float(b["o"]), float(b["h"]), float(b["l"]), float(b["c"]), float(b.get("v") or 0)))
        if recs:
            out[sym] = pd.DataFrame([r[1:] for r in recs], index=pd.DatetimeIndex([r[0] for r in recs]),
                                    columns=["Open", "High", "Low", "Close", "Volume"])
    return out


def fill_from_alpaca(frames: dict[str, pd.DataFrame], now: datetime | None = None) -> None:
    """Stocks still short of the last finished trading day after both Yahoo calls get the missing days from
    Alpaca. The next full Yahoo download replaces them, so Alpaca only bridges a gap."""
    want = last_closed_day(now)
    stale = {s: df.index[-1].date() for s, df in frames.items()
             if not s.endswith("-USD") and not s.startswith("^") and df.index[-1].date() < want}
    if not stale:
        return
    got = alpaca_bars(sorted(stale), min(stale.values()) + timedelta(days=1), want, now)
    for s, last in stale.items():
        add = got.get(s)
        if add is None:
            continue
        add = add[[d.date() > last for d in add.index]]
        if not add.empty:
            frames[s] = pd.concat([frames[s], add])
            print(f"{s}: added {len(add)} day(s) from Alpaca ({add.index[-1].date()})")
    left = [s for s, df in frames.items() if s in stale and df.index[-1].date() < want]
    if left:
        print(f"::warning::{len(left)} symbols still end before {want}: {', '.join(left[:10])}")


DIV_FILE = OUT / "actions" / "dividends.csv"
MAX_PAYOUT_SHARE = 0.25   # payouts above this share of the price are data errors


def payouts_in(df: pd.DataFrame) -> pd.Series | None:
    """Cash payouts per share by ex-date from a download made with actions=True; None when the column is missing
    (that download can't say anything about payouts)."""
    if df is None or "Dividends" not in df.columns:
        return None
    d = pd.to_numeric(df["Dividends"], errors="coerce").fillna(0.0)
    d = d[d > 0]
    if "Close" in df.columns and len(d):
        # A payout over MAX_PAYOUT_SHARE of the share price that day is a data error (real fund payouts are a few
        # percent at most), so a typo can't hand a bot free money: drop it and say so.
        close = pd.to_numeric(df["Close"], errors="coerce").reindex(d.index)
        bad = close.notna() & (d > MAX_PAYOUT_SHARE * close)
        if bad.any():
            print(f"::warning::{int(bad.sum())} payout(s) over {MAX_PAYOUT_SHARE:.0%} of the share price dropped as a data error")
            d = d[~bad]
    d.index = pd.DatetimeIndex([pd.Timestamp(t.date()) for t in d.index])
    return d.groupby(level=0).sum()


def merge_payouts(old: pd.DataFrame, new: dict[str, pd.Series]) -> pd.DataFrame:
    """The payouts file after tonight's download: each symbol's payouts from tonight where it has any, added to the
    rows already saved (a payout Yahoo drops by mistake is kept; a corrected amount replaces the old one). A symbol
    whose download failed or came back with no payouts keeps its saved rows."""
    rows = [] if old is None or old.empty else [old[["date", "symbol", "amount"]]]
    for sym, ser in new.items():
        if ser is None or ser.empty:
            continue
        rows.append(pd.DataFrame({"date": [t.strftime("%Y-%m-%d") for t in ser.index], "symbol": sym,
                                  "amount": ser.to_numpy(dtype=float).round(6)}))
    if not rows:
        return pd.DataFrame(columns=["date", "symbol", "amount"])
    out = pd.concat(rows, ignore_index=True)
    out = out.drop_duplicates(["date", "symbol"], keep="last")   # tonight's rows come last
    return out.sort_values(["date", "symbol"]).reset_index(drop=True)


def save_payouts(new: dict[str, pd.Series], path: Path = DIV_FILE) -> None:
    old = None
    if path.exists():
        try:
            old = pd.read_csv(path, dtype={"date": str, "symbol": str})
        except (OSError, ValueError, pd.errors.EmptyDataError) as e:
            print(f"::warning::could not read the saved payouts ({type(e).__name__}); keeping the file as it is")
            return
    if not any(v is not None and not v.empty for v in new.values()):
        print("::warning::no payouts came back from Yahoo tonight; keeping the saved payouts file")
        return
    out = merge_payouts(old, new)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    out.to_csv(tmp, index=False)
    tmp.replace(path)
    print(f"payouts: {len(out)} rows for {out['symbol'].nunique()} symbols, latest {out['date'].max()}")


def main(start: str = "2014-01-01") -> None:
    uni = json.loads((ROOT / "config" / "universe.json").read_text())
    syms = list(uni["symbols"]) + uni.get("reference", [])
    OUT.mkdir(parents=True, exist_ok=True)
    failed, frames, payouts = [], {}, {}
    for s in syms:
        df = yf.download(s, start=start, progress=False, auto_adjust=False, multi_level_index=False, actions=True)
        if df is None or df.empty:
            failed.append(s)
            continue
        if not s.endswith("-USD") and not s.startswith("^"):   # crypto and the VIX index pay nothing
            payouts[s] = payouts_in(df)
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        if not s.endswith("-USD"):   # crypto trades every day and comes back current
            df = fill_recent(s, df)
        frames[s] = df
    fill_from_alpaca(frames)
    try:
        save_payouts(payouts)
    except Exception as e:   # prices matter more: never fail the night over payouts
        print(f"::warning::payouts not saved ({type(e).__name__}); keeping the saved file")
    for s, df in frames.items():
        df.index.name = "Date"
        df.round(6).to_csv(OUT / f"{s.replace('^', '_')}.csv")
        print(f"{s}: {len(df)} rows {df.index[0].date()} -> {df.index[-1].date()}")
    if failed:
        print("FAILED:", failed)
        sys.exit(1 if len(failed) > 3 else 0)


if __name__ == "__main__":
    main(*sys.argv[1:])
