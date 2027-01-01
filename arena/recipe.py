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

import hashlib
import json
import os
import sys

from . import config
from .backtest import WINDOW, Sim, summarize, window_rows, window_starts, windows
from .data import Panel, _cache_dir, load_panel
from .strategies import check_recipe, describe_recipe, league_rules, recipe_legs


def symbols(p: dict) -> list[str]:
    """Every stock, fund or coin the recipe needs prices for: its holdings and its options' underlyings."""
    return sorted(set(p.get("holdings") or {}) | {l["under"] for l in recipe_legs(p) if isinstance(l, dict)})


def option_readback(p: dict, panel: Panel, cash: float) -> list[str]:
    """One plain sentence per single option bet (backlog, Dec 30): what it costs, how much it moves with the stock
    (delta), where it breaks even at expiry, and the most it can lose and make on the starting money. Priced at the
    last close with the backtest's model (implied_vol from 20- and 60-day realized volatility, Black-Scholes), so it
    is a guide, not a quote. Spreads already state their limits elsewhere."""
    from . import options as opt
    singles, _ = opt.split_legs(recipe_legs(p))
    if not singles:
        return []
    day = panel.dates[-1].date()
    v20, v60 = panel.vol(20).iloc[-1], panel.vol(60).iloc[-1]
    out = []
    for leg in singles:
        u = leg.get("under")
        if u not in panel.close.columns:
            continue
        S = float(panel.close[u].dropna().iloc[-1])
        sym = opt.leg_symbol(leg, S, day)
        _, exp, kind, K = opt.parse(sym)
        T = max(1, (exp - day).days) / 365
        sigma = opt.implied_vol(float(v20.get(u, 0) or 0), float(v60.get(u, 0) or 0))
        prem = opt.bs_price(S, K, T, sigma, kind)
        if prem <= 0:
            continue
        delta = opt.bs_delta(S, K, T, sigma, kind)
        stake = float(leg.get("weight", 0)) * cash
        shares = stake / prem
        name = "call" if kind == "C" else "put"
        be = K + prem if kind == "C" else K - prem
        best = "no limit" if kind == "C" else f"about ${max(0.0, be) * shares:,.0f} if {u} went to zero"
        out.append(f"{name.capitalize()} on {u}, strike ${K:,.2f} (today ${S:,.2f}), expires {exp.isoformat()}: "
                   f"about ${prem:,.2f} a share, so ${stake:,.0f} buys about {shares / 100:,.1f} contracts. It moves about "
                   f"${abs(delta):.2f} for each $1 {u} moves{'' if kind == 'C' else ', the other way'} (delta {delta:+.2f}). It breaks even at expiry if {u} is "
                   f"{'above' if kind == 'C' else 'below'} ${be:,.2f} ({(be / S - 1):+.0%}). Most it can lose: the ${stake:,.0f} "
                   f"paid (if {u} is {'at or below' if kind == 'C' else 'at or above'} ${K:,.2f} at expiry). "
                   f"Most it can make: {best}.")
    return out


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
    out["options"] = option_readback(p, panel, cash)
    # Only count windows once every holding had a price (young stocks and coins start later).
    since = max(panel.close[s].first_valid_index() for s in symbols(p)).strftime("%Y-%m-%d")
    if int((panel.dates >= since).sum()) <= WINDOW:
        # Jan 1: a stock listed weeks ago (ANT, Nov 19 2026) leaves no whole three-month window: say so, don't crash.
        young = [s for s in symbols(p) if panel.close[s].first_valid_index().strftime("%Y-%m-%d") == since]
        out["note"] = (f"Not enough history for a three-month backtest: {', '.join(young)} only has prices from {since}. "
                       "Check it with that holding swapped for a similar one with a longer history.")
        return out
    rows = {}
    for name, params in (("recipe", p),) + COMPARE:
        # The League's season rules, the same broker and the same option model as the bots' backtests.
        if name == "recipe":
            w = windows(Sim(panel, params, rules), None, cash, since=since)
        else:
            w = summarize([r for r in compare_rows(panel, params, rules, cash) if r["start"] >= since], None, cash)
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


# The comparison windows are the same for every recipe (only the start date filter differs), so they are cached
# (performance scan P4, Dec 24): one JSON file per benchmark in data/cache/ (git-ignored), holding the rows of
# every window from the first possible start. The key covers everything a row depends on: the price history
# (the panel cache's hash of every input file), the engine's code, the effective fee/margin/tax settings, the
# universe, the season rules, the benchmark, the cash and the window length. JSON only: loading a file can never
# run code, and one whose key does not match is ignored and rewritten. ARENA_PANEL_CACHE=0 turns it off too.
_COMPARE_VERSION = 1


def _engine_hash() -> str:
    h = hashlib.blake2b(digest_size=16)
    for f in sorted((config.ROOT / "arena").glob("*.py")):
        b = f.read_bytes()
        h.update(f"|{f.name}|{len(b)}|".encode())
        h.update(b)
    return h.hexdigest()


def _compare_key(panel: Panel, params: dict, rules: dict, cash: float) -> str:
    parts = {"v": _COMPARE_VERSION, "panel": panel.key, "engine": _engine_hash(), "arena": config.arena(),
             "universe": config.universe(), "rules": rules, "params": params, "cash": cash, "length": WINDOW}
    return hashlib.blake2b(json.dumps(parts, sort_keys=True, default=str).encode(), digest_size=20).hexdigest()


def compare_rows(panel: Panel, params: dict, rules: dict, cash: float) -> list[dict]:
    """backtest.window_rows for a comparison holding, every window from the first start (filter by "start" for
    a later since), read from the cache when the key matches. Same rows as computing them afresh."""
    use = panel.key is not None and os.environ.get("ARENA_PANEL_CACHE", "1") != "0"
    if use:
        key = _compare_key(panel, params, rules, cash)
        path = _cache_dir() / f"compare-{hashlib.blake2b(key.encode(), digest_size=8).hexdigest()}.json"
        try:
            got = json.loads(path.read_text())
            if (isinstance(got, dict) and got.get("key") == key and isinstance(got.get("rows"), list) and all(
                    isinstance(r, dict) and isinstance(r.get("start"), str)
                    and all(isinstance(r.get(k), (int, float)) for k in ("after_tax", "min_equity"))
                    for r in got["rows"])):
                return got["rows"]
        except (OSError, ValueError):
            pass
    sim = Sim(panel, params, rules)
    rows = window_rows(sim, None, cash, window_starts(sim))
    if use:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps({"key": key, "rows": rows}))
            os.replace(tmp, path)   # atomic: a second check running at the same time never reads half a file
        except OSError:
            pass
    return rows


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
    for line in r.get("options") or []:
        print("OPTION:", line)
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
