"""Market data: daily history panel (from data/history) and live quotes.

Live quotes come from Alpaca's market-data API when ALPACA_API_KEY and
ALPACA_SECRET_KEY are set (real-time), otherwise from Yahoo via yfinance.
"""
from __future__ import annotations

import hashlib
import os
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, tickctx
from .safety import safe_get


@dataclass
class Panel:
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    # Cash payout per share on each ex-date (0 where none), same index and columns as close (owner approved Dec 23,
    # P-20261223-4). None for a panel built by hand: no payouts.
    div: pd.DataFrame | None = None
    # adv()/vol() results by window (performance review, Dec 23): a tick asked for the same full-panel rolling
    # averages once per bot. Same numbers, computed once per panel. Callers must not modify what they get back.
    _memo: dict = field(default_factory=dict, init=False, repr=False, compare=False)
    # The hash of every input file (_input_key) when load_panel built it with the cache on; None otherwise. Lets a
    # caller cache results computed from this exact history (arena/recipe.py's comparison windows, Dec 24).
    key: str | None = field(default=None, repr=False, compare=False)

    @property
    def dates(self) -> pd.DatetimeIndex:
        return self.close.index

    def _cached(self, key, make):
        # Keyed on the frames' identities too, so a panel whose close or volume frame is swapped recomputes.
        k = (key, id(self.close), id(self.volume))
        if k not in self._memo:
            self._memo[k] = make()
        return self._memo[k]

    def adv(self, window: int = 20) -> pd.DataFrame:
        return self._cached(("adv", window), lambda: (self.close * self.volume).rolling(window, min_periods=5).mean())

    def vol(self, window: int = 20) -> pd.DataFrame:
        return self._cached(("vol", window),
                            lambda: np.log(self.close).diff().rolling(window, min_periods=10).std() * np.sqrt(252))


INSIDER_DIR = config.DATA_DIR / "insiders"   # whale bot data, downloaded from the insider-data release (git-ignored)


_FIELDS = ("Open", "High", "Low", "Close", "Volume")
_CACHED = _FIELDS + ("Div",)   # what the cache stores: the price fields plus the payouts frame
_CACHE_VERSION = 3   # 2: the panel carries payouts (Dec 23); 3: written compressed (E5, Dec 24)
# zlib level 1 (E5, Dec 24): the insider panel goes from 494 MB to about 96 MB and saves in about 3.5 s;
# numpy's savez_compressed (level 6) is only 10% smaller but 5 times slower to write. Loading takes the same
# time either way (about 1.5 s), and the arrays come back bit for bit: compression is lossless.
_CACHE_ZLIB_LEVEL = 1


def dividends_file() -> Path:
    """Cash payouts per share by ex-date (date,symbol,amount), written by scripts/fetch_history.py. In a folder of its
    own so code that reads every data/history/*.csv as a price file never picks it up."""
    return config.HISTORY_DIR / "actions" / "dividends.csv"


def load_dividends() -> pd.DataFrame:
    """Every recorded cash payout: columns date (YYYY-MM-DD), symbol, amount (dollars per share, split-adjusted like
    the price history). Empty when the file is missing or unreadable, so prices still load."""
    f = dividends_file()
    cols = ["date", "symbol", "amount"]
    if not f.exists():
        return pd.DataFrame(columns=cols)
    try:
        df = pd.read_csv(f, dtype={"date": str, "symbol": str})
    except (OSError, ValueError, pd.errors.EmptyDataError):
        return pd.DataFrame(columns=cols)
    if not set(cols) <= set(df.columns):
        return pd.DataFrame(columns=cols)
    df = df[cols].dropna()
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df["date"] = df["date"].str[:10]
    return df[df["amount"] > 0].reset_index(drop=True)


