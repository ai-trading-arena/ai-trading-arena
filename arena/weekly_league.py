"""The week in The League, as numbers for Claude's weekly family-chat summary (owner, Dec 26; backlog S1).

    python -m arena.weekly_league --site ../store/site [--season family-practice] [--start 2026-12-28] [--end 2027-01-01]

For each League player (by id): value at the end of the week, the week's change in dollars and percent, the change
since joining, the gap to the S&P 500 over the same days, the rank now and at the start of the week, and the stops
that fired. Plus the week's story lines: the top mover, the biggest drop, the closest race, the Hype Hunter vs The
Kneecapper hit-list rivalry (p06 shorts the stocks p04 owns), and the best and worst AI bot of the week. The week runs
from the last close before `start` to the last close on or before `end` (default: the 7 days ending on the newest
close). Ids only: Claude adds nicknames and the jokes when writing the message.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

from .report_card import START, _day, daily_closes

RIVALS = ("p04", "p06")   # The Kneecapper owns the five stocks Hype Hunter shorts (owner's League notes, Dec 26)


def _prev(d: str) -> str:
    return (date.fromisoformat(d) - timedelta(days=1)).isoformat()


def _value_on_or_before(days: list[tuple[str, float]], d: str, default: float | None = None) -> float | None:
    v = default
    for day, x in days:
        if day > d:
            break
        v = x
    return v


def _series(folder: Path, cid: str) -> tuple[list[tuple[str, float]], list]:
    f = folder / f"{cid}.json"
    if not f.exists():
        return [], []
    d = json.loads(f.read_text())
    return daily_closes(d.get("curve") or []), d.get("trades") or []


def week(site: Path, season: str = "family-practice", start: str | None = None, end: str | None = None,
         bots_season: str | None = None) -> dict:
    folder = Path(site) / season
    ids = sorted(f.stem for f in folder.glob("p[0-9][0-9].json"))
    sp_days, _ = _series(folder, "sp500")
    every = sorted({d for cid in ids for d, _ in _series(folder, cid)[0]} | {d for d, _ in sp_days})
    if not every:
        return {"season": season, "players": {}}
    end = end or every[-1]
    start = start or (date.fromisoformat(end) - timedelta(days=6)).isoformat()
    before = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
    sp0, sp1 = _value_on_or_before(sp_days, before, START), _value_on_or_before(sp_days, end)
    players = {}
    for cid in ids:
        days, trades = _series(folder, cid)
        if not days:
            continue
        v1 = _value_on_or_before(days, end)
        v0 = _value_on_or_before(days, before, START)   # joined during the week: the week starts from $100,000
        joined = days[0][0]
        # The S&P 500 over the same days: from the close before the week, or before the player's first day.
        sp_from = _value_on_or_before(sp_days, before if joined <= before else _prev(joined), START)
        sp_week = (sp1 / sp_from - 1) if sp_from and sp1 else None
        stops = [t for t in trades if "stop" in (t.get("reason") or "") and start <= _day(t["time"]) <= end]
        players[cid] = {
            "joined": joined, "new_this_week": joined >= start,
            "value": round(v1, 2), "week_dollars": round(v1 - v0, 2), "week_pct": round(v1 / v0 - 1, 4),
            "since_joining_pct": round(v1 / START - 1, 4),
            "vs_sp500_week": round(v1 - v0 * (1 + sp_week), 2) if sp_week is not None else None,
            "stops": [{"sym": t["sym"], "day": _day(t["time"]), "rule": t.get("reason")} for t in stops],
            "_v0": v0,
        }
    rank_now = sorted(players, key=lambda k: -players[k]["value"])
    rank_then = sorted(players, key=lambda k: -players[k]["_v0"])
    for k, p in players.items():
        p["rank"], p["rank_last_week"] = rank_now.index(k) + 1, (None if p["new_this_week"] else rank_then.index(k) + 1)
        p.pop("_v0")
    out = {"season": season, "week": {"from": start, "to": end},
           "sp500_week_pct": round(sp1 / sp0 - 1, 4) if sp0 and sp1 else None, "players": players}
    if players:
        mv = sorted(players, key=lambda k: -players[k]["week_dollars"])
        out["top_mover"], out["biggest_drop"] = mv[0], (mv[-1] if players[mv[-1]]["week_dollars"] < 0 else None)
        gaps = [(rank_now[i], rank_now[i + 1], players[rank_now[i]]["value"] - players[rank_now[i + 1]]["value"])
                for i in range(len(rank_now) - 1)]
        if gaps:
            a, b, g = min(gaps, key=lambda x: x[2])
            out["closest_race"] = {"ahead": a, "behind": b, "gap": round(g, 2)}
        out["beat_sp500_this_week"] = sorted(k for k, p in players.items() if (p["vs_sp500_week"] or 0) > 0)
    if all(r in players for r in RIVALS):
        out["rivalry"] = {r: players[r]["week_dollars"] for r in RIVALS}
    if bots_season:
        out["bots"] = _bots_week(Path(site) / bots_season, start, end)
    return out


def _bots_week(folder: Path, start: str, end: str) -> dict:
    before = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
    res = {}
    for f in sorted(folder.glob("*.json")):
        if f.stem == "sp500":
            continue
        days, _ = _series(folder, f.stem)
        v0, v1 = _value_on_or_before(days, before, START), _value_on_or_before(days, end)
        if v0 and v1:
            res[f.stem] = round(v1 / v0 - 1, 4)
    if not res:
        return {}
    order = sorted(res, key=lambda k: -res[k])
    return {"week_pct": res, "best": order[0], "worst": order[-1]}


def main(argv: list[str]) -> None:
    arg = lambda f, d=None: argv[argv.index(f) + 1] if f in argv else d   # noqa: E731
    print(json.dumps(week(Path(arg("--site", "site")), arg("--season", "family-practice"), arg("--start"), arg("--end"),
                          arg("--bots", "rehearsal")), indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
