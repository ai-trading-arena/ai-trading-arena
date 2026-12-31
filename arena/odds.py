"""Odds to reach the goal from here, Kalshi style: one probability per bot, refreshed nightly.

For each bot with a goal, look at every historical stretch as long as the days left in the
season and ask how often the bot's own strategy grew money by at least what it still needs
(goal / current value after tax). Before the season this equals its backtest hit rate.
Writes data/backtest/odds.json for the dashboard.

Bots with a trailing stop are replayed with stops also checked against each day's low (the backtest's
--intraday-stops variant), because the live tick checks stops every 15 minutes, not just at the open: checking only
at the open made Tempo's (then Steady's) odds about a point too high (research/11-intraday-stops.md, Dec 22). The official
backtest (results.json) still checks stops at the open only; only these odds use the day low.

    STORE_DIR=store python -m arena.odds
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from datetime import datetime

import numpy as np

from . import calendar as cal, config, season as seasons, store
from .backtest import Sim, after_tax_value, windows
from .broker import Account
from .data import load_panel


def trading_days_left(s: dict, now: datetime) -> int:
    start = max(now, s["start_dt"])
    days = np.busday_count(start.date().isoformat(), s["end_dt"].date().isoformat())
    return int(max(5, min(63, days)))


def has_stop(p: dict) -> bool:
    """True if the strategy has a trailing (or below-purchase) stop: those odds check stops against the day's low."""
    return p.get("trailing_stop", 1.0) < 1.0


def goal_odds(panel, p: dict, rules: dict | None, need: float, left: int, step: int = 5,
              intraday: bool | None = None) -> dict:
    """Share of past `left`-day stretches in which the strategy grew money by at least `need` times, after tax.
    Same rules as live, including banking the goal, scaled to what it still needs. `intraday` (default: whether
    the bot has a stop) checks stops against each day's low too; False is the open-only check, for comparison."""
    intraday = has_stop(p) if intraday is None else intraday
    w = windows(Sim(panel, p, rules, intraday_stops=intraday), 100_000 * need, 100_000, step=step, length=left)["windows"]
    mult = np.array([x["after_tax"] / 100_000 for x in w])
    return {"p": round(float(np.mean(mult >= need)), 4), "need": round(need - 1, 4), "n": len(w), "intraday_stops": intraday}


def odds_season(now: datetime) -> dict:
    """The bots' official season that is live now, or else the next one (the last one once all have ended)."""
    official = [x for x in seasons.all_seasons() if x.get("mode") == "official"]
    ahead = [x for x in official if x["end_dt"] >= now]
    return min(ahead, key=lambda x: x["start_dt"]) if ahead else max(official, key=lambda x: x["end_dt"])


def main() -> None:
    warnings.filterwarnings("ignore")
    t0 = time.time()
    now = datetime.now(cal.ET)
    # Goal odds are about the bots' official season (live, or the next one): never the practice run or The League,
    # whose players have no bot strategy (this picked the League practice run on Dec 21 and published no odds).
    s = odds_season(now)
    left = trading_days_left(s, now)
    strat = config.strategies()
    panel, panel_ins = load_panel(), None
    # "stops": how stops were checked in these replays ("day_low" for bots with a stop, see goal_odds).
    out = {"generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "season": s["id"], "days_left": left,
           "stops": "day_low", "bots": {}}
    for cid, comp in seasons.competitors(s).items():
        goal, p = comp.get("goal"), strat[comp["strategy"]]
        if not goal or p.get("type") in ("prediction", "claude_pick", "buy_hold"):
            continue
        st = store.load_state(s["id"], cid)
        value = after_tax_value(Account(state=st))[0] if st and st.get("kind") != "event" else s["starting_cash"]
        if value >= goal:
            out["bots"][cid] = {"p": 1.0, "need": 0.0, "value": round(value, 2)}
            continue
        if p.get("type") == "insider":
            panel_ins = panel_ins or load_panel(insiders=True)
        need = goal / value
        o = goal_odds(panel_ins if p.get("type") == "insider" else panel, p, s.get("rules"), need, left)
        out["bots"][cid] = {"p": o["p"], "need": o["need"], "value": round(value, 2), "n": o["n"],
                            "intraday_stops": o["intraday_stops"]}
        how = "stops checked at the day low" if o["intraday_stops"] else "no stop"
        print(f"{cid}: {o['p']:.1%} chance to grow {need - 1:+.1%} in {left} trading days ({how})")
    path = config.DATA_DIR / "backtest" / "odds.json"
    path.write_text(json.dumps(out, separators=(",", ":")))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):
        print(__doc__)  # usage only: never run the job or rewrite odds.json
    else:
        main()