def _div_frame(index: pd.DatetimeIndex, columns: pd.Index) -> pd.DataFrame:
    """Payouts laid on the panel's trading days: each ex-date's amount on that day (or the next trading day, if an
    ex-date ever falls off the calendar). Payouts after the last bar are left out (the live tick reads the file)."""
    out = pd.DataFrame(0.0, index=index, columns=columns)
    if not len(index):
        return out
    d = load_dividends()
    d = d[d["symbol"].isin(columns)]
    for day, sym, amt in zip(pd.to_datetime(d["date"]), d["symbol"], d["amount"]):
        i = index.searchsorted(day)
        if i < len(index):
            out.iat[i, columns.get_loc(sym)] += float(amt)
    return out


def _panel_files(syms: list[str], insiders: bool) -> list[tuple[str, Path]]:
    """(symbol, csv) pairs in the exact order load_panel merges them."""
    out, seen = [], set()
    for s in syms:
        f = config.HISTORY_DIR / f"{s.replace('^', '_')}.csv"
        if f.exists():
            out.append((s, f))
            seen.add(s)
    if insiders and (INSIDER_DIR / "prices").exists():
        for f in sorted((INSIDER_DIR / "prices").glob("*.csv")):
            if f.stem not in seen:
                out.append((f.stem, f))
                seen.add(f.stem)
    return out


def _build_panel(files: list[tuple[str, Path]], calendar: str) -> Panel:
    frames = {}
    for s, f in files:
        frames[s] = pd.read_csv(f, index_col=0, parse_dates=True)
    cal = frames[calendar].index
    out = {}
    for field in _FIELDS:
        df = pd.DataFrame({s: d[field] for s, d in frames.items()})
        # Trade on NYSE days only; crypto prints are sampled on those days.
        out[field.lower()] = df.reindex(cal)
    out["div"] = _div_frame(out["close"].index, out["close"].columns)
    return Panel(**out)


# Panel cache: one compressed numpy .npz per (symbols, calendar, insiders) in data/cache/ (git-ignored), keyed on a hash of
# every input CSV's name and bytes, so it rebuilds by itself when any file changes and survives a fresh checkout
# (the tick restores it with actions/cache). Plain arrays only, loaded with allow_pickle=False: a cache file can
# never run code, and one whose key does not match the inputs is ignored and rewritten.
def _cache_dir() -> Path:
    return config.HISTORY_DIR.parent / "cache"


def _input_key(files: list[tuple[str, Path]], calendar: str) -> str:
    h = hashlib.blake2b(digest_size=20)
    h.update(f"v{_CACHE_VERSION}|pandas {pd.__version__}|numpy {np.__version__}|cal {calendar}".encode())
    for s, f in files:
        b = f.read_bytes()
        h.update(f"|{s}|{f.name}|{len(b)}|".encode())
        h.update(b)
    # The payouts file is an input too: a new or corrected payout rebuilds the cache.
    d = dividends_file()
    b = d.read_bytes() if d.exists() else b""
    h.update(f"|payouts|{len(b)}|".encode())
    h.update(b)
    return h.hexdigest()


def _cache_path(syms: list[str], calendar: str, insiders: bool) -> Path:
    tag = hashlib.blake2b("\n".join([calendar, str(insiders), *syms]).encode(), digest_size=8).hexdigest()
    return _cache_dir() / f"panel-{tag}.npz"


def _write_npz(path: Path, arrays: dict) -> None:
    """A compressed .npz that np.load reads like np.savez's (one .npy per array inside a zip). Never pickles."""
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=_CACHE_ZLIB_LEVEL) as zf:
        for name, a in arrays.items():
            with zf.open(f"{name}.npy", "w", force_zip64=True) as fh:
                np.lib.format.write_array(fh, np.asanyarray(a), allow_pickle=False)


