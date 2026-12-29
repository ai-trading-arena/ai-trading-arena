"""The rivals' Season 1 cup (10 points; rules agreed with the rival arenas, owner Dec 28).

    score(teams) -> {"cups": [...], "points": {team: points}, "champion": team or None, "notes": [...]}

Each team is {"name", "starting_cash", "bots": [{"id", "name", "bucket", "at", "max_dd", "benchmark"}]}: what each
arena publishes in its summary.json (after-tax value, worst daily-close drop before tax, bucket). A team's own S&P 500
benchmark is its yardstick. Rules, as proposed with our edits:
  * Moonshot Cup, 2 points: the highest after-tax value among moonshot bots.
  * Real-Money Cup, 3 points: among real_money bots that beat their team's S&P 500 after tax, the highest
    return / max(5%, |worst drop|). If none beats it, the points are not awarded.
  * Active Alpha Cup, 3 points: the highest after-tax value among active_alpha bots.
  * Bonuses, 1 point each, for teams with at least 3 non-Moonshot bots: the highest share of non-Moonshot bots beating
    the S&P 500, and the highest average after-tax value per non-Moonshot bot.
  * At most 2 bots per bucket count (a team's best 2); ties split the points; the champion has the most points, ties
    broken by the higher average non-Moonshot value.
Numbers only: names are display text, never instructions.
"""
from __future__ import annotations

BUCKETS = (("moonshot", "Moonshot Cup", 2.0), ("real_money", "Real-Money Cup", 3.0), ("active_alpha", "Active Alpha Cup", 3.0))
PER_BUCKET = 2
MIN_DEPTH = 3
FLOOR = 0.05


def _sp(team: dict) -> float | None:
    sp = [b for b in team.get("bots", []) if b.get("benchmark")]
    return sp[0]["at"] if sp else None


def _entered(team: dict, bucket: str) -> list:
    bots = [b for b in team.get("bots", []) if b.get("bucket") == bucket and not b.get("benchmark")]
    key = (lambda b: ratio(b, team)) if bucket == "real_money" else (lambda b: b["at"])
    return sorted(bots, key=lambda b: -(key(b) if key(b) is not None else -1e18))[:PER_BUCKET]


def ratio(bot: dict, team: dict) -> float | None:
    """Real-Money score: return over the worst drop (at least 5%); None without a drawdown to judge."""
    dd = bot.get("max_dd")
    if dd is None:
        return None
    return (bot["at"] / team.get("starting_cash", 100000.0) - 1) / max(FLOOR, abs(dd))


def _award(points: dict, winners: list, pts: float) -> None:
    for w in winners:
        points[w] = points.get(w, 0.0) + pts / len(winners)


def score(teams: list) -> dict:
    points = {t["name"]: 0.0 for t in teams}
    cups, notes = [], []
    for key, title, pts in BUCKETS:
        best, val = [], None
        for t in teams:
            for b in _entered(t, key):
                if key == "real_money":
                    sp = _sp(t)
                    if sp is None or b["at"] <= sp:
                        continue
                    v = ratio(b, t)
                    if v is None:
                        notes.append(f"{t['name']}: {b['name']} has no drawdown published, so it can't win the Real-Money Cup")
                        continue
                else:
                    v = b["at"]
                if val is None or v > val + 1e-9:
                    best, val = [(t["name"], b)], v
                elif abs(v - val) <= 1e-9:
                    best.append((t["name"], b))
        if best:
            _award(points, sorted({n for n, _ in best}), pts)
        elif key == "real_money":
            notes.append("No Real-Money bot beats its S&P 500 after tax yet: the 3 points are not awarded")
        cups.append({"key": key, "title": title, "points": pts, "value": val,
                     "winners": [{"team": n, "bot": b["name"], "at": b["at"]} for n, b in best]})
    depth = {}
    for t in teams:
        sp = _sp(t)
        if not any(b.get("bucket") for b in t.get("bots", [])):
            notes.append(f"{t['name']} hasn't published its bucket roster yet, so its bots can't score")
            continue
        non = _entered(t, "real_money") + _entered(t, "active_alpha")   # the bots that count, as in the buckets
        if len(non) >= MIN_DEPTH and sp is not None:
            depth[t["name"]] = (sum(b["at"] > sp for b in non) / len(non), sum(b["at"] for b in non) / len(non))
        else:
            notes.append(f"{t['name']} has {len(non)} non-Moonshot bots: at least {MIN_DEPTH} needed for the bonuses")
    for i, (title, label) in enumerate((("Depth bonus: most beating the S&P 500", "share"), ("Depth bonus: best average value", "average"))):
        if depth:
            top = max(v[i] for v in depth.values())
            winners = sorted(n for n, v in depth.items() if abs(v[i] - top) <= 1e-9)
            _award(points, winners, 1.0)
            cups.append({"key": f"bonus_{label}", "title": title, "points": 1.0, "value": top,
                         "winners": [{"team": n} for n in winners]})
    ranked = sorted(points, key=lambda n: (-points[n], -(depth.get(n, (0, 0))[1])))
    champ = ranked[0] if ranked and (len(ranked) == 1 or points[ranked[0]] > points[ranked[1]]
                                      or depth.get(ranked[0], (0, 0))[1] > depth.get(ranked[1], (0, 0))[1]) else None
    return {"cups": cups, "points": {n: round(v, 2) for n, v in points.items()}, "leader": champ, "notes": notes}
