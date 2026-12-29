"""Research for League player p09: option structures on SMH, QQQ and TLT over every 90-day window.

Simulation only (research/22-p09-option-structures.md). Each structure is run as a League recipe through the
engine's own backtest (arena.backtest.Sim, the League's season rules): model option prices from arena/options.py,
fills and fees from arena/broker.py. Every window is a fresh $100,000 account, 63 trading days, started every 5
trading days (arena.backtest.window_starts).

    python scripts/research_p09_structures.py            # all runs (about 20 minutes on 4 cores)
    python scripts/research_p09_structures.py --doc-only # redo only the cost sensitivity in the saved results
    python scripts/research_p09_structures.py --quick    # a few configs, for a smoke test
Results go to data/cache/p09-results.json (git-ignored); scripts/research_p09_tables.py prints the tables.

The "doc" cost variant (sensitivity only) swaps the engine's 5 bp option fill for the half-spread that
config/arena.json documents (2% of the mid, at least $0.02 a share), which the engine does not use today.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arena import backtest as bt  # noqa: E402
from arena import broker, config  # noqa: E402
from arena import options as opt  # noqa: E402
from arena.data import load_panel  # noqa: E402
from arena.strategies import league_rules  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "cache" / "p09-results.json"   # git-ignored (about 25 MB)
CASH = 100_000.0
PURE_W = 0.98   # the engine caps a single option's buy at 98% of equity (Account.rebalance); spreads use the same

EQUITY_CALLS = [("call 20% ITM", -0.20, None), ("call 10% ITM", -0.10, None), ("call ATM", 0.0, None)]
EQUITY_SPREADS = [("spread 10% ITM / 10% OTM", -0.10, 0.10), ("spread 10% ITM / 20% OTM", -0.10, 0.20),
                  ("spread 10% ITM / 30% OTM", -0.10, 0.30), ("spread ATM / 15% OTM", 0.0, 0.15),
                  ("spread ATM / 25% OTM", 0.0, 0.25)]
TLT_STRUCTS = [("call 10% ITM", -0.10, None), ("call ATM", 0.0, None), ("spread 10% ITM / ATM", -0.10, 0.0),
               ("spread 10% ITM / 5% OTM", -0.10, 0.05), ("spread ATM / 5% OTM", 0.0, 0.05),
               ("spread ATM / 10% OTM", 0.0, 0.10)]
DTES = [120, 90, 150, 180]

_SIM = None
_MID: dict = {}


# ---------------------------------------------------------------- the documented half-spread (sensitivity only)
def _patch_doc_costs() -> None:
    f = config.arena()["fees"]
    pct, floor = f["option_half_spread_pct"], f["option_min_half_spread"]
    orig_price, orig_slip, orig_trade = opt.price_options, broker.Account._slippage, broker.Account.trade

    def price_options(syms, under, vol20, today):
        out = orig_price(syms, under, vol20, today)
        _MID.update(out)
        return out

    def slippage(self, sym, notional, adv, vol):
        if " " in sym and _MID.get(sym):
            return max(pct, floor / _MID[sym])
        return orig_slip(self, sym, notional, adv, vol)

    def trade(self, sym, qty, price, when, reason="", adv=None, vol=None, forced=False, slip=None):
        # A single option is sized in dollars at the mid by Account.rebalance; a real order for that many dollars
        # at the ask buys fewer contracts. Without this the documented spread overspends the cash (spread legs are
        # already sized at their fill prices by open_spread, so they are left alone).
        if " " in sym and qty > 0 and slip is None and reason != "spread: bought leg" and _MID.get(sym):
            qty = qty / (1 + max(pct, floor / _MID[sym]))
        return orig_trade(self, sym, qty, price, when, reason, adv, vol, forced, slip)

    opt.price_options = price_options
    broker.Account._slippage = slippage
    broker.Account.trade = trade


def recipe(under: str, k1: float, k2: float | None, dte: int, weight: float, bil: float = 0.0) -> dict:
    months = dte / opt.DAYS_PER_MONTH
    legs = [{"under": under, "kind": "call", "otm": k1, "months": months, "weight": weight, "roll": "expiry"}]
    if k2 is not None:
        legs.append({"under": under, "kind": "call", "otm": k2, "months": months, "side": "sell"})
    return {"type": "recipe", "holdings": {"BIL": bil} if bil else {}, "option_legs": legs, "rebalance": "never"}


def _window(i: int) -> dict:
    sim = _SIM
    acct, curve = sim.run(i, i + bt.WINDOW - 1, CASH)
    at, _ = bt.after_tax_value(acct)
    c = acct.s["costs"]
    first = [t for t in acct.s["trades"] if t["time"][:10] == sim.day[i] and " " in t["sym"]]
    return {"i": i, "pretax": curve[-1][1], "after_tax": at, "slip": c["slippage"],
            "fees": c["commission"] + c["finra_taf"] + c["sec_fee"],
            "premium": sum(t["qty"] * t["price"] * (1 if t["side"] == "BUY" else -1) for t in first),
            "contracts": sum(t["qty"] for t in first) / 100, "legs": len(first)}


def run(params: dict, starts: list[int], panel, rules: dict, pool_size: int) -> list[dict]:
    global _SIM
    _SIM = bt.Sim(panel, params, rules)
    if pool_size > 1:
        with mp.get_context("fork").Pool(pool_size) as pool:
            return pool.map(_window, starts, chunksize=max(1, len(starts) // (pool_size * 4)))
    return [_window(i) for i in starts]


def under_returns(panel, sym: str, starts: list[int]) -> list[float]:
    o, c = panel.open[sym].to_numpy(float), panel.close[sym].to_numpy(float)
    return [float(c[i + bt.WINDOW - 1] / o[i] - 1) for i in starts]


def synthetic(panel, sym: str, lev: float, er: float, starts: list[int]) -> list[float]:
    """A daily-reset leveraged fund built from `sym`: lev x the daily return, less the expense ratio and the cost of
    borrowing (lev - 1) x the T-bill return (BIL's daily total return as the rate). From the open of day one."""
    o, c = panel.open[sym].to_numpy(float), panel.close[sym].to_numpy(float)
    b = panel.close["BIL"].to_numpy(float)
    out = []
    for i in starts:
        v = 1 + lev * (c[i] / o[i] - 1)
        for t in range(i + 1, i + bt.WINDOW):
            r, rb = c[t] / c[t - 1] - 1, b[t] / b[t - 1] - 1
            v *= 1 + lev * r - (lev - 1) * rb - er / 252
        out.append(float(v - 1))
    return out


def main(argv: list[str]) -> None:
    quick = "--quick" in argv
    doc_only = "--doc-only" in argv
    panel = load_panel()
    rules = league_rules()
    probe = bt.Sim(panel, {"type": "recipe", "holdings": {"SPY": 1.0}, "rebalance": "never"}, rules)
    starts = bt.window_starts(probe)
    if quick:
        starts = starts[::20]
    workers = 1 if quick else min(4, mp.cpu_count())
    res = {"days": [probe.day[i] for i in starts], "ends": [probe.day[i + bt.WINDOW - 1] for i in starts],
           "under": {}, "runs": {}, "etf": {}, "league": {}}
    for u in ("SMH", "QQQ", "TLT"):
        res["under"][u] = under_returns(panel, u, starts)

    if doc_only:
        res = json.loads(OUT.read_text())
        starts = [probe.day.index(x) for x in res["days"]]
    jobs = []
    for u in ("SMH", "QQQ", "TLT"):
        structs = TLT_STRUCTS if u == "TLT" else EQUITY_CALLS + EQUITY_SPREADS
        for name, k1, k2 in structs:
            for dte in ([120] if quick else DTES):
                jobs.append((f"{u}|{name}|{dte}|pure", recipe(u, k1, k2, dte, PURE_W)))
                jobs.append((f"{u}|{name}|{dte}|40", recipe(u, k1, k2, dte, 0.40, bil=0.60)))
    if quick:
        jobs = jobs[:4]

    for key, params in ([] if doc_only else jobs):
        res["runs"][key] = run(params, starts, panel, rules, workers)
        print(key, round(float(np.median([r["pretax"] for r in res["runs"][key]])) / CASH - 1, 3), flush=True)

    for sym in (() if doc_only else ("SMH", "QQQ", "TLT", "SOXL", "TQQQ", "SPY")):
        rows = run({"type": "recipe", "holdings": {sym: 0.99}, "rebalance": "never"}, starts, panel, rules, workers)
        res["etf"][sym] = rows
    for base, er in (() if doc_only else (("SMH", 0.0095), ("QQQ", 0.0095))):
        res["etf"][f"synthetic 2x {base}"] = synthetic(panel, base, 2, er, starts)
        res["etf"][f"synthetic 3x {base}"] = synthetic(panel, base, 3, er, starts)

    roster = json.loads((config.CONFIG_DIR / "league_roster.json").read_text())["competitors"]
    for pid, c in ([] if doc_only else sorted(roster.items())):
        res["league"][pid] = run(c["params"], starts, panel, rules, workers)
        print(pid, round(float(np.median([r["after_tax"] for r in res["league"][pid]])) / CASH - 1, 3), flush=True)

    if not quick:
        _patch_doc_costs()
        res["doc"] = {}
        for key, params in jobs:
            if key.split("|")[2] == "120":
                res["doc"][key] = run(params, starts, panel, rules, workers)
    out = OUT if not quick else OUT.with_name("p09-quick.json")
    out.write_text(json.dumps(res, separators=(",", ":")))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