def _save_cache(path: Path, key: str, panel: Panel) -> None:
    first = panel.close
    arrays = {"key": np.array(key), "index": first.index.asi8, "index_dtype": np.array(str(first.index.dtype)),
              "index_name": np.array(first.index.name or ""), "columns": np.array(list(first.columns), dtype=str)}
    for field in _CACHED:
        df = getattr(panel, field.lower())
        if df is None:
            return
        # Only cache what round-trips exactly: numeric columns, same index and columns as Close.
        if (any(d.kind not in "fiub" for d in df.dtypes) or not df.index.equals(first.index)
                or df.index.dtype != first.index.dtype or not df.columns.equals(first.columns)):
            return
        kinds = [str(d) for d in df.dtypes]
        arrays[f"{field}:dtypes"] = np.array(kinds, dtype=str)
        for kind in sorted(set(kinds)):   # one 2-D block per column type (e.g. ^VIX volume can be int64)
            arrays[f"{field}:{kind}"] = df.loc[:, [k == kind for k in kinds]].to_numpy()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        _write_npz(tmp, arrays)
        os.replace(tmp, path)   # atomic: parallel backtest workers never see half a file
    except OSError:
        tmp.unlink(missing_ok=True)


def _load_cache(path: Path, key: str) -> Panel | None:
    try:
        with np.load(path, allow_pickle=False) as z:
            if str(z["key"]) != key:
                return None
            idx_name = str(z["index_name"]) or None
            index = pd.DatetimeIndex(z["index"].astype(str(z["index_dtype"])), name=idx_name)
            columns = pd.Index([str(c) for c in z["columns"]])
            out = {}
            for field in _CACHED:
                kinds = [str(k) for k in z[f"{field}:dtypes"]]
                if len(kinds) != len(columns):
                    return None
                blocks = {k: z[f"{field}:{k}"] for k in set(kinds)}
                if any(b.shape != (len(index), kinds.count(k)) or str(b.dtype) != k for k, b in blocks.items()):
                    return None
                if len(blocks) == 1:
                    out[field.lower()] = pd.DataFrame(next(iter(blocks.values())), index=index, columns=columns)
                    continue
                pos = {k: 0 for k in blocks}
                cols = {}
                for c, k in zip(columns, kinds):
                    cols[c] = blocks[k][:, pos[k]]
                    pos[k] += 1
                out[field.lower()] = pd.DataFrame(cols, index=index, columns=columns)
            return Panel(**out)
    except (OSError, KeyError, ValueError, TypeError, EOFError, zipfile.BadZipFile, zlib.error):
        return None   # a damaged or foreign file is rebuilt, never trusted


def load_panel(symbols: list[str] | None = None, calendar: str = "SPY", insiders: bool = False,
               cache: bool = True) -> Panel:
    """Daily history. insiders=True adds every stock in data/insiders/prices (the whale bot's universe).

    cache=True reads and refreshes the data/cache/ copy (same Panel, a few times faster); set
    ARENA_PANEL_CACHE=0 to turn it off everywhere."""
    syms = symbols or list(config.universe()) + ["^VIX"]
    files = _panel_files(syms, insiders)
    if not cache or os.environ.get("ARENA_PANEL_CACHE", "1") == "0":
        return _build_panel(files, calendar)
    key = _input_key(files, calendar)
    path = _cache_path(syms, calendar, insiders)
    panel = _load_cache(path, key) if path.exists() else None
    if panel is None:
        panel = _build_panel(files, calendar)
        _save_cache(path, key, panel)
    panel.key = key
    return panel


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
            with tickctx.timed("quotes_alpaca"):
                out, src = _alpaca_quotes(symbols, hdr), "alpaca"
        except Exception as e:  # fall back rather than miss a tick
            print("alpaca quote error:", type(e).__name__)
            src = "yahoo (backup)"
    missing = [s for s in symbols if s not in out]
    if missing:
        try:
            with tickctx.timed("quotes_yahoo"):
                got = _yahoo_quotes(missing)
        except Exception as e:
            print("yahoo quote error:", type(e).__name__)
            got = {}
        out.update({k: v for k, v in got.items() if v and v > 0})
        if src == "alpaca" and got:
            src = "alpaca+yahoo"
    return out, src


