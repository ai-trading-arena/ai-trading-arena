"""Check a family member's portfolio recipe before it joins a season.

    python -m arena.recipe <strategy_key>            # a recipe already in config/strategies.json
    python -m arena.recipe --json '{"type": "recipe", "holdings": {"AAPL": 0.5, "SPY": 0.5}}'

Prints the plain-English readback to send back for approval, any problems,
and how the same recipe did in every 63-trading-day window since 2014
(after tax), next to the S&P 500. Nothing is saved.
"""
from __future__ import annotations

import json
import sys

from . import config
from .backtest import Sim, windows
from .data import load_panel
from .strategies import check_recipe, describe_recipe


def report(p: dict) -> dict:
    uni = config.universe()
    out = {"readback": "", "problems": check_recipe(p, uni)}
    if out["problems"]:
        return out
    out["readback"] = describe_recipe(p)
    panel = load_panel()
    no_hist = [s for s in p["holdings"] if s not in panel.close.columns]
    if no_hist:
        out["note"] = f"No price history yet for {', '.join(no_hist)}: the nightly job fetches it, then rerun this check."
        return out
    cash = config.arena()["starting_cash"]
    # Only count windows once every holding had a price (young stocks and coins start later).
    since = max(panel.close[s].first_valid_index() for s in p["holdings"]).strftime("%Y-%m-%d")
    rows = {}
    for name, params in (("recipe", p), ("S&P 500", config.strategies()["sp500"])):
        w = windows(Sim(panel, params), None, cash, since=since)
        rows[name] = {k: w[k] for k in ("n", "profit", "median", "p10", "p90", "worst", "best", "lose_half")}
    out["backtest"] = rows
    out["since"] = since
    return out


def main(argv: list[str]) -> None:
    if not argv:
        print(__doc__)
        return
    p = json.loads(argv[1]) if argv[0] == "--json" else config.strategies()[argv[0]]
    r = report(p)
    if r["readback"]:
        print("READBACK:", r["readback"])
    for e in r["problems"]:
        print("PROBLEM:", e)
    if r.get("note"):
        print("NOTE:", r["note"])
    if r.get("since"):
        print(f"Windows from {r['since']} on (first date every holding had a price):")
    for name, w in (r.get("backtest") or {}).items():
        print(f"{name:<8} made money in {w['profit']:.0%} of {w['n']} three-month windows | "
              f"typical ${w['median']:,.0f} | bad case (1 in 10) ${w['p10']:,.0f} | "
              f"good case (1 in 10) ${w['p90']:,.0f} | worst ${w['worst']:,.0f} | best ${w['best']:,.0f}")


if __name__ == "__main__":
    main(sys.argv[1:])
