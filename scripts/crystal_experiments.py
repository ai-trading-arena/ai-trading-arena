#!/usr/bin/env python3
"""Crystal Ball strategy experiments: a small grid of settings over the Kalshi history backtest (simulation only).

Every setting is a copy of config/prediction_markets.json with a few strategy knobs changed; nothing here edits the
config. Each one runs the same rolling windows as arena.predict_backtest and the table shows, per setting:
P(finish above $100,000), P(above $110,000), the median finish after tax, P(lose half), bets per day and the median
and average stake. Windows are also split by start date (before --split, default 2026-06-01, vs after).

The grid: price band (today's coin flips with the cheaper side, and two favorites bands buying the side in the band)
x sizing (bold play aimed at $500,000 (today), $150,000 or $125,000; fixed 2% / 3.5% / 5% of the account per bet)
x total open exposure cap (none, 50%, 35%) x lead protection (none, stop new bets above $110,000 or $125,000 after
tax). Today's setting is the first row, marked baseline. The bold-play goals are experiment inputs only: the bot's
goal stays in config/prediction_markets.json.

Season bootstrap (--seasons N): the history is far shorter than a season, so N synthetic 91-day seasons are also
built from whole weeks of history drawn at random (with replacement), separately from the weeks before --split
(in-sample) and the weeks from --split on (out-of-sample). Each copy of a week gets its own market names and its
dates moved, so it plays like new games; the bot's rules and costs are unchanged.

    python scripts/crystal_experiments.py                    # full grid, 91-day windows every 7 days
    python scripts/crystal_experiments.py --window-days 28   # shorter windows: more of them on a short history
    python scripts/crystal_experiments.py --quick            # baseline plus a handful of settings
    python scripts/crystal_experiments.py --start 2026-11-02 --split 2026-11-30 --window-days 28 --step 3 --seasons 200
    python scripts/crystal_experiments.py --data path/to/kalshi_daily.csv.gz --out out/crystal

Writes <out>/results.csv and <out>/results.json (out/ is git-ignored).
"""
from __future__ import annotations

import argparse
import copy
import csv
import itertools
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arena import predict, predict_backtest as pb  # noqa: E402

SPLIT = "2026-06-01"
LIVE_MEDIAN_STAKE = 4853      # live practice, Dec 21 to 28 (research 19)
BANDS = {"coin 35-65 cheaper": (0.35, 0.65, "cheaper"),
         "fav 65-85 in_band": (0.65, 0.85, "in_band"),
         "fav 75-92 in_band": (0.75, 0.92, "in_band")}
# Sizing: ("bold", goal the stakes aim at) or ("fixed", share of the account per bet). Fixed stakes keep today's goal.
SIZINGS = {"bold 500K": ("bold", 500_000), "bold 150K": ("bold", 150_000), "bold 125K": ("bold", 125_000),
           "fixed 2%": ("fixed", 0.02), "fixed 3.5%": ("fixed", 0.035), "fixed 5%": ("fixed", 0.05)}
OPEN_CAPS = (None, 0.5, 0.35)
BANK_ABOVE = (None, 110_000, 125_000)
QUICK = [("coin 35-65 cheaper", "fixed 2%", None, None), ("coin 35-65 cheaper", "bold 125K", 0.35, 110_000),
         ("fav 65-85 in_band", "bold 500K", None, None), ("fav 65-85 in_band", "fixed 3.5%", 0.35, 110_000),
         ("fav 75-92 in_band", "fixed 5%", 0.5, 125_000)]
SEASON_DAYS = 91


def setting(base: dict, band: str, sizing: str, open_cap, bank) -> tuple[dict, float | None]:
    """A copy of the rules with one experiment's knobs set (everything else as in the config), and the goal the
    stakes aim at (None: the config's goal)."""
    r = copy.deepcopy(base)
    st = r["strategy"]
    st["price_low"], st["price_high"], st["side"] = BANDS[band]
    kind, x = SIZINGS[sizing]
    goal = None
    if kind == "bold":
        st["sizing"] = "bold"
        st.pop("stake_frac", None)
        goal = x
    else:
        st["sizing"], st["stake_frac"] = "fixed", x
    if open_cap:
        st["max_open_share"] = open_cap
    else:
        st.pop("max_open_share", None)
    if bank:
        st["bank_above"] = bank
    else:
        st.pop("bank_above", None)
    return r, goal


def grid(quick: bool, bands=None) -> list[tuple]:
    base = ("baseline (today)", None, None, None, None)
    combos = QUICK if quick else list(itertools.product(BANDS, SIZINGS, OPEN_CAPS, BANK_ABOVE))
    if bands:
        combos = [c for c in combos if c[0] in bands]
    return [base] + [(f"{b}, {s}, open {'-' if c is None else f'{c:.0%}'}, bank {'-' if k is None else f'{k / 1000:.0f}K'}",
                      b, s, c, k) for b, s, c, k in combos]


