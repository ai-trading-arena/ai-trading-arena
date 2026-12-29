"""Crystal Ball: a simulated prediction-market account and its bold-play strategy.

Event contracts are Yes/No questions ("Will Chicago's high be above 40F on Friday?").
A contract costs its price (1 to 99 cents) and pays $1 if its side wins, $0 if not.
Nothing here talks to a broker: quotes and results come from public market data, and
every fill, fee and settlement is computed in this ledger.

Costs follow Kalshi's published taker fee, rounded up to the cent per order:
    fee = ceil(rate * contracts * price * (1 - price))
plus a small slippage allowance. Gains are taxed as short-term income (conservative).
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime
from functools import lru_cache

from . import config, taxes


def rules() -> dict:
    return json.loads((config.CONFIG_DIR / "prediction_markets.json").read_text())


def _kalshi(key: str, default: float) -> float:
    """Pinned in config/arena.json fees (rules v5 with the rival arenas, Dec 28)."""
    from . import config
    return float(config.arena()["fees"].get(key, default))


def fee(contracts: float, price: float, rate: float | None = None) -> float:
    rate = _kalshi("kalshi_fee_rate", 0.07) if rate is None else rate
    return math.ceil(rate * contracts * price * (1 - price) * 100 - 1e-9) / 100


def kid_friendly(m: dict, r: dict | None = None) -> bool:
    r = r or rules()
    if r["allowed_categories"] != "all" and m.get("category") not in r["allowed_categories"]:
        return False
    text = f"{m.get('title', '')} {m.get('subtitle', '')}".lower()
    return not _blocked_re(tuple(r["blocked_title_words"])).search(text)


@lru_cache(maxsize=8)
def _blocked_re(words: tuple) -> re.Pattern:
    """One pattern for every blocked word (the backtest checks each market every day, so this is compiled once).
    Whole words (plus plurals and past tense), so "war" blocks "wars" but not "warm" or "warning"."""
    if not words:
        return re.compile(r"(?!)")
    return re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")(?:s|es|ed|d)?\b")


class EventAccount:
    def __init__(self, cash: float | None = None, state: dict | None = None):
        from .broker import upgrade
        self.s = upgrade(state) if state else {"schema": 1, "kind": "event", "cash": float(cash), "start_cash": float(cash),
                                               "positions": {}, "trades": [], "realized": [],
                                               "costs": {"exchange_fees": 0.0, "slippage": 0.0}, "last_prices": {}, "busted": False}

    # -- valuation
    @property
    def cash(self) -> float:
        return self.s["cash"]

    def value_of(self, t: str, pos: dict) -> float:
        px = self.s["last_prices"].get(t, pos["cost"] / pos["qty"])
        return pos["qty"] * px

    def equity(self) -> float:
        return self.cash + sum(self.value_of(t, p) for t, p in self.s["positions"].items())

    def gain(self) -> float:
        realized = sum(r["gain"] for r in self.s["realized"])
        unreal = sum(self.value_of(t, p) - p["cost"] for t, p in self.s["positions"].items())
        return realized + unreal

    def after_tax(self) -> tuple[float, dict]:
        t = taxes.estimate(self.gain(), 0.0)
        return self.equity() - t["total"], t

    def mark(self, prices: dict) -> None:
        for t in self.s["positions"]:
            if t in prices:
                self.s["last_prices"][t] = prices[t]

    # -- trading
    def buy(self, m: dict, side: str, stake: float, when: str, slip: float | None = None) -> dict | None:
        slip = _kalshi("kalshi_slippage_per_contract", 0.01) if slip is None else slip
        price = min(0.99, (m["yes_ask"] if side == "yes" else 1 - m["yes_bid"]) + slip)
        qty = math.floor(stake / price)
        f = fee(qty, price)
        while qty > 0 and qty * price + f > self.cash:
            qty -= 1
            f = fee(qty, price)
        if qty <= 0:
            return None
        key = f"{m['ticker']}:{side}"
        cost = qty * price + f
        self.s["cash"] -= cost
        pos = self.s["positions"].setdefault(key, {"qty": 0, "cost": 0.0, "title": m.get("title", ""),
                                                   "side": side, "close_time": m.get("close_time")})
        pos["qty"] += qty
        pos["cost"] += cost
        self.s["last_prices"][key] = price - slip
        self.s["costs"]["exchange_fees"] += f
        self.s["costs"]["slippage"] += qty * slip
        tr = {"time": when, "side": "buy", "sym": key, "qty": qty, "price": round(price, 4), "fees": f,
              "reason": "bold play", "title": m.get("title", "")}
        self.s["trades"].append(tr)
        return tr

    def settle(self, key: str, won: bool, when: str) -> dict:
        pos = self.s["positions"].pop(key)
        payout = pos["qty"] * (1.0 if won else 0.0)
        self.s["cash"] += payout
        self.s["last_prices"].pop(key, None)
        g = payout - pos["cost"]
        self.s["realized"].append({"sym": key, "gain": round(g, 2), "term": "ST", "date": when[:10]})
        tr = {"time": when, "side": "settle", "sym": key, "qty": pos["qty"], "price": 1.0 if won else 0.0, "fees": 0.0,
              "gain": round(g, 2), "reason": "settled: won" if won else "settled: lost", "title": pos["title"]}
        self.s["trades"].append(tr)
        if self.equity() < 1:
            self.s["busted"] = True
        return tr

    def to_dict(self) -> dict:
        return self.s


def pretax_target(goal: float, start: float) -> float:
    """Equity needed so that value after tax reaches the goal (taxes climb through the brackets)."""
    lo, hi = goal, goal * 3
    for _ in range(40):
        mid = (lo + hi) / 2
        if mid - taxes.estimate(mid - start, 0.0)["total"] >= goal:
            hi = mid
        else:
            lo = mid
    return hi


# Why a market was passed over, in the order the checks run (the scan record on the Crystal Ball page, Dec 22).
# Recording reasons never changes which markets pass: candidates() keeps exactly the markets with no reason.
SKIP_REASONS = ("off_limits", "no_quote", "too_soon", "too_late", "lopsided", "wide_spread", "thin")
DECIDE_REASONS = ("held", "same_game", "full", "covered", "no_cash", "too_small")
EXAMPLES_PER_REASON = 5


# A segment that is a date plus team or event letters ("26DEC21NEKC", "26DEC22DELMOH") names one game across all of
# its series (the winner, the spread and the total of one game are KXNFLGAME-26DEC21NEKC-KC, KXNFLSPREAD-26DEC21NEKC-KC10, ...).
_GAME_SEGMENT = re.compile(r"\d{2}[A-Z]{3}\d{2}(?:\d{4})?[A-Z]{4,}\d*")


def event_key(ticker: str) -> str:
    """The underlying game or event of a market (research 13): markets with the same key rise and fall together.

    Kalshi tickers are SERIES-EVENT-MARKET. A game's event segment (date plus teams) is shared by every series about
    that game, so it alone is the key. Other segments are just a date or a code ("26OCT18" for a city's temperature
    brackets), so the series stays in the key and Kalshi's own event (SERIES-EVENT) is the group."""
    t = ticker.split(":")[0]
    parts = t.split("-")
    if len(parts) < 2:
        return t
    if _GAME_SEGMENT.fullmatch(parts[1]):
        return parts[1]
    return f"{parts[0]}-{parts[1]}"


