"""Download daily OHLCV history for the universe into data/history/<SYMBOL>.csv.

Runs in GitHub Actions (Yahoo is reachable there). Raw (unadjusted for dividends,
split-adjusted) prices are used so fills look like real quotes.

Sources (owner approved Dec 24, P-20261224-3): Alpaca's read-only market data (SIP feed, all exchanges, so the
volume is consolidated like Yahoo's) is the first source for the last RECENT_DAYS finished trading days of every
stock and fund; Yahoo keeps the long history, the VIX index, crypto and the payouts, and backs up any symbol or day
Alpaca doesn't return. Each night the two sources' closes are compared on the days both have, with a warning for any
gap over CLOSE_GAP. Only finished sessions are written (an hour after the close, half days included).

The same download also brings each stock and fund's cash payouts (dividends: ex-date and dollars per share,
split-adjusted like the prices), saved to data/history/actions/dividends.csv for the payout credit (owner approved
Dec 23, P-20261223-4). A failed or empty payout download never wipes what the file already has.
"""
import json
import sys
from datetime import date, datetime, time, timedelta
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


RECENT_DAYS = 10      # finished trading days taken from Alpaca first
CLOSE_GAP = 0.005     # warn when Alpaca's and Yahoo's close differ by more than this


def yahoo_only(s: str) -> bool:
    """Crypto (Alpaca's crypto volume is one venue's, Yahoo's is the whole market) and the VIX index (Alpaca has no
    indexes) stay on Yahoo."""
    return s.endswith("-USD") or s.startswith("^")


def recent_window(n: int = RECENT_DAYS, now: datetime | None = None) -> tuple[date, date]:
    """First and last of the latest n finished NYSE trading days."""
    last = d = last_closed_day(now)
    k = 1
    while k < n:
        d -= timedelta(days=1)
        if cal.is_trading_day(d):
            k += 1
    return d, last


