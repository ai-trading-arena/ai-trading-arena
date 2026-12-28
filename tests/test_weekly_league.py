"""The week in The League (backlog S1): ids only, moves and ranks over the week, the S&P 500 over the same days."""
import json

from arena import weekly_league


def _put(folder, cid, pts, trades=()):
    (folder / f"{cid}.json").write_text(json.dumps({"curve": [[t, v, v] for t, v in pts], "trades": list(trades)}))


def test_week_numbers(tmp_path):
    lg, bots = tmp_path / "family-practice", tmp_path / "rehearsal"
    lg.mkdir()
    bots.mkdir()
    _put(lg, "sp500", [("2026-12-24T16:00:00-05:00", 101000), ("2026-12-31T16:00:00-05:00", 102010)])
    _put(lg, "p01", [("2026-12-24T16:00:00-05:00", 100000), ("2026-12-31T16:00:00-05:00", 103000)],
         [{"time": "2026-12-29T10:00:00-05:00", "sym": "QQQ", "reason": "trailing stop 15%"},
          {"time": "2026-12-20T10:00:00-05:00", "sym": "SPY", "reason": "trailing stop 15%"}])   # last week: not this one
    _put(lg, "p02", [("2026-12-24T16:00:00-05:00", 101000), ("2026-12-31T16:00:00-05:00", 99000)])
    _put(lg, "p03", [("2026-12-29T16:00:00-05:00", 100500), ("2026-12-31T16:00:00-05:00", 101000)])   # joined Tuesday
    _put(bots, "steady", [("2026-12-24T16:00:00-05:00", 100000), ("2026-12-31T16:00:00-05:00", 101000)])
    _put(bots, "moonshot", [("2026-12-24T16:00:00-05:00", 100000), ("2026-12-31T16:00:00-05:00", 90000)])
    w = weekly_league.week(tmp_path, start="2026-12-28", end="2026-12-31", bots_season="rehearsal")
    p1, p2, p3 = (w["players"][k] for k in ("p01", "p02", "p03"))
    assert w["sp500_week_pct"] == 0.01
    assert p1["week_dollars"] == 3000 and p1["vs_sp500_week"] == 2000.0 and p1["rank"] == 1 and p1["rank_last_week"] == 2
    assert [s["sym"] for s in p1["stops"]] == ["QQQ"]
    assert p2["week_dollars"] == -2000 and p2["rank"] == 3 and p2["rank_last_week"] == 1
    assert p3["new_this_week"] and p3["week_dollars"] == 1000 and p3["rank_last_week"] is None
    assert w["top_mover"] == "p01" and w["biggest_drop"] == "p02"
    assert w["closest_race"] == {"ahead": "p01", "behind": "p03", "gap": 2000.0}
    assert w["beat_sp500_this_week"] == ["p01"]          # p03 matched the S&P 500 exactly over its days
    assert w["bots"]["best"] == "steady" and w["bots"]["worst"] == "moonshot"
