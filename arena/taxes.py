"""Tax estimates for realized gains: federal brackets, NIIT and state tax.

Gains are taxed incrementally on top of the household's base income, so a big
win climbs through the 32%, 35% and 37% federal brackets the way it would in
real life.

Fund payouts (dividends, owner approved Dec 23) are ordinary income under the generic setting, treated as
non-qualified because the bots rarely hold a fund the 61 days a qualified dividend needs. They are taxed exactly
(owner approved Dec 24, Control room P-20261223-7): callers pass them as `ordinary`, their own bucket, taxed at
ordinary rates on top of base income like short-term gains, but never netted against trading losses. A net capital
loss for the year offsets them (or the base income) only up to the yearly loss limit ($3,000); the rest carries
forward. They count as investment income for NIIT, which a net capital loss can't reduce.
"""
from __future__ import annotations

from . import config


def bracket_tax(income: float, brackets: list) -> float:
    tax, prev = 0.0, 0.0
    for top, rate in brackets:
        if income <= prev:
            break
        upper = income if top is None else min(income, top)
        tax += (upper - prev) * rate
        if top is None or income <= top:
            break
        prev = top
    return tax


def estimate(st_gain: float, lt_gain: float = 0.0, cfg: dict | None = None, ordinary: float = 0.0) -> dict:
    """Incremental tax owed (negative = tax saved) on this year's net gains plus `ordinary` income (fund payouts).

    With ordinary=0 this is exactly the capital-gains-only estimate it always was."""
    t = cfg or config.arena()["tax"]
    fs = t["filing_status"]
    base = float(t["base_taxable_income"])
    magi = float(t["base_magi"])
    fed_b = t["federal_brackets"][fs]
    state_rate = float(t.get("state_rate") or t["state_rates"].get(t["state"], 0.0))
    ordinary = float(ordinary or 0.0)
    inc = base + ordinary   # payouts sit on top of base income, under the capital gains

    net = st_gain + lt_gain
    out = {"st_gain": round(st_gain, 2), "lt_gain": round(lt_gain, 2), "ordinary": round(ordinary, 2),
           "federal": 0.0, "niit": 0.0, "state": 0.0}
    thr = t["niit_threshold"][fs]
    if net <= 0:
        # Net capital loss: up to $3,000 offsets ordinary income; the rest carries forward.
        ded = min(-net, t["capital_loss_limit"])
        out["federal"] = bracket_tax(inc - ded, fed_b) - bracket_tax(base, fed_b)
        # A net capital loss can't reduce investment income for NIIT (it can lower MAGI by the deduction).
        out["niit"] = t["niit_rate"] * min(ordinary, max(0.0, magi + ordinary - ded - thr))
        out["state"] = (ordinary - ded) * state_rate
        out["carryforward"] = round(max(0.0, -net - ded), 2)
    else:
        # Netting: a short-term loss offsets long-term gains first (and vice versa).
        st, lt = st_gain, lt_gain
        if st < 0:
            st, lt = 0.0, lt + st
        elif lt < 0:
            st, lt = st + lt, 0.0
        fed_st = bracket_tax(inc + st, fed_b) - bracket_tax(base, fed_b)
        fed_lt = 0.0
        if lt > 0:
            lt_b = t["ltcg_brackets"][fs]
            fed_lt = bracket_tax(inc + st + lt, lt_b) - bracket_tax(inc + st, lt_b)
        out["federal"] = fed_st + fed_lt
        nii = net + ordinary
        out["niit"] = t["niit_rate"] * min(nii, max(0.0, magi + nii - thr))
        out["state"] = nii * state_rate
    out["total"] = round(out["federal"] + out["niit"] + out["state"], 2)
    for k in ("federal", "niit", "state"):
        out[k] = round(out[k], 2)
    taxed = max(net, 0.0) + ordinary
    out["effective_rate"] = round(out["total"] / taxed, 4) if taxed > 0 else 0.0
    return out
