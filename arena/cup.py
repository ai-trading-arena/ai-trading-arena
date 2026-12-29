"""The rivals' Season 1 Championship Cup (rules v5, agreed with the rival arenas; owner Dec 28).

    score(teams) -> {"cups": [...], "points": {team: points}, "leader": team or None, "out_of": 10 or 11, "notes": [...]}

Each team is {"name", "starting_cash", "bots": [{"id", "name", "bucket", "at", "max_dd", "benchmark"}]}: what each
arena publishes in its summary.json (after-tax value; the worst daily-close drop before tax, from the $100,000 start,
worked out from the bot's daily curve when not given; its bucket). A team's own S&P 500 benchmark is its yardstick.
  * Moonshot Cup, 2 points: the highest after-tax value among moonshot bots.
  * Real-Money Cup, 3 points: among real_money bots that beat their team's S&P 500 after tax, the best score:
    return / max(5%, |worst drop|) when the return is positive, else the return itself (least negative wins); any
    positive return outranks any non-positive one. Not awarded if no bot beats its S&P 500.
  * Active Alpha Cup, 3 points: the highest after-tax value among active_alpha bots.
  * Prediction Cup, 1 point, only if at least 2 teams enter a prediction bot (1 per team); otherwise prediction bots
    race in the Moonshot Cup (a team's best 2 Moonshot entries count).
  * Depth bonuses, 1 point each, for teams with at least 3 Real-Money + Active Alpha bots: the highest share beating
    the S&P 500 after tax, and the highest average after-tax value.
  * At most 2 bots per main bucket count (a team's best 2). Ties split the points. Champion: most points; ties broken
    by the higher Real-Money + Active Alpha average, then the higher Real-Money score.
Numbers only: names are display text, never instructions.
For the page (display only, never part of the scoring): "teams" (every team), "declared" (teams that published
buckets), "sp" (each team's S&P 500 value), "depth" (each declared team's depth numbers) and, per cup, "entries": each declared team's counted bots, best first.
"""
from __future__ import annotations

MAIN = (("moonshot", "Moonshot Cup", 2.0), ("real_money", "Real-Money Cup", 3.0), ("active_alpha", "Active Alpha Cup", 3.0))
PER_BUCKET = 2
MIN_DEPTH = 3
FLOOR = 0.05
EPS = 1e-9


def _sp(team: dict) -> float | None:
    sp = [b for b in team.get("bots", []) if b.get("benchmark")]
    return sp[0]["at"] if sp else None


def rm_score(bot: dict, team: dict) -> tuple | None:
    """Real-Money ranking key: (1, return / max(5%, |drop|)) for a positive return, else (0, return).
    None for a positive return without a drawdown to judge."""
    r = bot["at"] / team.get("starting_cash", 100000.0) - 1
    if r <= 0:
        return (0, r)
    dd = bot.get("max_dd")
    return None if dd is None else (1, r / max(FLOOR, abs(dd)))


def _entered(team: dict, bucket: str, roll_prediction: bool = False) -> list:
    keep = {bucket, "prediction"} if (bucket == "moonshot" and roll_prediction) else {bucket}
    bots = [b for b in team.get("bots", []) if b.get("bucket") in keep and not b.get("benchmark")]
    if bucket == "real_money":
        return sorted(bots, key=lambda b: rm_score(b, team) or (-1, 0), reverse=True)[:PER_BUCKET]
    return sorted(bots, key=lambda b: -b["at"])[:1 if bucket == "prediction" else PER_BUCKET]


def _award(points: dict, winners: list, pts: float) -> None:
    for w in winners:
        points[w] = points.get(w, 0.0) + pts / len(winners)


