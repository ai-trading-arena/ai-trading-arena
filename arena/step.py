"""One trading step shared by the live tick and the backtest (architecture review finding 1, Dec 21).

Before this, `live.tick` and `backtest.Sim.run` each sequenced the same steps, and they drifted (the stale-option
bug of Dec 21). Both now call these two functions, in this order:

  guard(...)   mark to market, trailing stops (money parked if the recipe says so), margin calls
  decide(...)  goal lock-in, stay-out-after-stop exits, option roll freeze, then rebalance to the targets
"""
from __future__ import annotations

from .broker import Account
from .strategies import apply_exits, apply_lock_in, park_proceeds


def guard(acct: Account, marks: dict, px: dict, when: str, meta: dict, p: dict, margin_px: dict | None = None) -> None:
    """Every update: value the account at `marks`, run stops at tradable prices `px`, then enforce margin."""
    acct.mark(marks, when)
    stops = acct.check_stops(px, p.get("trailing_stop", 1.0), when, meta, p.get("stop_basis", "trailing"),
                             skip=(p["park_in"],) if p.get("park_in") else ())
    park_proceeds(acct, stops, p, px, when, meta)
    acct.enforce_margin(margin_px if margin_px is not None else px, when, meta)


def decide(acct: Account, tgt: dict, px: dict, marks: dict, when: str, day: str, p: dict, goal: float | None,
           meta: dict, band: float) -> dict:
    """The day's decision: returns the final targets it traded toward."""
    from .backtest import after_tax_value
    locked = apply_lock_in(tgt, after_tax_value(acct)[0], goal, p, acct.equity())
    acct.s["locked_in"] = locked is not tgt
    tgt = apply_exits(locked, acct.s, p, day)
    if "_roll" in tgt:
        from .options import freeze_held_options
        tgt = freeze_held_options(tgt, acct, marks)
    acct.rebalance(tgt, px, when, band, meta)
    return tgt
