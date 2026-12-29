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
from datetime import date, datetime, time, timedelta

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


# ---------------------------------------------------------------- helpers shared by the backtest and the live tick
def price_options(syms, under: dict, vol20: dict, today: date) -> dict:
    """Model mid prices for option symbols from underlying prices and an implied-vol estimate.
    Callers often pass a set: the result is built in sorted order so prices (and the saved last_prices) never
    depend on Python's per-run set ordering."""
    out = {}
    for s in sorted(set(syms)):
        u, exp, kind, K = parse(s)
        S = under.get(u)
        if not S:
            continue
        sigma = implied_vol(vol20.get(u) or 0.5, None)
        out[s] = max(0.01, model_quote(s, S, today, sigma)[1])
    return out


SETTLE_FROM = time(9, 30)   # live: on expiry day, settle only once the regular session has opened


def _intrinsic(sym: str, under: dict) -> float:
    u, _, kind, K = parse(sym)
    S = under.get(u) or 0.0
    return max(0.0, S - K) if kind == "C" else max(0.0, K - S)


def real_quote_marks(keys, chain: dict, last_real: dict, under: dict, today: date) -> tuple[dict, dict, dict]:
    """Live option prices under the Season 1 rules (owner accepted Dec 28): real listed quotes only, never the model.
    Returns (marks, tradable, labels) and updates `last_real` in place ({sym: {"mid", "bid", "ask", "day"}}).
    A contract with a sane two-sided quote now is marked at its mid and can trade (at the ask to buy, the bid to
    sell: see Account.trade). A held contract without one keeps its last real quote for up to CARRY_DAYS trading days,
    then its intrinsic value; it can't trade until a quote returns. A contract never quoted can't trade."""
    from . import calendar as cal
    real = {k: round(v, 4) for k, v in market_prices(chain, keys).items()}
    for k, mid in real.items():
        last_real[k] = {"mid": round(mid, 4), "bid": chain[k][0], "ask": chain[k][1], "day": today.isoformat()}
    marks, labels = {}, {}
    for k in sorted(set(keys)):
        if k in real:
            marks[k], labels[k] = real[k], "market"
            continue
        lr = last_real.get(k)
        if lr:
            d, n = date.fromisoformat(lr["day"]), 0
            while d < today:
                d += timedelta(days=1)
                n += cal.is_trading_day(d)
            if n <= CARRY_DAYS:
                marks[k], labels[k] = float(lr["mid"]), "last quote"
                continue
        marks[k], labels[k] = _intrinsic(k, under), "intrinsic"
    for k in [k for k in last_real if k not in set(keys)]:
        last_real.pop(k)   # only what it holds or wants
    return marks, dict(real), labels


def settle_expired(acct, under: dict, today: date, when: str, now: datetime | None = None) -> list:
    """Expire held options on or after their expiry date at intrinsic value.

    The backtest passes no `now` and settles at the open of the expiry day. The live tick passes its ET clock time:
    it runs overnight too, and an option must not be cashed out at 00:11 on expiry day from after-hours prices, so
    on the expiry day itself it settles only from 9:30 AM ET on. After the expiry day it always settles."""
    done = []
    for s in [x for x in acct.positions() if is_option(x)]:
        u, exp, kind, K = parse(s)
        due = today > exp or (today == exp and (now is None or now.time() >= SETTLE_FROM))
        if due and under.get(u):
            S = under[u]
            intrinsic = max(0.0, S - K) if kind == "C" else max(0.0, K - S)
            f = acct.expire(s, intrinsic, when)
            if f:
                done.append(f)
    return done


def align_with_held(targets: dict, acct, prices: dict, today: date, o: dict) -> dict:
    """Make the strategy's option choice fit THIS account. The strategy's history picks an option at each roll; an
    account that starts between rolls must not buy that old pick (its strike was set from an old price). So, between
    rolls: an account already holding an option keeps it (freeze_held_options then leaves it alone), and an account
    holding none buys a fresh one on the same underlying at today's price, as on a roll day."""
    if targets.get("_roll", True):
        return targets
    picks = [k for k in targets if is_option(k)]
    if not picks:
        return targets
    held = [k for k in acct.positions() if is_option(k)]
    out = {k: v for k, v in targets.items() if not is_option(k)}
    if held:
        for k in held:
            out[k] = 0.0   # weight is set to its current value by freeze_held_options
        return out
    for k in picks:
        u, _, kind, _ = parse(k)
        S = prices.get(u)
        if not S:
            return targets
        fresh = make_symbol(u, expiry_on_or_after(today + timedelta(days=o.get("dte", 45))), kind,
                            round_strike(S * (1 + o.get("otm", 0.1)), S))
        out[fresh] = targets[k]
    out["_roll"] = True
    return out


def freeze_held_options(targets: dict, acct, prices: dict) -> dict:
    """Between rolls, leave option positions alone: no topping up decaying options, no trimming winners.
    One exception happens later, in the broker: when a winning option plus the rest of the book use more than 98%
    of equity in margin, Account.rebalance scales the whole mix back, option included, which banks part of the win.
    Moonshot keeps that on purpose: a Dec 23 backtest that left the option untouched found the same $1M episodes
    but about twice as many wiped-out windows (research/02-moonshot-bold-sizing.md)."""
    roll = targets.pop("_roll", True)
    if roll:
        return targets
    eq = acct.equity(prices)
    mv = acct.market_value(prices)
    for s in list(targets):
        if is_option(s) and s in mv and eq > 0:
            targets[s] = mv[s] / eq
    return targets


