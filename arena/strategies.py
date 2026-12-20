"""Signal generation: target portfolio weights from daily closes.

All three portfolios share one engine (momentum + trend regime + volatility
sizing) with different aggressiveness, set in config/strategies.json:
  * pick the top-N assets by blended momentum that are above their trend line
  * when the market regime (QQQ vs its moving average) turns down, rotate to
    the risk-off pool (gold, bonds, inverse ETFs, T-bills)
  * size the book to a volatility target, capped by max gross leverage
The broker then enforces real margin limits on top of this.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import Panel


def features(panel: Panel, p: dict) -> dict:
    c = panel.close
    mom = sum(w * (c / c.shift(n) - 1) for n, w in zip(p["mom_windows"], p["mom_weights"]))
    sma = c.rolling(p["trend_sma"], min_periods=p["trend_sma"]).mean()
    vol = panel.vol(20)
    qqq_sma = c["QQQ"].rolling(p["trend_sma"]).mean()
    spy_200 = c["SPY"].rolling(200).mean()
    regime = (c["QQQ"] > qqq_sma) & (c["SPY"] > spy_200 * 0.97)
    return {"mom": mom, "above": c > sma, "vol": vol, "regime": regime, "vix": c.get("^VIX")}


def targets_at(f: dict, i: int, p: dict) -> dict:
    """Target weights using data through row i (a close)."""
    mom, above, vol = f["mom"].iloc[i], f["above"].iloc[i], f["vol"].iloc[i]
    risk_on = bool(f["regime"].iloc[i])
    pool = p["risk_on_pool"] if risk_on else p["risk_off_pool"]
    cands = [s for s in pool if s in mom.index and np.isfinite(mom[s]) and np.isfinite(vol.get(s, np.nan))
             and (s == "BIL" or (mom[s] > 0 and bool(above[s])))]
    if not cands:
        return {}
    ranked = sorted(cands, key=lambda s: -mom[s])
    picks = ranked[: p["top_n"]] if risk_on else ranked[:1]
    if not risk_on and picks[0] == "BIL" and len(ranked) > 1:
        picks = [s for s in ranked if s != "BIL"][:1] or picks
    # Inverse-vol weights, then scale the book to the vol target.
    iv = np.array([1 / max(vol[s], 0.05) for s in picks])
    w = iv / iv.sum()
    port_vol = float(np.dot(w, [vol[s] for s in picks]))  # assumes correlation 1: conservative
    max_gross = p["max_gross"] if risk_on else min(1.0, p["max_gross"])
    gross = min(max_gross, p["vol_target"] / max(port_vol, 1e-6))
    vix = f["vix"]
    if vix is not None and np.isfinite(vix.iloc[i]) and vix.iloc[i] > 35:
        gross *= 0.6  # panic regime: cut size
    return {s: float(wi * gross) for s, wi in zip(picks, w)}


def apply_lock_in(targets: dict, after_tax_value: float, goal: float | None, p: dict) -> dict:
    """Goal reached: park everything in T-bills (BIL) and stop taking risk."""
    if goal and p.get("lock_in") and after_tax_value >= goal * p.get("lock_in_buffer", 1.0):
        return {"BIL": 0.99}
    return targets


def target_series(panel: Panel, p: dict) -> list[dict]:
    if p.get("type") in ("buy_hold", "recipe"):
        return [dict(p["holdings"]) for _ in range(len(panel.dates))]
    f = features(panel, p)
    return [targets_at(f, i, p) for i in range(len(panel.dates))]


# ---------------------------------------------------------------- family recipes
# A recipe is a fixed portfolio someone describes in plain English, for example
# "half Apple, a quarter Disney, a quarter Bitcoin, sell anything down 15%":
#   {"type": "recipe", "holdings": {"AAPL": 0.5, "DIS": 0.25, "BTC-USD": 0.25},
#    "rebalance": "never" | "weekly" | "monthly" | "quarterly" | "drift",
#    "trailing_stop": 0.15 (or 1.0 for none), "stay_out_after_stop": true}
# Unassigned weight stays in cash. No margin, no options, no code from users.
REBALANCE_CHOICES = ("never", "weekly", "monthly", "quarterly", "drift")


def _period(day: str, how: str):
    y, m, d = (int(x) for x in day[:10].split("-"))
    if how == "monthly":
        return (y, m)
    if how == "quarterly":
        return (y, (m - 1) // 3)
    import datetime as _dt
    return _dt.date(y, m, d).isocalendar()[:2]  # weekly


def band_for(p: dict, day: str, prev_day: str | None) -> float:
    """Rebalance band for this decision. Recipes only rebalance on their schedule."""
    if p.get("type") != "recipe":
        return p.get("rebalance_band", 0.05)
    how = p.get("rebalance", "never")
    if how == "never":
        return 1.0                      # buy once, then let it ride
    if how == "drift":
        return p.get("rebalance_band", 0.05)
    if prev_day is None or _period(day, how) != _period(prev_day, how):
        return 0.01                     # first decision of a new week/month/quarter
    return 1.0


def apply_exits(targets: dict, state: dict, p: dict) -> dict:
    """"Sell if it drops X%" means sold for good: keep stopped-out holdings out of a recipe."""
    if p.get("type") != "recipe" or not p.get("stay_out_after_stop", True):
        return targets
    exited = state.setdefault("exited", [])
    for sym in state.get("stopped", {}):
        if sym not in exited:
            exited.append(sym)
    return {k: v for k, v in targets.items() if k not in exited}


def check_recipe(p: dict, universe: dict) -> list[str]:
    """Problems with a recipe, in plain English (empty list = OK)."""
    errs = []
    h = p.get("holdings") or {}
    if p.get("type") != "recipe":
        errs.append("type must be 'recipe'")
    if not h:
        errs.append("needs at least one holding")
    for sym, w in h.items():
        if sym not in universe:
            errs.append(f"{sym} is not in config/universe.json yet (add it, then let the nightly job fetch its history)")
        if not isinstance(w, (int, float)) or w <= 0:
            errs.append(f"{sym} needs a positive weight")
    if sum(w for w in h.values() if isinstance(w, (int, float))) > 1.0001:
        errs.append("weights add up to more than 100% (recipes can't borrow)")
    if p.get("rebalance", "never") not in REBALANCE_CHOICES:
        errs.append(f"rebalance must be one of {', '.join(REBALANCE_CHOICES)}")
    stop = p.get("trailing_stop", 1.0)
    if not (0.02 <= stop <= 1.0):
        errs.append("trailing_stop must be between 0.02 and 1.0 (1.0 = no stop)")
    return errs


def describe_recipe(p: dict) -> str:
    """Plain-English readback to send back to the family member for approval."""
    h = p["holdings"]
    parts = [f"{w:.0%} {sym}" for sym, w in sorted(h.items(), key=lambda kv: -kv[1])]
    cash = 1 - sum(h.values())
    if cash > 0.005:
        parts.append(f"{cash:.0%} cash")
    lines = ["Buys at the opening bell: " + ", ".join(parts) + "."]
    how = p.get("rebalance", "never")
    lines.append({"never": "Then it holds. No rebalancing.",
                  "weekly": "Every week it trades back to those percentages.",
                  "monthly": "Every month it trades back to those percentages.",
                  "quarterly": "Every 3 months it trades back to those percentages.",
                  "drift": f"Whenever a holding drifts more than {p.get('rebalance_band', 0.05):.0%} from its target, it trades back."}[how])
    stop = p.get("trailing_stop", 1.0)
    if stop < 1.0:
        again = "and stays out for the rest of the season" if p.get("stay_out_after_stop", True) else "and may buy it back a week later"
        lines.append(f"If any holding falls {stop:.0%} from its highest price, it sells that holding {again}.")
    return " ".join(lines)
