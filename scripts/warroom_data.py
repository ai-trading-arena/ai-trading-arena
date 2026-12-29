"""Numbers for the owner's private war room page (a claude.ai dashboard, not part of the public site).

    python scripts/warroom_data.py <site JSON folder> <out folder>

Reads summary.json, rivals.json and rivals_history.json (what arena.site writes) and writes:
  cup.csv     each cup x team x entry (best 2 per bucket), its metric, who leads, points held
  bots.csv    every bot on both teams: bucket, value, return, gap to its team's S&P 500, worst drop, holdings
  curve.csv   daily after-tax closes: ours from each bot's daily curve, rivals' as one point per fetch
              (rival rows already in <out>/curve.csv are kept, so the rival history grows each run)
  record.csv  each team's average and best return by day (rivals_history.json)
  meta.csv    as-of time, season dates, points on offer, leader

Numbers only. The war room's insights, watch list and ideas live in a separate notes file that is not in the repo.
A rival's buckets are the ones it declares (Zero-Day Alpha did on Dec 29); only a bot without one is guessed from
its slot and marked "assumed". Its
scoreboard has no daily curve, so its worst drops are unknown; for the Real-Money score they are taken at the 5%
floor (the best case for them, marked "assumed floor").
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from arena import cup  # noqa: E402

SEASON = "rehearsal"            # the practice run until Jan 3; switch to "season-1" on Jan 4
OFFICIAL = "season-1"
GUESS = {"moonshot": "moonshot", "aggressive": "active_alpha", "steady": "active_alpha",
         "cautious": "real_money", "crystal": "prediction"}
START = 100000.0


def _write(path: Path, rows: list, cols: list) -> None:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _r(v, n=4):
    return None if v is None else round(v, n)


def _holdings(c: dict) -> tuple[str, int]:
    pos = sorted(c.get("positions") or [], key=lambda p: -abs(p.get("weight") or 0))
    parts = []
    for p in pos[:3]:
        sym = str(p.get("sym", ""))
        sym = sym if len(sym) <= 42 else sym[:40] + "..."
        parts.append(f"{sym} {round(100 * (p.get('weight') or 0))}%")
    return "; ".join(parts) or "All cash", len(pos)


def rm_metric(bot: dict, start: float) -> float | None:
    k = cup.rm_score(bot, {"starting_cash": start})
    return None if k is None else round(k[1], 4)


def build(site: Path, out: Path) -> dict:
    S = json.loads((site / "summary.json").read_text())
    R = json.loads((site / "rivals.json").read_text()) if (site / "rivals.json").exists() else {}
    H = json.loads((site / "rivals_history.json").read_text()) if (site / "rivals_history.json").exists() else []
    seasons = {x["id"]: x for x in S["seasons"]}
    season = seasons[SEASON]
    us = S.get("team_name") or "Opus Capital"

    teams, bots = [], []
    comp = season["competitors"]
    sp_us = next(c["after_tax"] for c in comp if c["benchmark"])
    ours = {"name": us, "starting_cash": season.get("starting_cash", START), "bots": []}
    for c in comp:
        b = c.get("bucket")
        hold, npos = _holdings(c)
        bots.append({"team": us, "bot": c["name"], "id": c["id"],
                     "bucket": b or ("yardstick" if c["benchmark"] else "house"),
                     "bucket_source": "declared" if b else "", "value": round(c["after_tax"], 2),
                     "ret": _r(c["after_tax"] / START - 1), "vs_sp": _r((c["after_tax"] - sp_us) / START),
                     "max_dd": _r(c.get("max_dd"), 5), "dd_source": "daily curve" if c.get("max_dd") is not None else "",
                     "today": _r(c.get("day_change")), "holdings": hold, "positions": npos,
                     "cash_share": _r(c["cash"] / c["equity"]) if c.get("equity") else None,
                     "goal": c.get("goal"), "trades": c.get("n_trades")})
        ours["bots"].append({"id": c["id"], "name": c["name"], "bucket": b, "at": c["after_tax"],
                             "max_dd": c.get("max_dd"), "benchmark": c["benchmark"]})
    teams.append(ours)

    # rival scoreboards are fetched at each tick: date them by the market day our own closes use
    rival_date = ((S.get("market_day") or {}).get("today") or {}).get("date") or (R.get("fetched_at") or "")[:10]
    rival_pts = []
    for t in R.get("teams", []):
        name = "Zero-Day Alpha" if t["name"] in ("Gemini", "Zero-Day Alpha") else t["name"]
        start = t.get("starting_cash", START)
        tm = {"name": name, "starting_cash": start, "bots": []}
        sp = next((b["at"] for b in t["bots"] if b.get("benchmark")), None)
        for b in t["bots"]:
            bk = b.get("bucket") or GUESS.get(b.get("slot"))
            dd = b.get("max_dd")
            dd_src = "published" if dd is not None else ""
            if dd is None and bk == "real_money":
                dd, dd_src = 0.0, "assumed floor"
            bots.append({"team": name, "bot": b["name"], "id": b["id"],
                         "bucket": bk or ("yardstick" if b.get("benchmark") else "house"),
                         "bucket_source": "declared" if b.get("bucket") else ("assumed" if bk else ""),
                         "value": round(b["at"], 2), "ret": _r(b["at"] / start - 1),
                         "vs_sp": _r((b["at"] - sp) / start) if sp else None,
                         "max_dd": _r(dd, 5) if dd_src == "published" else None, "dd_source": dd_src,
                         "today": None, "holdings": "", "positions": None, "cash_share": None, "goal": None, "trades": None})
            tm["bots"].append({"id": b["id"], "name": b["name"], "bucket": bk, "at": b["at"], "max_dd": dd,
                               "benchmark": b.get("benchmark", False)})
            if rival_date:
                rival_pts.append({"date": rival_date, "team": name, "bot": b["name"], "bucket": bk or "", "value": round(b["at"], 2),
                                  "id": b["id"]})
        teams.append(tm)
    for n in S.get("rivals_pending", []):
        teams.append({"name": n, "starting_cash": START, "bots": []})

    res = cup.score(teams)
    pred_on = any(c["key"] == "prediction" for c in res["cups"])
    rows = []
    for c in res["cups"]:
        key = c["key"]
        winners = {w["team"] for w in c["winners"]}
        share = c["points"] / max(1, len(winners))
        for t in teams:
            won = t["name"] in winners
            base = {"cup_key": key, "cup": c["title"], "points": c["points"], "team": t["name"],
                    "winning": "yes" if won else "no", "points_now": round(share, 2) if won else 0}
            if key.startswith("bonus"):
                sp = cup._sp(t)
                non = cup._entered(t, "real_money") + cup._entered(t, "active_alpha")
                ok = len(non) >= cup.MIN_DEPTH and sp is not None
                if key == "bonus_share":
                    m = sum(b["at"] > sp for b in non) / len(non) if ok else None
                else:
                    m = sum(b["at"] for b in non) / len(non) if ok else None
                rows.append({**base, "rank": 1, "entry": f"{len(non)} bots", "value": None, "ret": None,
                             "metric": _r(m, 4) if key == "bonus_share" else _r(m, 2),
                             "metric_kind": "share" if key == "bonus_share" else "value",
                             "qualifies": "yes" if ok else "no"})
                continue
            top = {(w["team"], w.get("bot")) for w in c["winners"]}
            entries = cup._entered(t, key, roll_prediction=(key == "moonshot" and not pred_on))
            sp = cup._sp(t)
            if not entries:
                rows.append({**base, "rank": 1, "entry": "", "value": None, "ret": None, "metric": None,
                             "metric_kind": "", "qualifies": "no"})
            for i, b in enumerate(entries, 1):
                r = b["at"] / t["starting_cash"] - 1
                if key == "real_money":
                    m, kind = rm_metric(b, t["starting_cash"]), "rm_score"
                    q = sp is not None and b["at"] > sp and m is not None
                else:
                    m, kind, q = round(b["at"], 2), "value", True
                rows.append({**base, "rank": i, "entry": b["name"], "value": round(b["at"], 2), "ret": _r(r),
                             "metric": m, "metric_kind": kind, "qualifies": "yes" if q else "no",
                             "winning": "yes" if (t["name"], b["name"]) in top else "no",
                             "points_now": base["points_now"] if (t["name"], b["name"]) in top else 0})
    cup_cols = ["cup_key", "cup", "points", "team", "rank", "entry", "value", "ret", "metric", "metric_kind",
                "qualifies", "winning", "points_now"]
    _write(out / "cup.csv", rows, cup_cols)

    # each bot's cup standing, for its status chip
    lead = {(r["cup_key"], r["team"], r["entry"]) for r in rows if r["winning"] == "yes" and r["entry"]}
    for b in bots:
        if b["bucket"] in ("house", "yardstick"):
            b["status"] = b["bucket"]
            continue
        key = b["bucket"] if (b["bucket"] != "prediction" or pred_on) else "moonshot"
        mine = [r for r in rows if r["cup_key"] == key and r["team"] == b["team"] and r["entry"] == b["bot"]]
        if (key, b["team"], b["bot"]) in lead:
            b["status"] = "leading"
        elif mine and int(mine[0]["rank"]) > 1 and any(r["cup_key"] == key and r["team"] == b["team"] and r["winning"] == "yes" for r in rows):
            b["status"] = "backup"
        else:
            b["status"] = "trailing"
    _write(out / "bots.csv", bots, ["team", "bot", "id", "bucket", "bucket_source", "status", "value", "ret", "vs_sp",
                                    "max_dd", "dd_source", "today", "holdings", "positions", "cash_share", "goal", "trades"])

    curve = []
    for c in comp:
        for d in c.get("daily") or []:
            curve.append({"date": d[0], "team": us, "bot": c["name"],
                          "bucket": c.get("bucket") or ("yardstick" if c["benchmark"] else "house"),
                          "value": round(d[2] if len(d) > 2 else d[1], 2)})
    old = out / "curve.csv"
    kept = []
    if old.exists():
        with open(old) as f:
            kept = [r for r in csv.DictReader(f) if r.get("team") and r["team"] != us
                    and r["date"] != rival_date and r["date"] >= season["start"][:10]]
        # A rival bot that was renamed or moved cups keeps one line: kept rows take its current name and bucket by id.
        now = {(p["team"], p["id"]): p for p in rival_pts}
        for r in kept:
            cur = now.get((r["team"], r.get("id")))
            if cur:
                r["bot"], r["bucket"] = cur["bot"], cur["bucket"]
    curve += kept + rival_pts
    curve.sort(key=lambda r: (r["team"] != us, r["team"], r["bot"], r["date"]))
    _write(out / "curve.csv", curve, ["date", "team", "bot", "bucket", "value", "id"])

    rec = []
    for h in H:
        if h.get("season") != SEASON:
            continue
        rec.append({"date": h["d"], "team": us, "avg": h["us"]["avg"], "best": h["us"]["best"], "bots": h["us"]["n"]})
        for n, v in (h.get("them") or {}).items():
            rec.append({"date": h["d"], "team": "Zero-Day Alpha" if n == "Gemini" else n, "avg": v["avg"], "best": v["best"], "bots": v["n"]})
    _write(out / "record.csv", rec, ["date", "team", "avg", "best", "bots"])

    off = seasons.get(OFFICIAL, {})
    meta = [{"key": "as_of", "value": S.get("generated", "")},
            {"key": "practice_end", "value": season.get("end", "")},
            {"key": "season_start", "value": off.get("start", "")},
            {"key": "season_end", "value": off.get("end", "")},
            {"key": "out_of", "value": res["out_of"]},
            {"key": "leader", "value": res["leader"] or ""}]
    _write(out / "meta.csv", meta, ["key", "value"])
    return {"points": res["points"], "out_of": res["out_of"], "notes": res["notes"],
            "rows": {"cup": len(rows), "bots": len(bots), "curve": len(curve), "record": len(rec)}}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    o = Path(sys.argv[2])
    o.mkdir(parents=True, exist_ok=True)
    print(json.dumps(build(Path(sys.argv[1]), o), indent=1))
