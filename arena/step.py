"""One trading step shared by the live tick and the backtest (architecture review finding 1, Dec 21).

Before this, `live.tick` and `backtest.Sim.run` each sequenced the same steps, and they drifted (the stale-option
bug of Dec 21). Both now call these two functions, in this order:

  payouts(...) cash payouts (dividends) for shares held at the close before each ex-date (owner, Dec 23)
  guard(...)   mark to market, trailing stops (money parked if the recipe says so), margin calls
  decide(...)  goal lock-in, stay-out-after-stop exits, option roll freeze, season rules, then rebalance

Season rules (config/seasons/*.json "rules": allow_options, allow_crypto, allow_margin, allow_short, max_gross,
options_paid_in_cash) are enforced here, the one place targets become trades for live and backtest alike (architecture review, Dec 21).
"""
from __future__ import annotations

from . import config
from .broker import Account
from .strategies import apply_bold_sizing, apply_exits, apply_lock_in, park_proceeds

NO_RULES: dict = {}   # default: nothing restricted (backtests run before a season was picked)


def apply_season_rules(tgt: dict, rules: dict | None) -> dict:
    """Targets a season allows: no options or crypto where the season bans them, no shorts (negative weights) unless
    the season says allow_short (only The League, owner decision Dec 24), and gross exposure (the sum of the target
    weights' sizes, longs and shorts alike, as a fraction of equity) at most max_gross, and at most 1.0 without
    margin. Money a rule removes stays in cash. Keys starting with "_" (like "_roll") are passed through untouched."""
    rules = rules or NO_RULES
    out = dict(tgt)
    if rules.get("allow_options") is False:
        out = {k: w for k, w in out.items() if k.startswith("_") or config.sym_info(k)["class"] != "option"}
    if rules.get("allow_crypto") is False:
        out = {k: w for k, w in out.items() if k.startswith("_") or config.sym_info(k)["class"] != "crypto"}
    if rules.get("allow_short") is not True:
        out = {k: w for k, w in out.items() if k.startswith("_") or w >= 0}
    caps = [c for c in (rules.get("max_gross"), 1.0 if rules.get("allow_margin") is False else None) if c is not None]
    if caps:
        cap = min(caps)
        gross = sum(abs(w) for k, w in out.items() if not k.startswith("_"))
        if gross > cap + 1e-9:
            out = {k: (w if k.startswith("_") else w * cap / gross) for k, w in out.items()}
    return out


def payouts(acct: Account, divs: dict, today: str, when: str) -> list:
    """Credit cash payouts (owner approved Dec 23, P-20261223-4): `divs` is {(symbol, ex-date): dollars per share}.

    Called first thing in every update, before anything trades. It notes what the account holds at the start of
    `today` (that is what it held at the last close; options and crypto get no payouts), then pays each ex-date on or
    before today, once, for the shares held at the start of that ex-date's first update: shares x amount in cash, a
    "DIVIDEND" ledger row and an ordinary-income tax record. The backtest passes each day's own ex-dates; the live
    tick passes the last two weeks', since a payout can reach the price files a day after its ex-date, and the
    record of paid (symbol, ex-date) pairs makes repeated updates pay it once. Shares bought with borrowed money get
    the payout too, as at a real broker. A short (League accounts) pays the same amount to the lender instead."""
    if not config.arena().get("payouts", {}).get("credit"):
        return []
    from datetime import date, timedelta
    held = acct.s.setdefault("held_at_open", {})
    if today not in held:
        held[today] = {k: round(q, 10) for k, q in acct.positions().items()
                       if config.sym_info(k)["class"] not in ("option", "crypto")}
    cut = (date.fromisoformat(today) - timedelta(days=14)).isoformat()
    for d in [d for d in held if d < cut]:
        del held[d]
    first = min(held)
    paid = acct.s.setdefault("payouts_paid", [])
    done = set(paid)
    out = []
    for (sym, ex), amt in sorted(divs.items()):
        key = f"{sym}|{ex}"
        if ex > today or ex < first or key in done or not amt or amt <= 0:
            continue
        snap = held[min(d for d in held if d >= ex)]
        q = snap.get(sym, 0.0)
        if q > 0:
            out.append(acct.payout(sym, q, float(amt), ex, when))
        elif q < 0:
            out.append(acct.payout_owed(sym, -q, float(amt), ex, when))
        if q:
            paid.append(key)
            done.add(key)
    acct.s["payouts_paid"] = [k for k in paid if k.split("|", 1)[1] >= first]   # older ones can never pay again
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
    tgt = dict(tgt)
    spreads = tgt.pop("_spreads", None)   # League tier 2: spreads trade as units, after the season's rules allow them
    if tgt.pop("_leaps", False):
        acct.s["leaps_margin"] = True     # LEAPS on margin (75%); the key is only ever on such accounts
    else:
        acct.s.pop("leaps_margin", None)
    atv = after_tax_value(acct)[0]
    tgt = apply_bold_sizing(tgt, atv, goal, p)
    locked = apply_lock_in(tgt, atv, goal, p, acct.equity())
    acct.s["locked_in"] = locked is not tgt
    tgt = apply_exits(locked, acct.s, p, day)
    if "_roll" in tgt:
        from .options import freeze_held_options
        tgt = freeze_held_options(tgt, acct, marks)
    if "_hold" in tgt:   # a League recipe's options between rolls: left as they are (options.recipe_options)
        from .options import freeze_options
        tgt = freeze_options(tgt, acct, marks)
    tgt = apply_season_rules(tgt, rules)
    cash_only = bool((rules or {}).get("options_paid_in_cash"))
    if spreads is not None and (rules or {}).get("allow_options") is not False:
        from .options import trade_spreads   # first, so its maximum loss is set aside before anything else buys
        trade_spreads(acct, spreads, px, when, meta, cash_only)
    elif acct.spreads():
        from .options import trade_spreads   # no spreads in the recipe any more: close the ones it holds
        trade_spreads(acct, [], px, when, meta, cash_only)
    acct.rebalance(tgt, px, when, band, meta, options_cash_only=cash_only)
    return tgt
