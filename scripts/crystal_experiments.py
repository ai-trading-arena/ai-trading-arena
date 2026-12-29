#!/usr/bin/env python3
"""Crystal Ball strategy experiments: a small grid of settings over the Kalshi history backtest (simulation only).

Every setting is a copy of config/prediction_markets.json with a few strategy knobs changed; nothing here edits the
config. Each one runs the same rolling windows as arena.predict_backtest and the table shows, per setting:
P(finish above $100,000), P(above $110,000), the median finish after tax, P(lose half), bets per day and the median
stake. Windows are also split by start date (before 2026-06-01 vs after) when the history reaches back that far.

The grid: price band (today's coin flips with the cheaper side, and two favorites bands buying the side in the band)
x sizing (bold play, fixed 2% / 3.5% / 5% of the account per bet) x total open exposure cap (none, 35%) x lead
protection (none, stop new bets above $105,000 after tax). Today's setting is the first row, marked baseline.

    python scripts/crystal_experiments.py                    # full grid, 91-day windows every 7 days
    python scripts/crystal_experiments.py --window-days 28   # shorter windows: more of them on a short history
    python scripts/crystal_experiments.py --quick            # baseline plus a handful of settings
    python scripts/crystal_experiments.py --data path/to/kalshi_daily.csv.gz --out out/crystal

Writes <out>/results.csv and <out>/results.json (out/ is git-ignored).
"""
from __future__ import annotations

import argparse
import copy
import csv
import itertools
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arena import predict, predict_backtest as pb  # noqa: E402

SPLIT = "2026-06-01"
LIVE_MEDIAN_STAKE = 4853      # live practice, Dec 21 to 28 (research 19)
BANDS = {"coin 35-65 cheaper": (0.35, 0.65, "cheaper"),
         "fav 65-85 in_band": (0.65, 0.85, "in_band"),
         "fav 75-92 in_band": (0.75, 0.92, "in_band")}
SIZINGS = {"bold": None, "fixed 2%": 0.02, "fixed 3.5%": 0.035, "fixed 5%": 0.05}
OPEN_CAPS = (None, 0.35)
BANK_ABOVE = (None, 105_000)
QUICK = [("coin 35-65 cheaper", "fixed 2%", None, None), ("coin 35-65 cheaper", "fixed 3.5%", 0.35, 105_000),
         ("fav 65-85 in_band", "bold", None, None), ("fav 65-85 in_band", "fixed 3.5%", 0.35, 105_000),
         ("fav 75-92 in_band", "fixed 5%", 0.35, 105_000)]


def setting(base: dict, band: str, sizing: str, open_cap, bank) -> dict:
    """A copy of the rules with one experiment's knobs set (everything else as in the config)."""
    r = copy.deepcopy(base)
    st = r["strategy"]
    st["price_low"], st["price_high"], st["side"] = BANDS[band]
    if SIZINGS[sizing] is None:
        st["sizing"] = "bold"
    else:
        st["sizing"], st["stake_frac"] = "fixed", SIZINGS[sizing]
    if open_cap:
        st["max_open_share"] = open_cap
    else:
        st.pop("max_open_share", None)
    if bank:
        st["bank_above"] = bank
    else:
        st.pop("bank_above", None)
    return r


def grid(quick: bool) -> list[tuple]:
    base = ("baseline (today)", None, None, None, None)
    combos = QUICK if quick else list(itertools.product(BANDS, SIZINGS, OPEN_CAPS, BANK_ABOVE))
    return [base] + [(f"{b}, {s}, open {'-' if c is None else f'{c:.0%}'}, bank {'-' if k is None else f'{k / 1000:.0f}K'}",
                      b, s, c, k) for b, s, c, k in combos]


def summarize(rows: list[dict], cash: float) -> dict:
    """The table's numbers for a set of windows."""
    if not rows:
        return {"windows": 0}
    at = np.array([w["after_tax"] for w in rows])
    stakes = [x for w in rows for x in w["stakes"]]
    days = sum(w["days"] for w in rows)
    return {"windows": len(rows), "p_above_100k": round(float(np.mean(at > cash)), 3),
            "p_above_110k": round(float(np.mean(at > 110_000)), 3), "median": round(float(np.median(at))),
            "p_lose_half": round(float(np.mean(at <= cash * 0.5)), 3),
            "bets_per_day": round(sum(w["bets"] for w in rows) / days, 2) if days else 0.0,
            "median_stake": round(float(np.median(stakes))) if stakes else 0}


