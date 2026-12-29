"""Claude's Pick: a portfolio chosen by Claude's judgment, executed by plain code.

The nightly Claude session reads the market and writes config/claude_pick.json
(target weights plus a short plain-English reason). The tick only reads that file
and rebalances to it, so trading still never depends on a live Claude call.
Anything missing, invalid or stale means "hold what you have": the live tick skips the bot's decision for the
day (review, Dec 22). Only a bot that holds nothing yet falls back to SPY, so a missed nightly session no longer
sells everything and buys it back the next day.
"""
from __future__ import annotations

import json
from datetime import date

from . import config

PATH = config.CONFIG_DIR / "claude_pick.json"
REAL_MONEY_STOCK_CAP = 0.25   # rules v5: at most 25% in one stock at order time (ETFs exempt)


def load() -> dict:
    return json.loads(PATH.read_text())


def _weight_ok(w) -> bool:
    return isinstance(w, (int, float)) and not isinstance(w, bool) and w == w and abs(w) != float("inf")


def problems(pick: dict, p: dict) -> list[str]:
    if not isinstance(pick, dict):
        return ["the pick is not a JSON object"]
    uni, t = config.universe(), pick.get("targets") or {}
    if not isinstance(t, dict):
        return ["targets is not a list of symbol weights"]
    errs = [f"{s} is not in the universe" for s in t if s not in uni]
    bad = [s for s, w in t.items() if not _weight_ok(w)]
    errs += [f"{s} weight {t[s]!r} is not a number" for s in bad]
    errs += [f"{s} weight {w} is outside 0 to {p['max_weight']}" for s, w in t.items()
             if s not in bad and not (0 <= w <= p["max_weight"])]
    if not bad and sum(t.values()) > 1.0001:
        errs.append("weights add up to more than 100%")
    if p.get("real_money"):   # Real-Money Cup rules (rival arenas, owner Dec 28): 1x stocks and ETFs only
        for s, w in t.items():
            info = uni.get(s) or {}
            if s in bad or w <= 0 or not info:
                continue
            if info.get("class") not in ("stock", "etf", "cash") or info.get("leverage", 1) != 1:
                errs.append(f"{s} is not allowed under Real-Money rules (1x stocks and ETFs only: no crypto, no 2x/3x or inverse funds)")
            elif info.get("class") == "stock" and w > REAL_MONEY_STOCK_CAP + 1e-9:
                errs.append(f"{s} weight {w} is above the Real-Money cap of {REAL_MONEY_STOCK_CAP:.0%} for one stock")
    if not pick.get("reasoning"):
        errs.append("missing reasoning")
    return errs


def fresh(p: dict, today: date | None = None) -> dict | None:
    """The pick's weights, or None if the file is missing, malformed, invalid or stale. Never raises: the live tick
    calls this outside any try, so a bad pick must not stop the tick for every competitor."""
    try:
        pick = load()
        if problems(pick, p):
            return None
        if ((today or date.today()) - date.fromisoformat(pick["as_of"])).days > p.get("stale_days", 5):
            return None
        return {s: float(w) for s, w in pick["targets"].items() if w > 0}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


FIRST_DAY = {"SPY": 0.99}   # only for a bot that holds nothing yet and has no fresh pick


def targets(p: dict, today: date | None = None) -> dict:
    """The fresh pick, else the first-day fallback. Used to gather symbols for quotes; the tick's decision uses
    fresh() so that a bot already holding something keeps it when the pick is stale."""
    return fresh(p, today) or dict(FIRST_DAY)
