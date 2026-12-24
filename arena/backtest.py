"""Backtester.

Two views:
  * full run: one continuous account from the first usable date to today,
    paying taxes every April 15 like a real investor
  * 90-day windows: start a fresh $100k account every week in history, run
    it for 63 trading days (the length of the Jan 4 - Apr 2 contest) and
    measure how often each portfolio hits its goal, loses half, or blows up

Signals use closes through day t-1; orders fill at day t's open (no look-ahead).

Stops are checked once a day at the open. Research flag --intraday-stops (off by default, never saved) also
checks them against each day's low after the open and fills at the stop level, to approximate the live tick,
which checks every 15 minutes (research/11-intraday-stops.md).
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import date

import numpy as np
import pandas as pd

from . import config, step, taxes
from .broker import Account
from .data import Panel, load_panel
from .strategies import band_for, target_series

WINDOW = 63
WARMUP = 210


def _row(df, i) -> dict:
    r = df.iloc[i]
    return {k: float(v) for k, v in r.items() if isinstance(v, (int, float)) and math.isfinite(v) and v > 0}


def _rows(df) -> list[dict]:
    """[_row(df, i) for every row], built from one numpy array (performance scan P4, Dec 24: the per-row .iloc
    took about 1.3 s per Sim). Same dicts: same keys in column order, same values. Frames with any column that
    is not float64 (whose row values _row would treat differently) take the plain per-row path."""
    if not all(d == np.float64 for d in df.dtypes):
        return [_row(df, i) for i in range(len(df.index))]
    arr = df.to_numpy(dtype=float)
    cols = list(df.columns)
    ok = np.isfinite(arr) & (arr > 0)
    out = []
    for r, m in zip(arr.tolist(), ok.tolist()):
        out.append({c: v for c, v, g in zip(cols, r, m) if g})
    return out


class Sim:
    def __init__(self, panel: Panel, params: dict, rules: dict | None = None, intraday_stops: bool = False):
        self.p = panel
        self.params = params
        self.rules = rules   # the season's rules (None: no restrictions), enforced in step.decide
        self.targets = target_series(panel, params)
        self.adv = panel.adv()
        self.vol = panel.vol()
        # Plain arrays and column positions for the per-day lookups in meta() and the options' volatility row.
        self._adv_a, self._adv_c = self.adv.to_numpy(dtype=float), {c: j for j, c in enumerate(self.adv.columns)}
        self._vol_a, self._vol_c = self.vol.to_numpy(dtype=float), {c: j for j, c in enumerate(self.vol.columns)}
        self.opens = _rows(panel.open)
        self.closes = _rows(panel.close)
        self.day = [d.strftime("%Y-%m-%d") for d in panel.dates]
        self.lows = _rows(panel.low) if intraday_stops else None
        self.divs = _day_payouts(panel, self.day)

    def vol_row(self, i) -> dict:
        """{symbol: 20-day volatility} on day i, leaving out the missing ones (the option model's input)."""
        return {c: v for c, v in zip(self._vol_c, self._vol_a[i].tolist()) if v == v}

    def meta(self, i, syms) -> dict:
        out = {}
        for s in syms:
            if s not in self._adv_c:
                continue   # options: priced by the model, slippage from the option fee schedule
            a, v = self._adv_a[i, self._adv_c[s]], self._vol_a[i, self._vol_c[s]]
            out[s] = {"adv": float(a) if math.isfinite(a) else None, "vol": float(v) if math.isfinite(v) else None}
        return out

    def run(self, start: int, end: int, cash: float, pay_taxes: bool = False, record_trades: bool = False,
            goal: float | None = None):
        acct = Account(cash)
        curve = []
        paid_years = set()
        p = self.params
        legs = p.get("option_legs") if p.get("type") == "recipe" else None   # a League recipe's options (Dec 24)
        for i in range(start, end + 1):
            when_open = self.day[i] + "T09:30:00"
            # Payouts first: shares held at yesterday's close get today's ex-date payouts (step.payouts, as live).
            step.payouts(acct, self.divs.get(i, {}), self.day[i], when_open)
            op = {**self.closes[i - 1], **self.opens[i]}
            tgt = dict(self.targets[i - 1])
            has_opts = bool(legs) or any(" " in k for k in tgt) or any(" " in k for k in acct.positions())
            if has_opts:
                from . import options as opt
                today = date.fromisoformat(self.day[i])
                v20 = self.vol_row(i - 1)
                opt.settle_expired(acct, op, today, self.day[i] + "T09:30:00")
                if legs:
                    tgt = opt.recipe_options(tgt, acct, op, today, legs)
                elif p.get("options"):
                    tgt = opt.align_with_held(tgt, acct, op, today, p["options"])
                op.update(opt.price_options({k for k in tgt if " " in k} | {k for k in acct.positions() if " " in k}, op, v20, today))
            # Sorted, so nothing downstream ever sees Python's per-run set order (repeatable backtests, Dec 22).
            syms = sorted(set(tgt) | set(acct.positions()) | {"BIL"})   # BIL: where a goal lock-in parks the money
            m = self.meta(i - 1, syms)
            step.guard(acct, op, op, when_open, m, p)
            prev = self.day[i - 1] if i > start else None
            step.decide(acct, tgt, op, op, when_open, self.day[i], p, goal, m, band_for(p, self.day[i], prev), self.rules)
            if self.lows is not None:
                step.intraday_stops(acct, op, self.lows[i], {**op, **self.closes[i]}, self.day[i] + "T12:00:00", m, p)
            # April 15: pay last year's tax bill out of the account.
            d = date.fromisoformat(self.day[i])
            if pay_taxes and d.month >= 4 and (d.month > 4 or d.day >= 15) and d.year - 1 not in paid_years:
                st, lt = acct.realized_by_year(d.year - 1)
                bill = taxes.estimate(st, lt, ordinary=acct.payouts_by_year(d.year - 1))["total"]
                if bill > 0:
                    acct.s["cash"] -= bill
                    acct.s.setdefault("taxes_paid", []).append({"date": self.day[i], "year": d.year - 1, "amount": bill})
                paid_years.add(d.year - 1)
            cl = {**op, **self.closes[i]}
            if has_opts:
                cl.update(opt.price_options({k for k in acct.positions() if " " in k}, cl, v20, today))
            when_close = self.day[i] + "T16:00:00"
            acct.mark(cl, when_close)
            acct.enforce_margin(cl, when_close, m)
            curve.append((self.day[i], acct.equity(cl)))
            if acct.s["busted"]:
                break
        if not record_trades:
            acct.s["trades"] = acct.s["trades"][-200:]
        return acct, curve


def _day_payouts(panel: Panel, days: list[str]) -> dict[int, dict]:
    """{day number: {(symbol, ex-date): dollars per share}} for the days with any payout (panel.div)."""
    d = panel.div
    if d is None or not d.size:
        return {}
    arr = np.nan_to_num(d.to_numpy(dtype=float))
    rows, cols = np.nonzero(arr > 0)
    out: dict[int, dict] = {}
    for r, c in zip(rows.tolist(), cols.tolist()):
        out.setdefault(r, {})[(str(d.columns[c]), days[r])] = float(arr[r, c])
    return out


def n_trades(trades: list[dict]) -> int:
    """Trades in a list, leaving out cash payouts (DIVIDEND rows), which are not trades."""
    return sum(1 for t in trades if t.get("side") != "DIVIDEND")


def drawdown(eq: np.ndarray) -> float:
    peak = np.maximum.accumulate(eq)
    return float(np.min(eq / peak - 1))


def after_tax_value(acct: Account) -> tuple[float, dict]:
    """Equity minus the tax owed if everything were sold now (all short-term). Fund payouts are ordinary income
    on their own, never netted against trading losses (owner, Dec 24, P-20261223-7)."""
    trading = [r for r in acct.s["realized"] if r.get("kind") != "payout"]
    st = sum(r["gain"] for r in trading if r["term"] == "ST") + acct.unrealized()
    lt = sum(r["gain"] for r in trading if r["term"] == "LT")
    t = taxes.estimate(st, lt, ordinary=acct.payouts_by_year())
    return acct.equity() - t["total"], t


_SIM: Sim | None = None   # the Sim shared with worker processes (inherited by fork, never pickled)


def _one_window(args: tuple) -> dict:
    i, length, cash, goal = args
    sim = _SIM
    acct, curve = sim.run(i, i + length - 1, cash, goal=goal)
    eq = np.array([c[1] for c in curve])
    at, t = after_tax_value(acct)
    return {"start": sim.day[i], "end": curve[-1][0], "pretax": round(eq[-1], 2), "after_tax": round(at, 2),
            "min_equity": round(float(eq.min()), 2), "max_dd": round(drawdown(eq), 4),
            "trades": n_trades(acct.s["trades"]), "costs": round(sum(acct.s["costs"].values()), 2),
            "tax": t["total"]}


def _workers(n_jobs: int) -> int:
    """Parallel only where it pays: many windows, more than one core, and fork available (Linux, macOS).
    ARENA_WORKERS=1 forces the plain one-core loop."""
    import multiprocessing as mp
    import os
    want = int(os.environ.get("ARENA_WORKERS", os.cpu_count() or 1))
    if want <= 1 or n_jobs < 40 or "fork" not in mp.get_all_start_methods():
        return 1
    return min(want, 8)


def window_starts(sim: Sim, step: int = 5, since: str | None = None, length: int = WINDOW) -> list[int]:
    """The day numbers windows() starts a fresh account on."""
    return [i for i in range(max(WARMUP, 1), len(sim.day) - length, step) if not since or sim.day[i] >= since]


def window_rows(sim: Sim, goal: float, cash: float, starts: list[int], length: int = WINDOW) -> list[dict]:
    """One result row per start day (each window is its own account, so a row never depends on the others)."""
    global _SIM
    jobs = [(i, length, cash, goal) for i in starts]
    _SIM = sim
    w = _workers(len(jobs))
    if w > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(w) as pool:
            return pool.map(_one_window, jobs, chunksize=max(1, len(jobs) // (w * 4)))   # map keeps the order
    return [_one_window(j) for j in jobs]


def windows(sim: Sim, goal: float, cash: float, step: int = 5, since: str | None = None, length: int = WINDOW) -> dict:
    return summarize(window_rows(sim, goal, cash, window_starts(sim, step, since, length), length), goal, cash)


def summarize(res: list[dict], goal: float, cash: float) -> dict:
    """windows()' summary of the window rows."""
    at = np.array([r["after_tax"] for r in res])
    mult = at / cash
    return {
        "n": len(res),
        "hit_goal": round(float(np.mean(at >= goal)), 4) if goal else None,
        "lose_half": round(float(np.mean(at <= cash * 0.5)), 4),
        "wipeout": round(float(np.mean(np.array([r["min_equity"] for r in res]) <= cash * 0.05)), 4),
        "profit": round(float(np.mean(at > cash)), 4),
        "median": round(float(np.median(at)), 2),
        "p10": round(float(np.percentile(at, 10)), 2),
        "p90": round(float(np.percentile(at, 90)), 2),
        "best": round(float(at.max()), 2),
        "worst": round(float(at.min()), 2),
        "mean_mult": round(float(mult.mean()), 4),
        "avg_costs": round(float(np.mean([r["costs"] for r in res])), 2),
        "avg_trades": round(float(np.mean([r["trades"] for r in res])), 1),
        "windows": res,
    }


def full_run(sim: Sim, cash: float) -> dict:
    start = WARMUP
    acct, curve = sim.run(start, len(sim.day) - 1, cash, pay_taxes=True)
    eq = np.array([c[1] for c in curve])
    rets = np.diff(eq) / eq[:-1]
    years = (len(eq) - 1) / 252
    cagr = (eq[-1] / cash) ** (1 / years) - 1 if eq[-1] > 0 and years > 0 else -1.0
    sharpe = float(np.mean(rets) / np.std(rets) * np.sqrt(252)) if np.std(rets) > 0 else 0.0
    step = max(1, len(curve) // 600)
    return {
        "start": curve[0][0], "end": curve[-1][0], "final": round(eq[-1], 2), "cagr": round(cagr, 4),
        "sharpe": round(sharpe, 2), "max_dd": round(drawdown(eq), 4), "busted": acct.s["busted"],
        "taxes_paid": acct.s.get("taxes_paid", []), "costs": {k: round(v, 2) for k, v in acct.s["costs"].items()},
        "margin_calls": acct.s["margin_calls"],
        "curve": [[d, round(v, 2)] for d, v in curve[::step]] + ([[curve[-1][0], round(curve[-1][1], 2)]] if (len(curve) - 1) % step else []),
        "recent_trades": acct.s["trades"][-40:],
    }


def main(argv: list[str]) -> None:
    t0 = time.time()
    cfg = config.arena()
    strat_cfg = config.strategies()
    panel = load_panel()
    cash = cfg["starting_cash"]
    only = [a for a in argv if not a.startswith("-")]
    intraday = "--intraday-stops" in argv
    if intraday:
        print("research variant: stops also checked against each day's low (results are never saved)")
    out = {"generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "window_days": WINDOW,
           "data_end": panel.dates[-1].strftime("%Y-%m-%d"), "portfolios": {}}
    from . import season as seasons
    season = seasons.load(cfg["default_season"])
    panel_ins = None
    for key, pf in seasons.competitors(season).items():
        if only and key not in only:
            continue
        params = strat_cfg[pf["strategy"]]
        if params.get("type") == "claude_pick":
            print(f"{pf['name']:<22} skipped: judgment calls can't be replayed on past data without look-ahead")
            continue
        if params.get("type") == "prediction":
            from . import predict_backtest as pb
            if not pb.DATA.exists():
                print(f"{pf['name']:<22} skipped: no prediction-market history in data/kalshi yet")
                continue
            try:
                days = pb.load()
            except pd.errors.EmptyDataError:
                print(f"{pf['name']:<22} skipped: the prediction-market history file came down empty (retry next night)")
                continue
            if not days:
                print(f"{pf['name']:<22} skipped: the prediction-market history file has no rows yet (retry next night)")
                continue
            w_all = pb.windows(days, pf["goal"], cash)
            out["portfolios"][key] = {"name": pf["name"], "goal": pf["goal"], "params": params, "windows_all": w_all,
                                      "windows_since_2020": {k: v for k, v in w_all.items() if k != "windows"},
                                      "full_run": pb.full_run(days, pf["goal"], cash)}
            print(f"{pf['name']:<22} hit={w_all.get('hit_goal', 0):.1%} profit={w_all.get('profit', 0):.1%} "
                  f"median=${w_all.get('median', 0):,.0f} windows={w_all['n']}")
            continue
        if params.get("type") == "insider":
            panel_ins = panel_ins or load_panel(insiders=True)
        sim = Sim(panel_ins if params.get("type") == "insider" else panel, params, season.get("rules"), intraday)
        w_all = windows(sim, pf["goal"], cash)
        w_recent = windows(sim, pf["goal"], cash, since="2020-01-01")
        fr = full_run(sim, cash)
        out["portfolios"][key] = {"name": pf["name"], "goal": pf["goal"], "params": strat_cfg[pf["strategy"]],
                                  "windows_all": w_all, "windows_since_2020": {k: v for k, v in w_recent.items() if k != "windows"},
                                  "full_run": fr}
        hit = lambda w: "  n/a" if w["hit_goal"] is None else f"{w['hit_goal']:.1%}"
        print(f"{pf['name']:<22} hit={hit(w_all)} lose_half={w_all['lose_half']:.1%} "
              f"wipe={w_all['wipeout']:.1%} profit={w_all['profit']:.1%} median=${w_all['median']:,.0f} "
              f"p90=${w_all['p90']:,.0f} best=${w_all['best']:,.0f} | since2020 hit={hit(w_recent)} "
              f"lose_half={w_recent['lose_half']:.1%} | full CAGR={fr['cagr']:.1%} DD={fr['max_dd']:.1%}")
    if "--no-save" not in argv and not intraday:
        path = config.DATA_DIR / "backtest" / "results.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, separators=(",", ":")))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):
        print(__doc__ + "\nUsage: python -m arena.backtest [competitor ...] [--no-save] [--intraday-stops]")
    else:
        main(sys.argv[1:])
