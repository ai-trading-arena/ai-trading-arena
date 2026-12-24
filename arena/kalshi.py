"""Read-only Kalshi public market data for Crystal Ball (no account, no keys, no orders).

Every URL goes through arena.safety.check_url, which refuses Kalshi's /portfolio
(orders, balances) paths, so this module can only ever read prices and results.
Prices are normalized to dollars (0.01 to 0.99); Kalshi has sent both cents
(yes_bid: 56) and dollar strings (yes_bid_dollars: "0.5600"), so both are handled.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from . import tickctx
from .predict import rules
from .safety import check_url, safe_get


RETRY_STATUS = {429, 500, 502, 503, 504}   # rate limit, or a Kalshi server hiccup: worth asking again
# Largest response read (security scan L2, Dec 24). A full page of 1,000 markets or the whole series list is a few
# MB; anything past this is an error (ValueError, like unreadable JSON), so a broken or hostile answer can't fill
# the runner's memory. Every caller already copes with a failed request.
MAX_BYTES = 32 * 1024 * 1024


def _json(r):
    """The response body as JSON, read in pieces and refused past MAX_BYTES or once the tick's time is spent. A
    stand-in response without a body stream (tests) is read with .json()."""
    import json
    raw = getattr(r, "raw", None)
    if raw is None or not hasattr(raw, "read1"):
        return r.json()
    body = bytearray()
    while True:
        data = raw.read1(65536, decode_content=True)
        if not data:
            break
        body += data
        if len(body) > MAX_BYTES:
            raise ValueError(f"Kalshi response larger than {MAX_BYTES // (1024 * 1024)} MB")
        if tickctx.left() <= 0:
            raise TimeoutError("the update ran out of time reading a prediction-market response")
    return json.loads(bytes(body))


def _get(path: str, params: dict | None = None, tries: int = 3) -> dict:
    """GET one Kalshi public endpoint. A 429, a 5xx, a timeout or a dropped connection is retried with a short
    backoff (2 s, then 4 s) while the tick's time budget allows (arena.tickctx); a timeout or dropped connection
    only once, since a second one usually means Kalshi is down and the caller copes. Other errors raise at once."""
    import requests

    url = check_url(rules()["api_base"] + path)
    net_retries = 1
    for k in range(tries):
        if tickctx.left() < 3:   # the tick's time budget (arena.tickctx) is used up: stop asking, the caller copes
            raise TimeoutError("the update ran out of time for prediction-market requests")
        wait = 2 * (k + 1)
        last = k == tries - 1
        try:
            r = safe_get(url, params=params or {}, timeout=max(2.0, tickctx.cap(30)), stream=True,
                         headers={"Accept": "application/json"})
        except (requests.Timeout, requests.ConnectionError):
            if last or net_retries <= 0 or tickctx.left() < wait + 15:
                raise
            net_retries -= 1
            time.sleep(wait)
            continue
        try:
            if r.status_code in RETRY_STATUS:
                if last or tickctx.left() < wait + 3:
                    break
                time.sleep(wait)
                continue
            r.raise_for_status()
            body = _json(r)
        finally:
            if hasattr(r, "close"):
                r.close()   # streamed: hand the connection back whatever happened
        time.sleep(0.08)   # stay well under public rate limits
        return body
    r.raise_for_status()
    return {}


def _px(m: dict, name: str) -> float | None:
    if m.get(f"{name}_dollars") not in (None, ""):
        return float(m[f"{name}_dollars"])
    v = m.get(name)
    return None if v in (None, "") else float(v) / 100


def _count(m: dict, name: str) -> float | None:
    """Contract counts arrive as integers (volume) or fixed-point strings (volume_fp)."""
    for k in (name, f"{name}_fp"):
        if m.get(k) not in (None, ""):
            try:
                return float(m[k])
            except (TypeError, ValueError):
                pass
    return None


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def normalize(m: dict, category: str | None) -> dict:
    title = m.get("title") or ""
    sub = m.get("yes_sub_title") or m.get("subtitle") or ""
    return {"ticker": m["ticker"], "event_ticker": m.get("event_ticker"), "series": m.get("series_ticker"),
            "title": f"{title} ({sub})" if sub and sub not in title else title, "subtitle": sub,
            "category": category or m.get("category"), "yes_bid": _px(m, "yes_bid"), "yes_ask": _px(m, "yes_ask"),
            "volume_24h": _count(m, "volume_24h") or 0, "volume": _count(m, "volume"), "close_time": m.get("close_time"), "close_dt": _dt(m.get("close_time")),
            "status": m.get("status"), "result": (m.get("result") or "").lower() or None}


def series_in(categories: list[str]) -> dict[str, str]:
    """series ticker -> category, for the allowed (kid-friendly) categories."""
    out = {}
    tickctx.count("kalshi_series_fetches")   # a warm daily cache (arena.live._series_today) never gets here
    if categories == "all":   # every topic (the title filter still skips violence, crime and death)
        for s in _get("/series").get("series", []) or []:
            out[s["ticker"]] = s.get("category") or "Other"
        return out
    for cat in categories:
        for s in _get("/series", {"category": cat}).get("series", []) or []:
            if s.get("category", cat) == cat:
                out[s["ticker"]] = cat
    return out


def markets(series: dict[str, str], status: str = "open", limit_pages: int = 20, budget_s: float | None = None) -> list[dict]:
    """Markets for these series. budget_s caps the time spent (the live tick must finish in minutes);
    series are visited in a shuffled order so a time-capped scan still samples every category over the days."""
    import random
    out, t0 = [], time.time()
    items = list(series.items())
    random.shuffle(items)
    for st, cat in items:
        if budget_s and time.time() - t0 > budget_s:
            break
        cursor = None
        for _ in range(limit_pages):
            j = _get("/markets", {"series_ticker": st, "status": status, "limit": 1000, **({"cursor": cursor} if cursor else {})})
            tickctx.count("kalshi_scan_pages")
            out += [normalize({**m, "series_ticker": st}, cat) for m in j.get("markets", [])]
            cursor = j.get("cursor")
            if not cursor:
                break
    return out


def closing_soon(series: dict[str, str], min_hours: float, max_days: float, budget_s: float = 45,
                 limit_pages: int = 40) -> list[dict]:
    """Every open market closing in the bot's window, in one paged sweep (Dec 21 performance review: walking
    thousands of series one by one took the whole 2-minute budget on every tick). Combo (multi-leg) markets are
    left out; categories come from the series map. Raises on an API error so the caller can fall back."""
    now = time.time()
    params = {"status": "open", "limit": 1000, "mve_filter": "exclude",
              "min_close_ts": int(now + min_hours * 3600), "max_close_ts": int(now + max_days * 86400)}
    out, cursor = [], None
    for _ in range(limit_pages):
        if time.time() - now > budget_s:
            break
        j = _get("/markets", {**params, **({"cursor": cursor} if cursor else {})})
        tickctx.count("kalshi_sweep_pages")
        for m in j.get("markets", []):
            st = m.get("series_ticker") or m.get("event_ticker", "").split("-")[0]
            if st in series:
                out.append(normalize({**m, "series_ticker": st}, series[st]))
        cursor = j.get("cursor")
        if not cursor:
            break
    return out


def by_ticker(tickers: list[str]) -> dict[str, dict]:
    """Current quote and status for specific markets (for marking and settling held positions)."""
    out = {}
    for i in range(0, len(tickers), 100):
        j = _get("/markets", {"tickers": ",".join(tickers[i:i + 100]), "limit": 1000})
        for m in j.get("markets", []):
            out[m["ticker"]] = normalize(m, None)
    return out


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