def summarize(rows: list[dict], cash: float, goal: float | None = None) -> dict:
    """The table's numbers for a set of windows (or bootstrapped seasons). p_goal is measured against the bot's own goal
    (config/prediction_markets.json) unless goal is given, whatever goal a bold-play experiment aims at."""
    if not rows:
        return {"windows": 0}
    goal = predict.rules()["goal"] if goal is None else goal
    at = np.array([w["after_tax"] for w in rows])
    stakes = [x for w in rows for x in w["stakes"]]
    days = sum(w["days"] for w in rows)
    return {"windows": len(rows), "p_above_100k": round(float(np.mean(at > cash)), 3),
            "p_above_110k": round(float(np.mean(at > 110_000)), 3), "median": round(float(np.median(at))),
            "p_lose_half": round(float(np.mean(at <= cash * 0.5)), 3), "p_goal": round(float(np.mean(at >= goal)), 3),
            "bets_per_day": round(sum(w["bets"] for w in rows) / days, 2) if days else 0.0,
            "median_stake": round(float(np.median(stakes))) if stakes else 0,
            "mean_stake": round(float(np.mean(stakes))) if stakes else 0}


def prefilter(days: dict, r: dict) -> dict:
    """Only the markets this setting could ever buy (every row of each, so open bets are still marked and settled).
    The bot's own filter would drop the rest each day anyway, in the same order, so results are identical; it is
    just much faster when the same history is replayed many times."""
    keep = set()
    for d, ms in days.items():
        now = datetime.combine(datetime.fromisoformat(d).date(), time(21, 0), tzinfo=timezone.utc)
        keep.update(m["ticker"] for m in ms if predict.skip_reason(m, now, r) is None)
    return {d: [m for m in ms if m["ticker"] in keep] for d, ms in days.items()}


def weeks(days: dict, start: str | None = None) -> list[str]:
    """First dates of the whole 7-day blocks of history, counted from start (default: the first day)."""
    dates = sorted(days)
    s = datetime.fromisoformat(start or dates[0]).date()
    last = datetime.fromisoformat(dates[-1]).date()
    out = []
    while s + timedelta(days=6) <= last:
        out.append(s.isoformat())
        s += timedelta(days=7)
    return out