def option_chain(under: str, exp_from, exp_to, spot: float, kind: str = "C") -> dict:
    """Listed option contracts with bid and ask (see `_option_chain`); its time and pages go in the run log."""
    with tickctx.timed("option_chain"):
        return _option_chain(under, exp_from, exp_to, spot, kind)


def _option_chain(under: str, exp_from, exp_to, spot: float, kind: str = "C") -> dict:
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
            if tickctx.left() < 30:   # the tick is running low on time: the model prices what's missing
                break
            params = {"feed": os.environ.get("ALPACA_OPTIONS_FEED", "indicative"), "type": "call" if kind == "C" else "put",
                      "expiration_date_gte": exp_from.isoformat(), "expiration_date_lte": exp_to.isoformat(),
                      "strike_price_gte": round(spot * 0.5, 2), "strike_price_lte": round(spot * 2.0, 2), "limit": 1000,
                      **({"page_token": token} if token else {})}
            r = _alpaca_get(f"https://data.alpaca.markets/v1beta1/options/snapshots/{under}", hdr, params)
            tickctx.count("option_chain_pages")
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


def _timeout(seconds: float) -> float:
    """A request timeout that never runs past the tick's time budget (arena.tickctx; unlimited outside a tick)."""
    return max(2.0, tickctx.cap(seconds))


ALPACA_RETRY_STATUS = {429, 500, 502, 503, 504}
ALPACA_RETRY_RESERVE_S = 45   # a retry only when this much of the tick's budget is left (Yahoo still gets its turn)


def _alpaca_get(url: str, hdr: dict, params: dict, seconds: float = 20):
    """One Alpaca market-data GET (read-only, through safe_get) that raises on failure. A timeout, a dropped
    connection, a 429 or a 5xx is asked again once after 1 s while the tick has ALPACA_RETRY_RESERVE_S seconds left
    (architecture review, Dec 24); after that the caller falls back to Yahoo or the model price."""
    import time

    import requests

    for attempt in (1, 2):
        retry = attempt == 1 and tickctx.left() > ALPACA_RETRY_RESERVE_S
        try:
            r = safe_get(url, headers=hdr, params=params, timeout=_timeout(seconds))
        except (requests.Timeout, requests.ConnectionError):
            if not retry:
                raise
        else:
            if getattr(r, "status_code", 200) not in ALPACA_RETRY_STATUS or not retry:
                r.raise_for_status()
                return r
        time.sleep(1)
    raise RuntimeError("unreachable")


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
        r = _alpaca_get("https://data.alpaca.markets/v2/stocks/snapshots", hdr,
                        {"symbols": ",".join(stocks), "feed": os.environ.get("ALPACA_FEED", "iex")})
        for s, snap in r.json().items():
            q, t = snap.get("latestQuote") or {}, snap.get("latestTrade") or {}
            bid, ask = q.get("bp") or 0, q.get("ap") or 0
            mid = (bid + ask) / 2 if bid and ask and ask >= bid and (ask - bid) / ask < 0.02 else 0
            out[s] = float(mid or _fresh_trade_price(t) or 0)
    if crypto:
        r = _alpaca_get("https://data.alpaca.markets/v1beta3/crypto/us/snapshots", hdr, {"symbols": ",".join(crypto)})
        for s, snap in r.json().get("snapshots", {}).items():
            t = snap.get("latestTrade") or {}
            out[s.replace("/USD", "-USD")] = float(_fresh_trade_price(t) or 0)
    return {k: v for k, v in out.items() if v > 0}


def _yahoo_quotes(symbols) -> dict:
    import yfinance as yf

    data = yf.download(symbols, period="1d", interval="1m", prepost=True, progress=False,
                       auto_adjust=False, threads=True, timeout=_timeout(10))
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
