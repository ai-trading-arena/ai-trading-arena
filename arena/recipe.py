"""Check a family member's portfolio recipe before it joins a season.

    python -m arena.recipe <strategy_key>            # a recipe already in config/strategies.json
    python -m arena.recipe --json '{"type": "recipe", "holdings": {"AAPL": 0.5, "SPY": 0.5}}'
    python -m arena.recipe --json '<recipe>' --roster '{"Wizard of Odds": {"QQQ": 0.4, ...}, ...}'
        (--roster also lists the existing League players whose recipes overlap the new one)
    python -m arena.recipe --json-file recipe.json --roster-file roster.json
        (the same, read from JSON files: use these when any value came from a family member's message,
        so no quote in a nickname can break out of a shell command)

Prints the plain-English readback to send back for approval, any problems,
and how the same recipe did in every 63-trading-day window since 2014
(after tax), next to simply owning the S&P 500, the Nasdaq-100 or gold. Nothing is saved.

Owner decision Dec 24 (The League, tier 1): a recipe may borrow (weights over 100%, e.g. {"SPY": 1.5}), sell
short (a negative weight, e.g. {"TSLA": -0.2}) and buy calls and puts ("option_legs", see arena/options.py). The
readback explains the interest, the drop that would trigger a margin call, that shorts can lose more than they
put in and that options can expire worthless; the backtest runs under The League's season rules with the same
broker, margin calls, interest, borrow fees and option model as the bots' backtests.
"""
from __future__ import annotations

import json
import sys

from . import config
from .backtest import Sim, windows
from .data import load_panel
from .strategies import check_recipe, describe_recipe, league_rules, recipe_legs


def symbols(p: dict) -> list[str]:
    """Every stock, fund or coin the recipe needs prices for: its holdings and its options' underlyings."""
    return sorted(set(p.get("holdings") or {}) | {l["under"] for l in recipe_legs(p) if isinstance(l, dict)})


def report(p: dict) -> dict:
    uni = config.universe()
    rules = league_rules()
    out = {"readback": "", "problems": check_recipe(p, uni, rules)}
    if out["problems"]:
        return out
    out["readback"] = plain_names(describe_recipe(p))
    panel = load_panel()
    no_hist = [s for s in symbols(p) if s not in panel.close.columns]
    if no_hist:
        out["note"] = f"No price history yet for {', '.join(no_hist)}: the nightly job fetches it, then rerun this check."
        return out
    cash = config.arena()["starting_cash"]
    # Only count windows once every holding had a price (young stocks and coins start later).
    since = max(panel.close[s].first_valid_index() for s in symbols(p)).strftime("%Y-%m-%d")
    rows = {}
    for name, params in (("recipe", p),) + COMPARE:
        # The League's season rules, the same broker and the same option model as the bots' backtests.
        w = windows(Sim(panel, params, rules), None, cash, since=since)
        rows[name] = {k: w[k] for k in ("n", "profit", "median", "p10", "p90", "worst", "best", "lose_half",
                                        "wipeout")}
    out["backtest"] = rows
    out["since"] = since
    out["verdict"] = verdict(rows)
    return out


def plain_names(text: str) -> str:
    """'40% DIS' reads as '40% Disney (DIS)': kids know the name, not the ticker."""
    import re
    f = config.CONFIG_DIR / "symbol_info.json"
    info = json.loads(f.read_text()) if f.exists() else {}
    def name(m):
        sym = m.group(0)
        i = info.get(sym)
        return f"{i[0]} ({sym})" if i and i[0] != sym else sym
    return re.sub(r"(?<![\w(])[A-Z][A-Z0-9]{0,5}(?:-USD)?(?![\w)])", name, text)


def _hold(sym: str) -> dict:
    return {"type": "buy_hold", "holdings": {sym: 0.995}, "trailing_stop": 1.0, "rebalance_band": 1.0}


# Simple things anyone could do instead, so a player sees whether the clever mix beat them.
COMPARE = (("S&P 500", _hold("SPY")), ("Nasdaq", _hold("QQQ")), ("Gold", _hold("GLD")))


def verdict(rows: dict) -> str:
    """One kid-friendly sentence: did the recipe beat the simple choices in a typical three months?"""
    me = rows["recipe"]["median"]
    others = {k: v["median"] for k, v in rows.items() if k != "recipe"}
    beat = [k for k, v in others.items() if me > v]
    lost = [k for k, v in others.items() if me <= v]
    best = max(others, key=others.get)
    if not lost:
        line = f"In a typical three months it beat all three simple choices ({', '.join(others)})."
    elif not beat:
        line = (f"In a typical three months, simply owning {best} did better "
                f"(${others[best]:,.0f} vs ${me:,.0f}). It can still win a lucky quarter: its good case is ${rows['recipe']['p90']:,.0f}.")
    else:
        line = f"In a typical three months it beat {', '.join(beat)} but not {', '.join(lost)}."
    # The other half of the story: how bad a bad quarter gets compared with just owning the S&P 500.
    bad, spx = rows["recipe"]["p10"], rows["S&P 500"]["p10"]
    if bad < spx - 1000:
        line += f" The price: in a bad quarter (1 in 10) it fell to ${bad:,.0f}, vs ${spx:,.0f} for the S&P 500."
    elif bad > spx + 1000:
        line += f" And its bad quarters were gentler than the S&P 500's (${bad:,.0f} vs ${spx:,.0f})."
    return line


def similar_players(holdings: dict, roster: dict, limit: float = 0.3) -> list[tuple[str, float]]:
    """Existing League players whose recipes share at least `limit` of the new one (same measure as the bots'
    overlap check: the sum of the smaller weight in each holding). Returned most similar first."""
    from .overlap import overlap
    hits = [(name, round(overlap(holdings, h), 2)) for name, h in roster.items()]
    return sorted([x for x in hits if x[1] >= limit], key=lambda x: -x[1])


def _json_arg(argv: list[str], flag: str):
    """JSON given inline (`--roster '{...}'`) or as a file path (`--roster-file PATH`); None if neither."""
    if f"{flag}-file" in argv:
        with open(argv[argv.index(f"{flag}-file") + 1], encoding="utf-8") as fh:
            return json.load(fh)
    if flag in argv:
        return json.loads(argv[argv.index(flag) + 1])
    return None


def main(argv: list[str]) -> None:
    if not argv:
        print(__doc__)
        return
    roster = _json_arg(argv, "--roster")
    p = _json_arg(argv, "--json")
    if p is None:
        p = config.strategies()[argv[0]]
    if roster is not None:
        sim = similar_players(p.get("holdings", {}), roster)
        print("\n".join(f"SIMILAR: {n} overlaps {o:.0%}" + (" (nearly the same portfolio)" if o >= 0.5 else "") for n, o in sim)
              or "SIMILAR: no existing player overlaps 30% or more. A distinct entry.")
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
        if name == "recipe" and w.get("wipeout"):
            print(f"WARNING: in {w['wipeout']:.0%} of the windows the recipe lost 95% or more (margin calls, shorts or options)")
        print(f"{name:<9} made money in {w['profit']:.0%} of {w['n']} three-month windows | "
              f"typical ${w['median']:,.0f} | bad case (1 in 10) ${w['p10']:,.0f} | "
              f"good case (1 in 10) ${w['p90']:,.0f} | worst ${w['worst']:,.0f} | best ${w['best']:,.0f}")
    if r.get("verdict"):
        print("COMPARED:", r["verdict"])


if __name__ == "__main__":
    main(sys.argv[1:])