# ---------------------------------------------------------------- League recipe options (owner decision, Dec 24)
# A recipe's "option_legs" list, one entry per option bet, for example "10% in calls on Nvidia, 20% above today's
# price, about 2 months out, rolled when they expire":
#   {"under": "NVDA", "kind": "call", "otm": 0.20, "months": 2, "weight": 0.10, "roll": "expiry"}
# kind "call" (strike = price x (1 + otm)) or "put" (strike = price x (1 - otm)); otm below 0 is in the money.
# roll "expiry" holds each contract until it expires (settled at its value, or worthless), then buys a fresh one at
# the next decision; a number N sells it N days before expiry and buys the fresh one then (Moonshot rolls at 7).
# "side" is reserved for selling options later (Tier 2) and must be "buy" (the default) for now.
DAYS_PER_MONTH = 30.4


def leg_kind(leg: dict) -> str:
    return "P" if str(leg.get("kind", "call")).lower() == "put" else "C"


def leg_roll_days(leg: dict) -> int:
    r = leg.get("roll", "expiry")
    return 0 if r == "expiry" else int(r)


def leg_symbol(leg: dict, S: float, today: date) -> str:
    """The contract a leg buys today: strike from today's price, expiry the Friday on or after `months` from now."""
    kind, otm = leg_kind(leg), float(leg.get("otm", 0.0))
    strike = S * (1 + otm) if kind == "C" else S * (1 - otm)
    days = max(1, round(float(leg.get("months", 1)) * DAYS_PER_MONTH))
    return make_symbol(leg["under"], expiry_on_or_after(today + timedelta(days=days)), kind,
                       max(strike_step(S), round_strike(strike, S)))


def recipe_options(targets: dict, acct, prices: dict, today: date, legs: list) -> dict:
    """Turn a recipe's option legs into today's option targets for THIS account. Per leg (same underlying and
    call/put): a contract it holds that is not yet in its roll window is kept as it is ("_hold", sized to its current
    value by freeze_options, so a winner is not trimmed and a loser not topped up); otherwise it sells what it holds
    and buys a fresh contract worth `weight` of the account. Used by the backtest and the live tick alike."""
    out = dict(targets)
    held = sorted(k for k in acct.positions() if is_option(k))
    hold = []
    for leg in legs or []:
        u, kind = leg["under"], leg_kind(leg)
        mine = [k for k in held if parse(k)[0] == u and parse(k)[2] == kind]
        keep = [k for k in mine if (parse(k)[1] - today).days > leg_roll_days(leg)]
        for k in mine:
            out[k] = 0.0
        if keep:
            hold += keep
            continue
        S = prices.get(u)
        if not S:
            continue
        sym = leg_symbol(leg, S, today)
        out[sym] = out.get(sym, 0.0) + float(leg["weight"])
    if hold:
        out["_hold"] = hold
    return out


def freeze_options(targets: dict, acct, prices: dict) -> dict:
    """The "_hold" contracts keep their current share of the account (recipe_options)."""
    out = dict(targets)
    hold = out.pop("_hold", None) or []
    eq = acct.equity(prices)
    mv = acct.market_value(prices)
    for s in hold:
        if s in mv and eq > 0:
            out[s] = mv[s] / eq
    return out


# ---------------------------------------------------------------- real listed contracts (live tick only, Dec 21)
def occ(sym: str) -> str:
    """Our symbol to the standard OCC code Alpaca uses: NUGT 2027-01-22 C 122 -> NUGT270122C00122000."""
    u, exp, kind, k = parse(sym)
    return f"{u}{exp.strftime('%y%m%d')}{kind}{round(k * 1000):08d}"


def from_occ(code: str) -> str:
    import re
    m = re.fullmatch(r"([A-Z.]+)(\d{6})([CP])(\d{8})", code)
    if not m:
        raise ValueError(code)
    u, d, kind, k = m.groups()
    return make_symbol(u, date(2000 + int(d[:2]), int(d[2:4]), int(d[4:])), kind, int(k) / 1000)


def snap_to_listed(targets: dict, chain: dict, held: set) -> dict:
    """Swap each new option pick (a model strike and Friday) for the nearest contract that really trades:
    same underlying and type, expiry within 10 days, closest strike. Held options and picks with no listed
    neighbour stay as they are (the model prices them)."""
    if not chain:
        return targets
    out = {}
    for k, w in targets.items():
        if not is_option(k) or k in held or k in chain:
            out[k] = w
            continue
        u, exp, kind, K = parse(k)
        best = None
        for c in chain:
            cu, cexp, ckind, cK = parse(c)
            if cu != u or ckind != kind or abs((cexp - exp).days) > 10:
                continue
            score = (abs(cK - K) / K, abs((cexp - exp).days))
            if best is None or score < best[0]:
                best = (score, c)
        out[best[1] if best and best[0][0] < 0.08 else k] = w
    return out


MAX_SPREAD = 0.5    # Season 1 rules with the rival arenas (Dec 28): a spread over 50% of the mid counts as no quote
CARRY_DAYS = 2      # a held contract without a live quote keeps its last real quote this many trading days


def market_prices(chain: dict, syms, max_spread: float = MAX_SPREAD) -> dict:
    """Mid of the real bid and ask, only where the quote is two-sided and the spread is at most 50% of the mid."""
    out = {}
    for s in syms:
        q = chain.get(s)
        if not q:
            continue
        bid, ask = q
        if bid and ask and ask >= bid > 0:
            mid = (bid + ask) / 2
            if (ask - bid) / mid <= max_spread:
                out[s] = mid
    return out
