"""Listed equity options: pricing model for backtests, contract helpers.

Option positions live in the same Account as stocks. An option's symbol is
"UNDERLYING YYYY-MM-DD C STRIKE"; its quantity is stored in shares (contracts
x 100) and its price is the per-share premium, so market value = qty x price.

Backtests price options with Black-Scholes using an implied-vol estimate built
from the underlying's realized volatility, plus a bid/ask spread. Live trading
uses real option-chain bid/ask quotes (see arena/live.py).
"""
from __future__ import annotations

import math
from datetime import date, timedelta

RATE = 0.04


def is_option(sym: str) -> bool:
    return " " in sym


def make_symbol(under: str, expiry: date, kind: str, strike: float) -> str:
    return f"{under} {expiry.isoformat()} {kind} {strike:g}"


def parse(sym: str) -> tuple[str, date, str, float]:
    u, e, k, s = sym.split(" ")
    return u, date.fromisoformat(e), k, float(s)


def _ncdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs_price(S: float, K: float, T: float, sigma: float, kind: str = "C", r: float = RATE) -> float:
    if T <= 0 or sigma <= 0:
        return max(0.0, S - K) if kind == "C" else max(0.0, K - S)
    d1 = (math.log(S / K) + (r + sigma * sigma / 2) * T) / (sigma * math.sqrt(T))
    d2 = d1 - sigma * math.sqrt(T)
    if kind == "C":
        return S * _ncdf(d1) - K * math.exp(-r * T) * _ncdf(d2)
    return K * math.exp(-r * T) * _ncdf(-d2) - S * _ncdf(-d1)


def bs_delta(S: float, K: float, T: float, sigma: float, kind: str = "C", r: float = RATE) -> float:
    if T <= 0 or sigma <= 0:
        return (1.0 if S > K else 0.0) if kind == "C" else (-1.0 if S < K else 0.0)
    d1 = (math.log(S / K) + (r + sigma * sigma / 2) * T) / (sigma * math.sqrt(T))
    return _ncdf(d1) if kind == "C" else _ncdf(d1) - 1


def strike_step(S: float) -> float:
    return 0.5 if S < 25 else 1.0 if S < 200 else 5.0


def round_strike(x: float, S: float) -> float:
    st = strike_step(S)
    return round(round(x / st) * st, 2)


def expiry_on_or_after(d: date) -> date:
    """Weekly options expire Fridays."""
    return d + timedelta(days=(4 - d.weekday()) % 7)


def implied_vol(rv20: float, rv60: float | None, mult: float = 1.10) -> float:
    base = max(rv20 or 0.0, (rv60 or 0.0) * 0.9, 0.15)
    return base * mult


def model_quote(sym: str, S: float, today: date, sigma: float, spread_pct: float = 0.02,
                min_half_spread: float = 0.02) -> tuple[float, float, float]:
    """(bid, mid, ask) per share from the model."""
    u, exp, kind, K = parse(sym)
    T = max(0.0, (exp - today).days) / 365.0
    mid = bs_price(S, K, T, sigma, kind)
    half = max(min_half_spread, mid * spread_pct) if T > 0 else 0.0
    return max(0.0, mid - half), mid, mid + half