_DAYS: dict = {}


def _init(path):
    global _DAYS
    _DAYS = pb.load(path)


def _one(job):
    label, r, goal, cash, step, window_days = job
    w = pb.windows(_DAYS, goal, cash, step=step, r=r, window_days=window_days, detail=True)
    rows = w["windows"]
    return {"setting": label, "all": summarize(rows, cash),
            "before": summarize([x for x in rows if x["start"] < SPLIT], cash),
            "after": summarize([x for x in rows if x["start"] >= SPLIT], cash)}


def fmt(row: dict) -> str:
    a = row["all"]
    if not a["windows"]:
        return f"| {row['setting']} | 0 | | | | | | | |"
    split = f"{row['before']['windows']}/{row['after']['windows']}"
    return (f"| {row['setting']} | {a['windows']} ({split}) | {a['p_above_100k']:.0%} | {a['p_above_110k']:.0%} | "
            f"${a['median']:,} | {a['p_lose_half']:.0%} | {a['bets_per_day']:.2f} | ${a['median_stake']:,} |"
            + (f" {row['before']['p_above_100k']:.0%} / {row['after']['p_above_100k']:.0%} |"
               if row["before"]["windows"] and row["after"]["windows"] else " - |"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", default=str(pb.DATA), help="Kalshi daily history (default data/kalshi/kalshi_daily.csv.gz)")
    ap.add_argument("--out", default="out/crystal_experiments", help="folder for results.csv and results.json")
    ap.add_argument("--window-days", type=int, default=pb.WINDOW_DAYS)
    ap.add_argument("--step", type=int, default=7, help="days between window starts")
    ap.add_argument("--cash", type=float, default=100_000)
    ap.add_argument("--quick", action="store_true", help="baseline plus five settings instead of the full grid")
    ap.add_argument("--workers", type=int, default=0, help="processes (default: all cores)")
    a = ap.parse_args(argv)

    days = pb.load(a.data)
    if not days:
        print(f"No Kalshi history at {a.data}: download the kalshi-data release first (scripts/get_kalshi_data.sh).")
        return 1
    dates = sorted(days)
    base = predict.rules()
    goal = base["goal"]
    print(f"History: {dates[0]} to {dates[-1]} ({len(dates)} days, {sum(len(v) for v in days.values()):,} market-days). "
          f"Windows: {a.window_days} days every {a.step}. Split at {SPLIT}.")
    if dates[0] >= SPLIT:
        print(f"  (history starts after {SPLIT}: no 'before' windows)")
    jobs = [(label, base if band is None else setting(base, band, sz, cap, bank), goal, a.cash, a.step, a.window_days)
            for label, band, sz, cap, bank in grid(a.quick)]
    if a.workers == 1:
        _DAYS.update(days)
        out = [_one(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=a.workers or None, initializer=_init, initargs=(a.data,)) as ex:
            out = list(ex.map(_one, jobs))

    print()
    print("| Setting | Windows (before/after) | P(>$100K) | P(>$110K) | Median | P(lose half) | Bets/day | Median stake | P(>$100K) before / after |")
    print("|---|---|---|---|---|---|---|---|---|")
    for row in out:
        print(fmt(row))
    bm = out[0]["all"].get("median_stake", 0)
    print()
    print(f"Realism check: baseline median stake in this history ${bm:,} vs live practice ${LIVE_MEDIAN_STAKE:,} "
          f"(ratio {bm / LIVE_MEDIAN_STAKE:.2f}). Far below 1 means the history lacks the busy markets it bets live, "
          "and every result above is too optimistic about how little it risks.")

    od = Path(a.out)
    od.mkdir(parents=True, exist_ok=True)
    meta = {"history": [dates[0], dates[-1]], "window_days": a.window_days, "step": a.step, "split": SPLIT,
            "live_median_stake": LIVE_MEDIAN_STAKE, "baseline_median_stake": bm}
    (od / "results.json").write_text(json.dumps({"meta": meta, "rows": out}, indent=1))
    keys = ["windows", "p_above_100k", "p_above_110k", "median", "p_lose_half", "bets_per_day", "median_stake"]
    with open(od / "results.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["setting", "part"] + keys)
        for row in out:
            for part in ("all", "before", "after"):
                w.writerow([row["setting"], part] + [row[part].get(k, "") for k in keys])
    print(f"Saved {od / 'results.csv'} and {od / 'results.json'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
