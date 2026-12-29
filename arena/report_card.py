"""League practice report cards (owner approved, Control room P-20261226-3).

    python -m arena.report_card --site ../store/site [--season family-practice]

For each League player in the practice run: the result after tax, the gap to the S&P 500 since the player's own first
day, the best and worst day, and what their rules did (stops that fired, rebalances). Reads the site's per-player
detail files (curve and trades), so it needs no secrets. Prints JSON keyed by player id, never by nickname: the
nicknames and Claude's one plain tip per player are added on the owner's private League page, not here.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from . import calendar as cal

START = 100_000.0


def _day(t: str) -> str:
    return datetime.fromisoformat(t).astimezone(cal.ET).date().isoformat()


def daily_closes(curve: list) -> list[tuple[str, float]]:
    """The last after-tax value of each New York day, in order."""
    out: dict[str, float] = {}
    for pt in curve:
        out[_day(pt[0])] = float(pt[2])
    return sorted(out.items())


def _sp_at(sp_curve: list, t: str) -> float | None:
    """The S&P 500 account's after-tax value at time t (its last point at or before t)."""
    at = datetime.fromisoformat(t)
    prev = None
    for pt in sp_curve:
        if datetime.fromisoformat(pt[0]) > at:
            break
        prev = float(pt[2])
    return prev


def card(detail: dict, sp: dict, start: float = START) -> dict | None:
    curve = detail.get("curve") or []
    if not curve:
        return None
    days = daily_closes(curve)
    prev, moves = start, []
    for d, v in days:
        moves.append((d, v - prev, v / prev - 1 if prev else 0.0))
        prev = v
    end = days[-1][1]
    sp_curve = sp.get("curve") or []
    sp0, sp1 = _sp_at(sp_curve, curve[0][0]), (float(sp_curve[-1][2]) if sp_curve else None)
    sp_end = start * sp1 / sp0 if sp0 and sp1 else None   # $100,000 in the S&P 500 on the player's first day
    trades = detail.get("trades") or []
    stops = [t for t in trades if "stop" in (t.get("reason") or "")]
    best, worst = max(moves, key=lambda m: m[1]), min(moves, key=lambda m: m[1])
    day = lambda m: {"date": m[0], "dollars": round(m[1], 2), "pct": round(m[2], 4)}   # noqa: E731
    return {
        "first_day": days[0][0], "last_day": days[-1][0], "days": len(days),
        "after_tax": round(end, 2), "return_pct": round(end / start - 1, 4),
        "sp500_same_days": round(sp_end, 2) if sp_end else None,
        "vs_sp500": round(end - sp_end, 2) if sp_end else None,
        "best_day": day(best) if best[1] > 0 else None, "worst_day": day(worst) if worst[1] < 0 else None,
        "stops_fired": len(stops), "stopped": sorted({t["sym"] for t in stops}),
        "rebalances": len({_day(t["time"]) for t in trades if t.get("reason") == "rebalance"}),
    }


def build(site: Path, season: str = "family-practice") -> dict:
    folder = Path(site) / season
    sp = json.loads((folder / "sp500.json").read_text()) if (folder / "sp500.json").exists() else {}
    out = {}
    for f in sorted(folder.glob("p[0-9][0-9].json")):
        c = card(json.loads(f.read_text()), sp)
        if c:
            out[f.stem] = c
    return out


def main(argv: list[str]) -> None:
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip().splitlines()[2].strip())   # the usage line
        return
    site = Path(argv[argv.index("--site") + 1]) if "--site" in argv else Path("site")
    season = argv[argv.index("--season") + 1] if "--season" in argv else "family-practice"
    print(json.dumps(build(site, season), indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