def drop_partial(s: str, df: pd.DataFrame, now: datetime | None = None) -> pd.DataFrame:
    """A stock, fund or VIX download made during the session ends in today's unfinished bar: keep finished days
    only (a nightly started by hand at noon, or before 2 PM on a 1 PM half day, writes no partial day)."""
    if s.endswith("-USD") or df.empty:   # crypto: as before
        return df
    want = last_closed_day(now)
    keep = [t.date() <= want for t in df.index]
    if all(keep):
        return df
    print(f"{s}: left out {len(keep) - sum(keep)} unfinished day(s) after {want}")
    return df[keep]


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
    finished trading days from `start` to `end`, split-adjusted like the Yahoo history. SIP feed only (all exchanges:
    the free plan allows it for data over 15 minutes old); IEX volume is a sliver of the market's and would skew the
    dollar-volume screens, so a refused SIP request returns nothing and Yahoo stays. {} without keys or on failure."""
    import os
    from arena.safety import safe_get
    k, sec = os.environ.get("ALPACA_API_KEY"), os.environ.get("ALPACA_SECRET_KEY")
    if not (k and sec and symbols):
        return {}
    hdr = {"APCA-API-KEY-ID": k, "APCA-API-SECRET-KEY": sec}
    now_et = (now or datetime.now(cal.ET)).astimezone(cal.ET)
    # Daily bars are stamped at midnight New York time; ask through the end of `end` but never for the last 15
    # minutes, which the free plan refuses on the SIP feed.
    q_start = datetime.combine(start, time(0), cal.ET)
    q_end = min(datetime.combine(end, time(23, 59), cal.ET), now_et - timedelta(minutes=16))
    rows: dict[str, list] = {}
    token = None
    while True:
        params = {"symbols": ",".join(symbols), "timeframe": "1Day", "start": q_start.isoformat(),
                  "end": q_end.isoformat(), "adjustment": "split", "feed": "sip", "limit": 10000}
        if token:
            params["page_token"] = token
        try:
            r = safe_get("https://data.alpaca.markets/v2/stocks/bars", headers=hdr, params=params, timeout=30)
            if r.status_code != 200:
                print(f"::warning::Alpaca daily bars: HTTP {r.status_code}; using Yahoo")
                return {}
            js = r.json()
        except Exception as e:
            print(f"::warning::Alpaca daily bars failed ({type(e).__name__}); using Yahoo")
            return {}
        for sym, bars in (js.get("bars") or {}).items():
            rows.setdefault(sym, []).extend(bars or [])
        token = js.get("next_page_token")
        if not token:
            break
    want = last_closed_day(now)
    out = {}
    for sym, bars in rows.items():
        recs = {}
        for b in bars:
            try:
                d = pd.Timestamp(b["t"]).tz_convert(cal.ET).date()
                row = (float(b["o"]), float(b["h"]), float(b["l"]), float(b["c"]), int(b.get("v") or 0))
            except (KeyError, TypeError, ValueError):
                continue
            if start <= d <= min(end, want) and cal.is_trading_day(d) and row[3] > 0:
                recs[pd.Timestamp(d)] = row
        recs = sorted(recs.items())
        if recs:
            out[sym] = pd.DataFrame([r[1] for r in recs], index=pd.DatetimeIndex([r[0] for r in recs]),
                                    columns=["Open", "High", "Low", "Close", "Volume"])
    return out


def use_alpaca_recent(frames: dict[str, pd.DataFrame], now: datetime | None = None, n: int = RECENT_DAYS) -> dict:
    """Alpaca first for the latest n finished trading days of every stock and fund (owner approved Dec 24,
    P-20261224-3): its bars replace Yahoo's for those days, and fill days Yahoo is missing. Older history, and any
    symbol or day Alpaca doesn't return, stays Yahoo's. Compares the two closes on the days both have and warns
    over CLOSE_GAP. Returns a summary (also printed); never raises."""
    start, want = recent_window(n, now)
    stocks = sorted(s for s, df in frames.items() if not yahoo_only(s) and not df.empty)
    got = alpaca_bars(stocks, start, want, now) if stocks else {}
    used, diffs = [], []
    for s in stocks:
        a = got.get(s)
        if a is None or a.empty:
            continue
        y = frames[s]
        both = a.index.intersection(y.index)
        for t in both:
            yc, ac = float(y.at[t, "Close"]), float(a.at[t, "Close"])
            if yc > 0 and abs(ac / yc - 1) > CLOSE_GAP:
                diffs.append((s, t.date(), ac, yc))
        frames[s] = pd.concat([y[~y.index.isin(a.index)], a[y.columns]]).sort_index()
        used.append(s)
    for s, d, ac, yc in diffs:
        print(f"{s} {d}: Alpaca close {ac:.4f}, Yahoo close {yc:.4f} ({ac / yc - 1:+.2%})")
    if diffs:
        listed = "; ".join(f"{s} {d} Alpaca {ac:.2f} Yahoo {yc:.2f}" for s, d, ac, yc in diffs[:20])
        more = f" and {len(diffs) - 20} more" if len(diffs) > 20 else ""
        print(f"::warning::{len(diffs)} close difference(s) over {CLOSE_GAP:.1%} between Alpaca and Yahoo "
              f"(Alpaca used): {listed}{more}")
    summary = {"alpaca": len(used), "yahoo": len(frames) - len(used), "days": n, "diffs": len(diffs),
               "start": start, "end": want}
    print(f"prices: Alpaca {len(used)} symbols for the last {n} days, Yahoo {len(frames) - len(used)}; "
          f"{len(diffs)} close differences over {CLOSE_GAP:.1%}")
    return summary


def fill_from_alpaca(frames: dict[str, pd.DataFrame], now: datetime | None = None) -> None:
    """Stocks still short of the last finished trading day after Alpaca's recent bars and both Yahoo calls (a gap
    older than the recent window) get the missing days from Alpaca."""
    want = last_closed_day(now)
    stale = {s: df.index[-1].date() for s, df in frames.items()
             if not yahoo_only(s) and df.index[-1].date() < want}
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


def saved_history(s: str) -> pd.DataFrame | None:
    """The history already saved for s (data/history), or None. Used when Yahoo returns nothing."""
    f = OUT / f"{s.replace('^', '_')}.csv"
    if not f.exists():
        return None
    try:
        df = pd.read_csv(f, index_col=0, parse_dates=True)
    except (OSError, ValueError, pd.errors.EmptyDataError):
        return None
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"]) if len(df) else df
    return df if len(df) else None


def main(start: str = "2014-01-01", now: datetime | None = None) -> None:
    uni = json.loads((ROOT / "config" / "universe.json").read_text())
    syms = list(uni["symbols"]) + uni.get("reference", [])
    OUT.mkdir(parents=True, exist_ok=True)
    failed, frames, payouts, kept = [], {}, {}, []
    for s in syms:
        try:
            df = yf.download(s, start=start, progress=False, auto_adjust=False, multi_level_index=False, actions=True)
        except Exception:   # a Yahoo outage can raise instead of returning nothing
            df = None
        if df is None or df.empty:
            saved = saved_history(s)
            if saved is None:
                failed.append(s)
            else:   # Yahoo down (backlog, Dec 29): keep the saved history; Alpaca adds the latest days below
                frames[s] = saved
                kept.append(s)
            continue
        if not s.endswith("-USD") and not s.startswith("^"):   # crypto and the VIX index pay nothing
            payouts[s] = payouts_in(df)
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        df = drop_partial(s, df, now)
        if df.empty:
            failed.append(s)
            continue
        frames[s] = df
    try:   # Alpaca first for the latest days; Yahoo stays for anything it doesn't return
        use_alpaca_recent(frames, now)
    except Exception as e:
        print(f"::warning::Alpaca recent prices skipped ({type(e).__name__}); using Yahoo")
    want = last_closed_day(now)
    for s, df in list(frames.items()):
        if not s.endswith("-USD") and df.index[-1].date() < want:   # crypto trades every day and comes back current
            frames[s] = fill_recent(s, df, now)
    try:
        fill_from_alpaca(frames, now)
    except Exception as e:
        print(f"::warning::Alpaca gap fill skipped ({type(e).__name__})")
    try:
        save_payouts(payouts)
    except Exception as e:   # prices matter more: never fail the night over payouts
        print(f"::warning::payouts not saved ({type(e).__name__}); keeping the saved file")
    for s, df in frames.items():
        df.index.name = "Date"
        df.round(6).to_csv(OUT / f"{s.replace('^', '_')}.csv")
        print(f"{s}: {len(df)} rows {df.index[0].date()} -> {df.index[-1].date()}")
    if kept:
        print(f"::warning::Yahoo returned nothing for {len(kept)} symbols; kept their saved history (Alpaca filled recent days where it could)")
    if failed:
        print("FAILED:", failed)
        sys.exit(1 if len(failed) > 3 else 0)


if __name__ == "__main__":
    main(*sys.argv[1:])
