"""One trading step shared by the live tick and the backtest (architecture review finding 1, Dec 21).

Before this, `live.tick` and `backtest.Sim.run` each sequenced the same steps, and they drifted (the stale-option
bug of Dec 21). Both now call these two functions, in this order:

  guard(...)   mark to market, trailing stops (money parked if the recipe says so), margin calls
  decide(...)  goal lock-in, stay-out-after-stop exits, option roll freeze, season rules, then rebalance

Season rules (config/seasons/*.json "rules": allow_options, allow_crypto, allow_margin, max_gross) are enforced
here, the one place targets become trades for live and backtest alike (architecture review, Dec 21).
"""
from __future__ import annotations

from . import config
from .broker import Account
from .strategies import apply_bold_sizing, apply_exits, apply_lock_in, park_proceeds

NO_RULES: dict = {}   # default: nothing restricted (backtests run before a season was picked)


def apply_season_rules(tgt: dict, rules: dict | None) -> dict:
    """Targets a season allows: no options or crypto where the season bans them, and gross exposure (the sum of
    target weights, as a fraction of equity) at most max_gross, and at most 1.0 without margin.
    Money a rule removes stays in cash. Keys starting with "_" (like "_roll") are passed through untouched."""
    rules = rules or NO_RULES
    out = dict(tgt)
    if rules.get("allow_options") is False:
        out = {k: w for k, w in out.items() if k.startswith("_") or config.sym_info(k)["class"] != "option"}
    if rules.get("allow_crypto") is False:
        out = {k: w for k, w in out.items() if k.startswith("_") or config.sym_info(k)["class"] != "crypto"}
    caps = [c for c in (rules.get("max_gross"), 1.0 if rules.get("allow_margin") is False else None) if c is not None]
    if caps:
        cap = min(caps)
        gross = sum(w for k, w in out.items() if not k.startswith("_") and w > 0)
        if gross > cap + 1e-9:
            out = {k: (w if k.startswith("_") else w * cap / gross) for k, w in out.items()}
    return out


def guard(acct: Account, marks: dict, px: dict, when: str, meta: dict, p: dict, margin_px: dict | None = None) -> None:
    """Every update: value the account at `marks`, run stops at tradable prices `px`, then enforce margin."""
    acct.mark(marks, when)
    stops = acct.check_stops(px, p.get("trailing_stop", 1.0), when, meta, p.get("stop_basis", "trailing"),
                             skip=(p["park_in"],) if p.get("park_in") else ())
    park_proceeds(acct, stops, p, px, when, meta)
    acct.enforce_margin(margin_px if margin_px is not None else px, when, meta)


def intraday_stops(acct: Account, px: dict, lows: dict, park_px: dict, when: str, meta: dict, p: dict) -> list:
    """Research only (backtest --intraday-stops): after the open, sell anything whose day low crossed its stop,
    at the stop level, as a stop watched every 15 minutes would have. Parked money buys at `park_px`."""
    stops = acct.check_stops(px, p.get("trailing_stop", 1.0), when, meta, p.get("stop_basis", "trailing"),
                             skip=(p["park_in"],) if p.get("park_in") else (), lows=lows)
    park_proceeds(acct, stops, p, park_px, when, meta)
    return stops


def decide(acct: Account, tgt: dict, px: dict, marks: dict, when: str, day: str, p: dict, goal: float | None,
           meta: dict, band: float, rules: dict | None = None) -> dict:
    """The day's decision: returns the final targets it traded toward. `rules` is the season's rules dict
    (None means no restrictions)."""
    from .backtest import after_tax_value
    atv = after_tax_value(acct)[0]
    tgt = apply_bold_sizing(tgt, atv, goal, p)
    locked = apply_lock_in(tgt, atv, goal, p, acct.equity())
    acct.s["locked_in"] = locked is not tgt
    tgt = apply_exits(locked, acct.s, p, day)
    if "_roll" in tgt:
        from .options import freeze_held_options
        tgt = freeze_held_options(tgt, acct, marks)
    tgt = apply_season_rules(tgt, rules)
    acct.rebalance(tgt, px, when, band, meta)
    return tgt
