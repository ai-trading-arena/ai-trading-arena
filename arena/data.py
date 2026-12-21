"""Market data: daily history panel (from data/history) and live quotes.

Live quotes come from Alpaca's market-data API when ALPACA_API_KEY and
ALPACA_SECRET_KEY are set (real-time), otherwise from Yahoo via yfinance.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config
from .safety import safe_get


@dataclass
class Panel:
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame

    @property
    def dates(self) -> pd.DatetimeIndex:
        return self.close.index

    def adv(self, window: int = 20) -> pd.DataFrame:
        return (self.close * self.volume).rolling(window, min_periods=5).mean()

    def vol(self, window: int = 20) -> pd.DataFrame:
        return np.log(self.close).diff().rolling(window, min_periods=10).std() * np.sqrt(252)


INSIDER_DIR = config.DATA_DIR / "insiders"   # whale bot data, downloaded from the insider-data release (git-ignored)


def load_panel(symbols: list[str] | None = None, calendar: str = "SPY", insiders: bool = False) -> Panel:
    """Daily history. insiders=True adds every stock in data/insiders/prices (the whale bot's universe)."""
    syms = symbols or list(config.universe()) + ["^VIX"]
    frames = {}
    for s in syms:
        f = config.HISTORY_DIR / f"{s.replace('^', '_')}.csv"
        if f.exists():
            frames[s] = pd.read_csv(f, index_col=0, parse_dates=True)
    if insiders and (INSIDER_DIR / "prices").exists():
        for f in sorted((INSIDER_DIR / "prices").glob("*.csv")):
            if f.stem not in frames:
                frames[f.stem] = pd.read_csv(f, index_col=0, parse_dates=True)
    cal = frames[calendar].index
    out = {}
    for field in ("Open", "High", "Low", "Close", "Volume"):
        df = pd.DataFrame({s: d[field] for s, d in frames.items()})
        # Trade on NYSE days only; crypto prints are sampled on those days.
        out[field.lower()] = df.reindex(cal)
    return Panel(**out)


# ---------------------------------------------------------------- live quotes
def _alpaca_headers() -> dict | None:
    k, s = os.environ.get("ALPACA_API_KEY"), os.environ.get("ALPACA_SECRET_KEY")
    if not k or not s:
        return None
    return {"APCA-API-KEY-ID": k, "APCA-API-SECRET-KEY": s}


def live_quotes(symbols: list[str]) -> tuple[dict, str]:
    """Latest tradeable price per symbol (mid of bid/ask when available). Returns (prices, source).

    Alpaca first; any symbol it misses is filled from Yahoo. If Alpaca fails outright the source reads
    "yahoo (backup)" so the tick can show a warning. If both fail, the prices are empty and the tick trades
    nothing rather than crash."""
    hdr = _alpaca_headers()
    out, src = {}, "yahoo"
    if hdr:
        try:
            out, src = _alpaca_quotes(symbols, hdr), "alpaca"
        except Exception as e:  # fall back rather than miss a tick
            print("alpaca quote error:", type(e).__name__)
            src = "yahoo (backup)"
    missing = [s for s in symbols if s not in out]
    if missing:
        try:
            got = _yahoo_quotes(missing)
        except Exception as e:
            print("yahoo quote error:", type(e).__name__)
            got = {}
        out.update({k: v for k, v in got.items() if v and v > 0})
        if src == "alpaca" and got:
            src = "alpaca+yahoo"
    return out, src


def option_chain(under: str, exp_from, exp_to, spot: float, kind: str = "C") -> dict:
    """Listed option contracts for one underlying with their bid and ask, from Alpaca's option market data
    (read-only): {"NUGT 2027-01-22 C 122": (bid, ask)}. Empty without Alpaca keys or on any error, so the live
    tick falls back to the model price."""
    hdr = _alpaca_headers()
    if not hdr:
        return {}
    from .options import from_occ
    out, token = {}, None
    try:
        for _ in range(5):
            params = {"feed": os.environ.get("ALPACA_OPTIONS_FEED", "indicative"), "type": "call" if kind == "C" else "put",
                      "expiration_date_gte": exp_from.isoformat(), "expiration_date_lte": exp_to.isoformat(),
                      "strike_price_gte": round(spot * 0.5, 2), "strike_price_lte": round(spot * 2.0, 2), "limit": 1000,
                      **({"page_token": token} if token else {})}
            r = safe_get(f"https://data.alpaca.markets/v1beta1/options/snapshots/{under}",
                         headers=hdr, params=params, timeout=20)
            r.raise_for_status()
            j = r.json()
            for code, snap in (j.get("snapshots") or {}).items():
                q = snap.get("latestQuote") or {}
                try:
                    out[from_occ(code)] = (float(q.get("bp") or 0), float(q.get("ap") or 0))
                except ValueError:
                    continue
            token = j.get("next_page_token")
            if not token:
                break
    except Exception as e:
        print("option chain error:", under, type(e).__name__)
        return {}
    return out


TRADE_MAX_AGE_MIN = 30   # an Alpaca last trade older than this is not a live price (thin stocks can go hours)


def _fresh_trade_price(trade: dict, now: pd.Timestamp | None = None) -> float:
    """Price of an Alpaca snapshot's latestTrade, or 0 when it is missing, undated or older than
    TRADE_MAX_AGE_MIN minutes (`t` is an RFC 3339 time). A 0 leaves the symbol to the Yahoo fill-in."""
    try:
        when = pd.Timestamp(trade.get("t"))
        if when.tzinfo is None:
            when = when.tz_localize("UTC")
        now = now if now is not None else pd.Timestamp.now(tz="UTC")
        if pd.isna(when) or now - when > pd.Timedelta(minutes=TRADE_MAX_AGE_MIN):
            return 0.0
        return float(trade.get("p") or 0)
    except (TypeError, ValueError):
        return 0.0


def _alpaca_quotes(symbols, hdr) -> dict:
    out = {}
    stocks = [s for s in symbols if config.sym_info(s)["class"] != "crypto"]
    crypto = [s.replace("-USD", "/USD") for s in symbols if config.sym_info(s)["class"] == "crypto"]
    if stocks:
        r = safe_get("https://data.alpaca.markets/v2/stocks/snapshots", headers=hdr,
                     params={"symbols": ",".join(stocks), "feed": os.environ.get("ALPACA_FEED", "iex")}, timeout=20)
        r.raise_for_status()
        for s, snap in r.json().items():
            q, t = snap.get("latestQuote") or {}, snap.get("latestTrade") or {}
            bid, ask = q.get("bp") or 0, q.get("ap") or 0
            mid = (bid + ask) / 2 if bid and ask and ask >= bid and (ask - bid) / ask < 0.02 else 0
            out[s] = float(mid or _fresh_trade_price(t) or 0)
    if crypto:
        r = safe_get("https://data.alpaca.markets/v1beta3/crypto/us/snapshots", headers=hdr,
                     params={"symbols": ",".join(crypto)}, timeout=20)
        r.raise_for_status()
        for s, snap in r.json().get("snapshots", {}).items():
            t = snap.get("latestTrade") or {}
            out[s.replace("/USD", "-USD")] = float(_fresh_trade_price(t) or 0)
    return {k: v for k, v in out.items() if v > 0}


def _yahoo_quotes(symbols) -> dict:
    import yfinance as yf

    data = yf.download(symbols, period="1d", interval="1m", prepost=True, progress=False,
                       auto_adjust=False, threads=True)
    out = {}
    if data is None or data.empty:
        return out
    close = data["Close"] if isinstance(data.columns, pd.MultiIndex) else data[["Close"]].rename(columns={"Close": symbols[0]})
    for s in symbols:
        if s in close:
            ser = close[s].dropna()
            if len(ser):
                out[s] = float(ser.iloc[-1])
    return out