def in_band(mid: float, st: dict) -> bool:
    """The market's odds fit the price band. With side "cheaper" (today) the band is read on YES's price, as always; with
    "in_band" (Crystal Ball experiments, scripts/crystal_experiments.py, off unless set) either side's price may sit in the band, and that side is bought,
    so a favorites band such as 0.65 to 0.85 finds both YES and NO favorites."""
    lo, hi = st["price_low"], st["price_high"]
    if st.get("side", "cheaper") == "in_band":
        return lo <= mid <= hi or lo <= 1 - mid <= hi
    return lo <= mid <= hi


def pick_side(m: dict, st: dict) -> str:
    """Which side to buy. "cheaper" (default, today): the cheaper side, the biggest payoff per dollar. "in_band": the side
    whose price sits in the band (for a favorites band, the favorite); when both sides do, the cheaper one."""
    mid = m["mid"] if "mid" in m else (m["yes_bid"] + m["yes_ask"]) / 2
    cheaper = "yes" if mid <= 0.5 else "no"
    if st.get("side", "cheaper") != "in_band":
        return cheaper
    lo, hi = st["price_low"], st["price_high"]
    yes_in, no_in = lo <= mid <= hi, lo <= 1 - mid <= hi
    if yes_in and no_in:
        return cheaper
    return "yes" if yes_in else "no"


