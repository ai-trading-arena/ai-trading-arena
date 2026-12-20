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
    if p.get("type") == "buy_hold":
        return [dict(p["holdings"]) for _ in range(len(panel.dates))]
    f = features(panel, p)
    return [targets_at(f, i, p) for i in range(len(panel.dates))]