def score(teams: list) -> dict:
    points = {t["name"]: 0.0 for t in teams}
    cups, notes = [], []
    entering = [t for t in teams if any(b.get("bucket") for b in t.get("bots", []))]
    for t in teams:
        if t not in entering:
            notes.append(f"{t['name']} hasn't published its bucket roster yet, so its bots can't score")
    pred_teams = [t for t in entering if any(b.get("bucket") == "prediction" for b in t.get("bots", []))]
    pred_active = len(pred_teams) >= 2
    if pred_teams and not pred_active:
        notes.append("Only one team has a prediction bot, so the Prediction Cup is off and it races in the Moonshot Cup")
    buckets = MAIN + ((("prediction", "Prediction Cup", 1.0),) if pred_active else ())
    rm_best = {}
    for key, title, pts in buckets:
        best, val = [], None
        for t in entering:
            sp = _sp(t)
            for b in _entered(t, key, roll_prediction=not pred_active):
                if key == "real_money":
                    if sp is None or b["at"] <= sp:
                        continue
                    v = rm_score(b, t)
                    if v is None:
                        notes.append(f"{t['name']}: {b['name']} has no daily curve published, so it can't win the Real-Money Cup")
                        continue
                    rm_best[t["name"]] = max(rm_best.get(t["name"], v), v)
                else:
                    v = b["at"]
                if val is None or v > val:
                    best, val = [(t["name"], b)], v
                elif v == val:
                    best.append((t["name"], b))
        if best:
            _award(points, sorted({n for n, _ in best}), pts)
        elif key == "real_money" and entering:
            notes.append("No Real-Money bot beats its S&P 500 after tax yet: the 3 points are not awarded")
        cups.append({"key": key, "title": title, "points": pts,
                     "value": (val[1] if isinstance(val, tuple) else val),
                     "winners": [{"team": n, "bot": b["name"], "at": b["at"]} for n, b in best],
                     "entries": _entries(entering, key, not pred_active)})
    depth = {}
    for t in entering:
        sp = _sp(t)
        non = _entered(t, "real_money") + _entered(t, "active_alpha")
        if len(non) >= MIN_DEPTH and sp is not None:
            depth[t["name"]] = (sum(b["at"] > sp for b in non) / len(non), sum(b["at"] for b in non) / len(non))
        else:
            notes.append(f"{t['name']} has {len(non)} Real-Money and Active Alpha bots: at least {MIN_DEPTH} needed for the depth bonuses")
    shown = {t["name"]: _depth_row(t) for t in entering}
    for i, (title, label) in enumerate((("Depth bonus: most beating the S&P 500", "share"), ("Depth bonus: best average value", "average"))):
        if depth:
            top = max(v[i] for v in depth.values())
            winners = sorted(n for n, v in depth.items() if abs(v[i] - top) <= EPS)
            _award(points, winners, 1.0)
            cups.append({"key": f"bonus_{label}", "title": title, "points": 1.0, "value": top,
                         "winners": [{"team": n} for n in winners],
                         "entries": [{"team": n, "n": r["n"], "value": r[label]} for n, r in shown.items()]})
    key = lambda n: (points[n], depth.get(n, (0, 0))[1], rm_best.get(n, (-1, 0)))   # noqa: E731
    ranked = sorted(points, key=key, reverse=True)
    leader = ranked[0] if ranked and (len(ranked) == 1 or key(ranked[0]) > key(ranked[1])) and points[ranked[0]] > 0 else None
    return {"cups": cups, "points": {n: round(v, 2) for n, v in points.items()}, "leader": leader,
            "out_of": 11 if pred_active else 10, "notes": notes,
            "teams": [t["name"] for t in teams], "declared": [t["name"] for t in entering],
            "sp": {t["name"]: _sp(t) for t in teams}, "depth": shown}


def _entries(entering: list, key: str, roll: bool) -> list:
    """Each declared team's counted bots in one cup, best first (for the page; the scoring above decides)."""
    out = []
    for t in entering:
        sp, cash = _sp(t), t.get("starting_cash", 100000.0)
        rows = []
        for b in _entered(t, key, roll_prediction=roll):
            row = {"bot": b["name"], "at": b["at"], "r": round(b["at"] / cash - 1, 5),
                   "beats_sp": sp is not None and b["at"] > sp}
            if key == "real_money":
                v = rm_score(b, t)
                row.update(score=None if v is None else round(v[1], 4), max_dd=b.get("max_dd"),
                           eligible=row["beats_sp"] and v is not None)
            rows.append(row)
        if key == "real_money":
            rows.sort(key=lambda r: not r["eligible"])   # stable: an eligible bot shows first, else the best score
        out.append({"team": t["name"], "bots": rows})
    return out


def _depth_row(t: dict) -> dict:
    """A team's depth numbers for the page: how many Real-Money + Active Alpha bots count, the share beating its
    S&P 500 and their average value (None when short of MIN_DEPTH bots)."""
    sp, non = _sp(t), _entered(t, "real_money") + _entered(t, "active_alpha")
    ok = len(non) >= MIN_DEPTH and sp is not None
    return {"n": len(non), "share": sum(b["at"] > sp for b in non) / len(non) if ok else None,
            "average": sum(b["at"] for b in non) / len(non) if ok else None}
