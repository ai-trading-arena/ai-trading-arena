"""Crystal Ball backtest on settled Kalshi markets (data/kalshi/kalshi_daily.csv.gz).

Each day the bot sees that day's closing bid/ask and volume for markets still open,
places bold-play bets with the same code it uses live, and collects $1 or $0 when
each market settles. Windows are 91 calendar days (the length of the season),
started every 7 days. Prediction-market history only starts around 2021, so there
are fewer windows than for the stock bots.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .predict import EventAccount, decide, rules

DATA = config.DATA_DIR / "kalshi" / "kalshi_daily.csv.gz"
WINDOW_DAYS = 91


def load(path=None) -> dict:
    """Market days keyed by date. Empty (no crash) when the history file is missing or came down empty."""
    f = DATA if path is None else Path(path)
    if not f.exists() or f.stat().st_size < 64:
        return {}
    try:
        df = pd.read_csv(f)
    except pd.errors.EmptyDataError:
        return {}
    if df.empty:
        return {}
    df["close_dt"] = pd.to_datetime(df["close_time"], utc=True)
    df = df.dropna(subset=["yes_bid", "yes_ask"])
    days = {}
    for d, g in df.groupby("date"):
        days[d] = [{"ticker": r.ticker, "title": r.title, "subtitle": "", "category": r.category,
                    "yes_bid": r.yes_bid, "yes_ask": r.yes_ask, "volume_24h": r.volume,
                    "close_time": r.close_time, "close_dt": r.close_dt.to_pydatetime(), "result": r.result}
                   for r in g.itertuples()]
    return days


def run(days: dict, start: str, end: str, cash: float, goal: float, r: dict) -> tuple[EventAccount, list]:
    acct, results, curve = EventAccount(cash), {}, []
    d = datetime.fromisoformat(start).date()
    last = datetime.fromisoformat(end).date()
    while d <= last:
        key = d.isoformat()
        now = datetime.combine(d, time(21, 0), tzinfo=timezone.utc)   # end-of-day quotes
        today = days.get(key, [])
        for m in today:
            results[m["ticker"]] = (m["result"], m["close_dt"])
        prices = {}
        for pkey in list(acct.s["positions"]):
            t, side = pkey.split(":")
            res = results.get(t)
            if res and res[1] <= now:
                acct.settle(pkey, res[0] == side, key)
        for m in today:
            for side in ("yes", "no"):
                if f"{m['ticker']}:{side}" in acct.s["positions"]:
                    prices[f"{m['ticker']}:{side}"] = m["yes_bid"] if side == "yes" else 1 - m["yes_ask"]
        acct.mark(prices)
        decide(acct, today, now, goal, key, r)
        curve.append((key, acct.after_tax()[0]))
        if acct.s["busted"]:
            break
        d += timedelta(days=1)
    # Anything still open at the end is valued at its last price (already marked).
    return acct, curve


def windows(days: dict, goal: float, cash: float = 100_000, step: int = 7, r: dict | None = None,
            window_days: int = WINDOW_DAYS, detail: bool = False) -> dict:
    """Rolling windows of window_days, started every step days. r overrides the rules; detail adds each window's bet
    count, days and stakes (scripts/crystal_experiments.py), left out of the official results file to keep it small."""
    r = r or rules()
    dates = sorted(days)
    first, last = datetime.fromisoformat(dates[0]).date(), datetime.fromisoformat(dates[-1]).date()
    res, s = [], first
    while s + timedelta(days=window_days) <= last:
        acct, curve = run(days, s.isoformat(), (s + timedelta(days=window_days - 1)).isoformat(), cash, goal, r)
        at = curve[-1][1] if curve else cash
        eq = np.array([c[1] for c in curve] or [cash])
        res.append({"start": s.isoformat(), "end": curve[-1][0] if curve else s.isoformat(), "after_tax": round(at, 2),
                    "pretax": round(acct.equity(), 2), "min_equity": round(float(eq.min()), 2),
                    "trades": len(acct.s["trades"]), "costs": round(sum(acct.s["costs"].values()), 2)})
        if detail:
            stakes = [t["qty"] * t["price"] + t["fees"] for t in acct.s["trades"] if t["side"] == "buy"]
            res[-1].update(bets=len(stakes), days=len(curve), stakes=[round(x, 2) for x in stakes])
        s += timedelta(days=step)
    at = np.array([w["after_tax"] for w in res])
    if not len(at):
        return {"n": 0, "windows": []}
    return {"n": len(res), "hit_goal": round(float(np.mean(at >= goal)), 4), "lose_half": round(float(np.mean(at <= cash * .5)), 4),
            "wipeout": round(float(np.mean(np.array([w["min_equity"] for w in res]) <= cash * .05)), 4),
            "profit": round(float(np.mean(at > cash)), 4), "median": round(float(np.median(at)), 2),
            "p10": round(float(np.percentile(at, 10)), 2), "p90": round(float(np.percentile(at, 90)), 2),
            "best": round(float(at.max()), 2), "worst": round(float(at.min()), 2),
            "avg_trades": round(float(np.mean([w["trades"] for w in res])), 1), "windows": res}


def full_run(days: dict, goal: float, cash: float = 100_000) -> dict:
    dates = sorted(days)
    acct, curve = run(days, dates[0], dates[-1], cash, goal, rules())
    eq = np.array([c[1] for c in curve])
    years = max(len(curve) / 365, 1 / 365)
    cagr = (eq[-1] / cash) ** (1 / years) - 1 if eq[-1] > 0 else -1.0
    peak = np.maximum.accumulate(eq)
    return {"start": dates[0], "end": curve[-1][0], "final": round(float(eq[-1]), 2), "cagr": round(float(cagr), 4),
            "max_dd": round(float(np.min(eq / peak - 1)), 4), "busted": acct.s["busted"],
            "curve": [[d, round(v, 2)] for d, v in curve[::max(1, len(curve) // 600)]]}
