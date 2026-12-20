"""Claude's Pick: a portfolio chosen by Claude's judgment, executed by plain code.

The nightly Claude session reads the market and writes config/claude_pick.json
(target weights plus a short plain-English reason). The tick only reads that file
and rebalances to it, so trading still never depends on a live Claude call.
Anything invalid or stale falls back to SPY.
"""
from __future__ import annotations

import json
from datetime import date

from . import config

PATH = config.CONFIG_DIR / "claude_pick.json"


def load() -> dict:
    return json.loads(PATH.read_text())


def problems(pick: dict, p: dict) -> list[str]:
    uni, t = config.universe(), pick.get("targets") or {}
    errs = [f"{s} is not in the universe" for s in t if s not in uni]
    errs += [f"{s} weight {w} is outside 0 to {p['max_weight']}" for s, w in t.items() if not (0 <= w <= p["max_weight"])]
    if sum(t.values()) > 1.0001:
        errs.append("weights add up to more than 100%")
    if not pick.get("reasoning"):
        errs.append("missing reasoning")
    return errs


def targets(p: dict, today: date | None = None) -> dict:
    try:
        pick = load()
        stale = ((today or date.today()) - date.fromisoformat(pick["as_of"])).days > p.get("stale_days", 5)
        if problems(pick, p) or stale:
            return {"SPY": 0.99}
        return {s: float(w) for s, w in pick["targets"].items() if w > 0}
    except (OSError, ValueError, KeyError):
        return {"SPY": 0.99}