def _rename(ticker: str, copy_no: int) -> str:
    """A copy of a market under a new name that still groups by game the same way (predict.event_key)."""
    parts = ticker.split("-")
    tag = "XQ" + chr(65 + copy_no // 26) + chr(65 + copy_no % 26)
    if len(parts) >= 2 and predict._GAME_SEGMENT.fullmatch(parts[1]):
        parts[1] = parts[1][:7] + tag + parts[1][7:]      # date, then the copy tag, then the teams
    else:
        parts[0] = parts[0] + tag
    return "-".join(parts)


def season(days: dict, pool: list[str], rng: random.Random, start: str = "2030-01-07",
           length: int = SEASON_DAYS) -> dict:
    """One synthetic season: whole weeks drawn from pool (week start dates), each copy renamed and moved in time."""
    out, s0 = {}, datetime.fromisoformat(start).date()
    for j in range((length + 6) // 7):
        src = datetime.fromisoformat(rng.choice(pool)).date()
        for k in range(7):
            n = 7 * j + k
            if n >= length:
                break
            d = s0 + timedelta(days=n)
            shift = d - (src + timedelta(days=k))
            out[d.isoformat()] = [{**m, "ticker": _rename(m["ticker"], j), "close_dt": m["close_dt"] + shift}
                                  for m in days.get((src + timedelta(days=k)).isoformat(), [])]
    return out


def seasons(days: dict, pool: list[str], n: int, seed: int, r: dict, goal: float, cash: float) -> list[dict]:
    """n bootstrapped seasons, scored like windows."""
    rng, rows = random.Random(seed), []
    for _ in range(n):
        sd = season(days, pool, rng)
        dates = sorted(sd)
        acct, curve = pb.run(sd, dates[0], dates[-1], cash, goal, r)
        stakes = [t["qty"] * t["price"] + t["fees"] for t in acct.s["trades"] if t["side"] == "buy"]
        rows.append({"after_tax": curve[-1][1] if curve else cash, "bets": len(stakes), "days": len(curve),
                     "stakes": stakes})
    return rows


_DAYS: dict = {}


def _init(path, start):
    global _DAYS
    _DAYS = pb.load(path)
    if start:
        _DAYS = {d: v for d, v in _DAYS.items() if d >= start}


def _one(job):
    label, r, goal, cash, step, window_days, split, n_seasons, seed = job
    days = prefilter(_DAYS, r)
    w = pb.windows(days, goal, cash, step=step, r=r, window_days=window_days, detail=True)
    rows = w["windows"]
    out = {"setting": label, "all": summarize(rows, cash),
           "before": summarize([x for x in rows if x["start"] < split], cash),
           "after": summarize([x for x in rows if x["start"] >= split], cash)}
    if n_seasons:
        wk = weeks(days)
        for part, pool in (("seasons_before", [x for x in wk if x < split]), ("seasons_after", [x for x in wk if x >= split])):
            out[part] = summarize(seasons(days, pool, n_seasons, seed, r, goal, cash), cash) if pool else {"windows": 0}
    return out


def fmt_seasons(row: dict) -> str:
    cells = []
    for part in ("seasons_before", "seasons_after"):
        a = row.get(part) or {"windows": 0}
        cells.append(" | | | | | |" if not a["windows"] else
                     f" {a['p_above_100k']:.0%} | {a['p_above_110k']:.0%} | ${a['median']:,} | {a['p_lose_half']:.0%} | "
                     f"{a['bets_per_day']:.2f} | ${a['mean_stake']:,} |")
    return f"| {row['setting']} |" + "".join(cells)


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
    ap.add_argument("--start", default=None, help="ignore history before this date (e.g. before the sports markets)")
    ap.add_argument("--split", default=SPLIT, help="in-sample before this date, out-of-sample from it")
    ap.add_argument("--seasons", type=int, default=0, help="bootstrapped 91-day seasons per half (0: off)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--band", action="append", choices=list(BANDS), help="only this price band (repeatable)")
    a = ap.parse_args(argv)

    days = pb.load(a.data)
    if a.start:
        days = {d: v for d, v in days.items() if d >= a.start}
    if not days:
        print(f"No Kalshi history at {a.data}: download the kalshi-data release first (scripts/get_kalshi_data.sh).")
        return 1
    dates = sorted(days)
    base = predict.rules()
    goal = base["goal"]
    print(f"History: {dates[0]} to {dates[-1]} ({len(dates)} days, {sum(len(v) for v in days.values()):,} market-days). "
          f"Windows: {a.window_days} days every {a.step}. Split at {a.split}.")
    if dates[0] >= a.split:
        print(f"  (history starts after {a.split}: no 'before' windows)")
    if a.seasons:
        wk = weeks(days)
        print(f"Season bootstrap: {a.seasons} seasons per half from {sum(x < a.split for x in wk)} weeks before and "
              f"{sum(x >= a.split for x in wk)} weeks from {a.split}.")
    jobs = []
    for label, band, sz, cap, bank in grid(a.quick, a.band):
        r, g = (base, None) if band is None else setting(base, band, sz, cap, bank)
        jobs.append((label, r, g or goal, a.cash, a.step, a.window_days, a.split, a.seasons, a.seed))
    if a.workers == 1:
        _DAYS.clear()
        _DAYS.update(days)
        out = [_one(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=a.workers or None, initializer=_init, initargs=(a.data, a.start)) as ex:
            out = list(ex.map(_one, jobs))

    print()
    print("| Setting | Windows (before/after) | P(>$100K) | P(>$110K) | Median | P(lose half) | Bets/day | Median stake | P(>$100K) before / after |")
    print("|---|---|---|---|---|---|---|---|---|")
    for row in out:
        print(fmt(row))
    if a.seasons:
        print()
        print("Bootstrapped 91-day seasons: in-sample weeks, then out-of-sample weeks")
        print("| Setting | P(>$100K) | P(>$110K) | Median | P(lose half) | Bets/day | Avg stake "
              "| P(>$100K) | P(>$110K) | Median | P(lose half) | Bets/day | Avg stake |")
        print("|---" * 13 + "|")
        for row in out:
            print(fmt_seasons(row))
    bm = out[0]["all"].get("median_stake", 0)
    print()
    print(f"Realism check: baseline median stake in this history ${bm:,} vs live practice ${LIVE_MEDIAN_STAKE:,} "
          f"(ratio {bm / LIVE_MEDIAN_STAKE:.2f}). Far below 1 means the history lacks the busy markets it bets live, "
          "and every result above is too optimistic about how little it risks.")

    od = Path(a.out)
    od.mkdir(parents=True, exist_ok=True)
    meta = {"history": [dates[0], dates[-1]], "window_days": a.window_days, "step": a.step, "split": a.split,
            "seasons": a.seasons, "seed": a.seed,
            "live_median_stake": LIVE_MEDIAN_STAKE, "baseline_median_stake": bm}
    (od / "results.json").write_text(json.dumps({"meta": meta, "rows": out}, indent=1))
    keys = ["windows", "p_above_100k", "p_above_110k", "median", "p_lose_half", "p_goal", "bets_per_day",
            "median_stake", "mean_stake"]
    with open(od / "results.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["setting", "part"] + keys)
        for row in out:
            for part in ("all", "before", "after", "seasons_before", "seasons_after"):
                if part not in row:
                    continue
                w.writerow([row["setting"], part] + [row[part].get(k, "") for k in keys])
    print(f"Saved {od / 'results.csv'} and {od / 'results.json'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
