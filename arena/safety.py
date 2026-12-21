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

import sys
from urllib.parse import urlparse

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


def check_url(url: str) -> str:
    u = urlparse(url)
    host = u.netloc.lower()
    if host in FORBIDDEN_HOSTS or any(p in u.path.lower() for p in FORBIDDEN_PATH_PARTS):
        raise SafetyViolation(f"refusing a call to a trading endpoint: {url}")
    if host not in ALLOWED_HOSTS:
        raise SafetyViolation(f"host not on the market-data allowlist: {host}")
    return url


def check_no_trading_modules() -> None:
    loaded = [m for m in sys.modules if any(m == f or m.startswith(f + ".") for f in FORBIDDEN_MODULES)]
    if loaded:
        raise SafetyViolation(f"brokerage trading SDK loaded: {loaded}")


check_no_trading_modules()