def skip_reason(m: dict, now: datetime, r: dict) -> str | None:
    """The first rule a market fails, or None when it is a candidate."""
    st = r["strategy"]
    if not kid_friendly(m, r):
        return "off_limits"
    if m.get("yes_bid") is None or m.get("yes_ask") is None:
        return "no_quote"
    hours = (m["close_dt"] - now).total_seconds() / 3600
    if hours < st["min_hours_to_close"]:
        return "too_soon"
    if hours > st["max_days_to_close"] * 24:
        return "too_late"
    mid = (m["yes_bid"] + m["yes_ask"]) / 2
    if not in_band(mid, st):
        return "lopsided"
    if m["yes_ask"] - m["yes_bid"] > st["max_spread"]:
        return "wide_spread"
    if (m.get("volume_24h") or 0) < st["min_volume_24h"]:
        return "thin"
    return None


def _note(tally: dict | None, reason: str, m: dict | None = None, n: int = 1) -> None:
    """Count a skipped market; keep a few public question titles as examples, never for off-limits topics."""
    if tally is None:
        return
    tally.setdefault("skipped", {})[reason] = tally.get("skipped", {}).get(reason, 0) + n
    if m is not None and reason != "off_limits":
        ex = tally.setdefault("examples", {}).setdefault(reason, [])
        title = str(m.get("title") or "").replace("**", "").strip()[:90]
        if title and title not in ex and len(ex) < EXAMPLES_PER_REASON:
            ex.append(title)


def candidates(markets: list[dict], now: datetime, r: dict, tally: dict | None = None) -> list[dict]:
    """Markets that pass every rule, most liquid first. With tally, also counts why the others were skipped."""
    out = []
    for m in markets:
        why = skip_reason(m, now, r)
        if why:
            _note(tally, why, m)
            continue
        out.append({**m, "mid": (m["yes_bid"] + m["yes_ask"]) / 2})
    if tally is not None:
        tally["looked"] = tally.get("looked", 0) + len(markets)
        tally["fits"] = tally.get("fits", 0) + len(out)
    # Most liquid first: that is where a big stake is most realistic.
    return sorted(out, key=lambda m: -(m.get("volume_24h") or 0))


