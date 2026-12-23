"""Simulation-only guarantees.

This project must never place a real order or move real money. It enforces
that three ways:
  1. The only network calls are reads from market-data hosts on this allowlist.
     Brokerage trading endpoints are on a denylist and refused even if added.
  2. No brokerage trading SDK may be imported (checked by tests/test_safety.py
     on every push, and at import time below).
  3. All "orders" are rows in a local ledger produced by arena/broker.py, which
     has no network code at all.
"""
from __future__ import annotations

import re
import sys
from urllib.parse import urljoin, urlparse

ALLOWED_HOSTS = {
    "data.alpaca.markets",          # market data only (quotes, bars)
    "query1.finance.yahoo.com",     # Yahoo quotes/history via yfinance
    "query2.finance.yahoo.com",
    "fc.yahoo.com",
    "guce.yahoo.com",
    "www.sec.gov",                  # public insider filings (SEC Form 4 data sets), read-only
    "api.elections.kalshi.com",     # Kalshi public market data and settled results (history), read-only;
                                    # its /portfolio (orders, balances) paths are refused below
    "www.federalreserve.gov",       # Fed meeting calendar (public page), read-only
    "www.bls.gov",                  # inflation report (CPI) release schedule (public page), read-only
}

# Hosts and paths that can place orders or move money at real or paper brokers.
FORBIDDEN_HOSTS = {
    "api.alpaca.markets", "paper-api.alpaca.markets", "broker-api.alpaca.markets",
    "api.tradier.com", "sandbox.tradier.com", "api.robinhood.com", "api.schwabapi.com",
    "api.tdameritrade.com", "api.etrade.com", "api.tastyworks.com", "api.tastytrade.com",
    "api.coinbase.com", "api.exchange.coinbase.com", "api.kraken.com", "api.binance.com",
    "api.binance.us", "api.gemini.com", "localhost:7497", "localhost:4001",
}
FORBIDDEN_PATH_PARTS = ("/orders", "/positions", "/transfers", "/ach_relationships", "/account/", "/portfolio")

FORBIDDEN_MODULES = (
    "alpaca_trade_api", "alpaca.trading", "alpaca.broker", "ib_insync", "ibapi", "robin_stocks",
    "schwab", "tda", "pyetrade", "tastytrade", "ccxt", "coinbase", "krakenex", "binance",
)


class SafetyViolation(RuntimeError):
    pass


def check_url(url: str, rival_hosts: frozenset = frozenset()) -> str:
    """`rival_hosts`: exact rival scoreboard hosts from config/rivals.json, read-only. Only GitHub Pages sites
    (<name>.github.io) qualify; they can't take orders, and a redirect to any other host is still refused."""
    u = urlparse(url)
    host = u.netloc.lower()
    if host in FORBIDDEN_HOSTS or any(p in u.path.lower() for p in FORBIDDEN_PATH_PARTS):
        raise SafetyViolation(f"refusing a call to a trading endpoint: {url}")
    if u.scheme != "https":
        raise SafetyViolation(f"only https is allowed (keys and contact details must never travel in clear text): {u.scheme}")
    if host in rival_hosts and RIVAL_HOST.fullmatch(host):
        return url
    if host not in ALLOWED_HOSTS:
        raise SafetyViolation(f"host not on the market-data allowlist: {host}")
    return url


RIVAL_HOST = re.compile(r"[a-z0-9][a-z0-9-]{0,38}\.github\.io")
MAX_REDIRECTS = 3
# Headers that must never follow a redirect to a different host: Alpaca market-data keys, and the
# User-Agent (it can carry the data contact the SEC and BLS ask for).
_PRIVATE_HEADERS = ("APCA-API-KEY-ID", "APCA-API-SECRET-KEY", "Authorization", "Cookie")
_GENERIC_UA = "ai-trading-arena/1.0"


def safe_get(url: str, session=None, rival_hosts: frozenset = frozenset(), **kwargs):
    """requests GET that checks every URL, the first and each redirect, against the allowlist above.

    requests follows redirects on its own and carries custom headers along, so a redirect could take
    an API key or contact to a host nobody checked. Here redirects are followed by hand, at most
    MAX_REDIRECTS hops, each one through check_url; when a hop changes host, the key headers are
    dropped and the User-Agent is replaced with a generic one. Pass `session` to reuse a
    requests.Session (its headers count too). Other keyword arguments go to requests as given;
    query params are sent with the first request only (a Location already carries its own query).
    """
    import requests

    getter = session.get if session is not None else requests.get
    kwargs.pop("allow_redirects", None)
    first_host = urlparse(check_url(url, rival_hosts)).netloc.lower()
    headers = dict(kwargs.pop("headers", None) or {})
    for hop in range(MAX_REDIRECTS + 1):
        r = getter(url, headers=headers, allow_redirects=False, **kwargs)
        loc = r.headers.get("Location") if 300 <= r.status_code < 400 else None
        if not loc:
            return r
        r.close()
        if hop == MAX_REDIRECTS:
            raise SafetyViolation(f"too many redirects (more than {MAX_REDIRECTS}) from {urlparse(url).netloc}")
        url = check_url(urljoin(url, loc), rival_hosts)
        kwargs.pop("params", None)
        if urlparse(url).netloc.lower() != first_host:
            lower = {h.lower() for h in _PRIVATE_HEADERS}
            headers = {k: v for k, v in headers.items() if k.lower() not in lower and k.lower() != "user-agent"}
            for h in _PRIVATE_HEADERS:
                headers[h] = None          # None also removes a header a Session would add
            headers["User-Agent"] = _GENERIC_UA
    raise SafetyViolation("redirect loop")  # unreachable


def check_no_trading_modules() -> None:
    loaded = [m for m in sys.modules if any(m == f or m.startswith(f + ".") for f in FORBIDDEN_MODULES)]
    if loaded:
        raise SafetyViolation(f"brokerage trading SDK loaded: {loaded}")


check_no_trading_modules()