def decide(acct: EventAccount, markets: list[dict], now: datetime, goal: float, when: str, r: dict | None = None,
           tally: dict | None = None) -> list[dict]:
    """Bold play: stake so that winning gets as close to the goal as possible, spread over the most liquid
    near-coin-flip markets, each capped by a share of its daily volume, one bet per game or event and at most
    max_share_per_event of the account on one game (research 13). Once the goal is reached it banks it and bets only the extra (or, with stop_at_goal, stops betting).
    With tally (a dict), it also records how many markets it looked at and why each one was not bought."""
    r = r or rules()
    st = r["strategy"]
    if acct.s["busted"]:
        return []
    fixed = st.get("sizing", "bold") == "fixed"
    after_tax = acct.after_tax()[0]
    if st.get("bank_above") and after_tax > st["bank_above"]:
        # Lead protection (Crystal Ball experiments, scripts/crystal_experiments.py, off unless set): while the account is worth more than this after
        # tax, no new bets; open bets ride to settlement. Separate from the goal.
        if tally is not None and candidates(markets, now, r, tally):
            _note(tally, "covered", None, tally["fits"])
        return []
    target = pretax_target(goal, acct.s["start_cash"])
    banked = after_tax >= goal
    if banked and st.get("stop_at_goal"):
        # Stop at the goal (owner, Dec 29, Season 1 goal $200,000): once there after tax, no new bets at all;
        # open bets ride to settlement.
        if tally is not None and candidates(markets, now, r, tally):
            _note(tally, "covered", None, tally["fits"])
        return []
    if banked:
        # Goal reached: the goal stays safe in cash; only the extra above it is bet, aiming to double that extra.
        spare = acct.equity() - target
        if spare < st["min_stake"]:
            if tally is not None and candidates(markets, now, r, tally):
                _note(tally, "covered", None, tally["fits"])
            return []
        need = spare
        budget = min(acct.cash, spare)
    else:
        need = target - acct.equity()
        budget = acct.cash
    if fixed:
        need = math.inf     # fixed stakes don't aim at the goal; they only stop when the goal is banked (above)
    held = {k.split(":")[0] for k in acct.s["positions"]}
    # One game is one bet (research 13): open bets and money already riding on each game or event.
    per_event, event_share = st.get("max_bets_per_event"), st.get("max_share_per_event")
    ev_bets: dict[str, int] = {}
    ev_cost: dict[str, float] = {}
    for k, p in acct.s["positions"].items():
        e = event_key(k)
        ev_bets[e] = ev_bets.get(e, 0) + 1
        ev_cost[e] = ev_cost.get(e, 0.0) + p["cost"]
    equity = acct.equity()
    if st.get("max_open_share"):
        # Research 16 knob (off unless set): the money riding on all open bets together stays under this share of
        # the account, so one bad weekend of games can't take half of it (practice, Dec 26 to 28).
        budget = min(budget, st["max_open_share"] * equity - sum(p["cost"] for p in acct.s["positions"].values()))
    fills = []
    cands = candidates(markets, now, r, tally)
    for i, m in enumerate(cands):
        if len(acct.s["positions"]) >= st["max_positions"] or need <= 0 or budget < st["min_stake"]:
            why = "full" if len(acct.s["positions"]) >= st["max_positions"] else "covered" if need <= 0 else "no_cash"
            _note(tally, why, m, len(cands) - i)
            break
        if m["ticker"] in held:
            _note(tally, "held", m)
            continue
        e = event_key(m["ticker"])
        if per_event and ev_bets.get(e, 0) >= per_event:
            _note(tally, "same_game", m)
            continue
        side = pick_side(m, st)    # default: the cheaper side, biggest payoff per dollar
        price = m["yes_ask"] if side == "yes" else 1 - m["yes_bid"]
        cap = st["max_share_of_volume"] * (m.get("volume_24h") or 0) * price
        if fixed:
            # Fixed sizing (Crystal Ball experiments, scripts/crystal_experiments.py, off unless set): a set share of the account's value per bet.
            stake = min(budget, cap, st["stake_frac"] * equity)
        else:
            stake = min(budget, cap, need * price / (1 - price))
        if event_share:
            stake = min(stake, event_share * equity - ev_cost.get(e, 0.0))
        if stake < st["min_stake"]:
            _note(tally, "too_small", m)
            continue
        tr = acct.buy(m, side, stake, when, st["slippage"])
        if tr:
            fills.append(tr)
            need -= tr["qty"] * (1 - tr["price"])
            budget -= tr["qty"] * tr["price"] + tr["fees"]
            held.add(m["ticker"])
            ev_bets[e] = ev_bets.get(e, 0) + 1
            ev_cost[e] = ev_cost.get(e, 0.0) + tr["qty"] * tr["price"] + tr["fees"]
        else:
            _note(tally, "no_cash", m)
    if tally is not None:
        tally["bought"] = tally.get("bought", 0) + len(fills)
    return fills
