"""Finished practice runs shrink in summary.json once a real season starts (Dec 29, summary.json budget)."""
from datetime import datetime

from arena import site


def _summary():
    comp = {"id": "qxbot", "name": "Qxbot", "after_tax": 101_000, "return_pct": 1.0, "detail": "rehearsal/qxbot.json",
            "spark": [1, 2, 3], "positions": [{"sym": "SPY"}], "daily": [["2027-01-02", 1]], "recipe": {"x": 1}}
    return {"seasons": [
        {"id": "rehearsal", "mode": "rehearsal", "start": "2026-12-21T09:30:00-05:00", "end": "2027-01-03T23:59:00-05:00",
         "competitors": [comp], "board": {"rows": []}, "awards": {"best": "qxbot"}},
        {"id": "season-1", "mode": "official", "start": "2027-01-04T09:30:00-05:00", "end": "2027-04-02T16:00:00-04:00",
         "competitors": [dict(comp, detail="season-1/qxbot.json")]}],
        "moves": {"rehearsal": [1], "season-1": [2]}}


def test_nothing_changes_before_the_real_season_starts():
    s = _summary()
    assert site.slim_finished_practice(s, datetime.fromisoformat("2027-01-04T09:00:00-05:00")) is s


def test_finished_practice_keeps_standings_only_once_the_real_season_started():
    s = _summary()
    out = site.slim_finished_practice(s, datetime.fromisoformat("2027-01-04T10:00:00-05:00"))
    reh, s1 = out["seasons"]
    assert reh["slim"] and "board" not in reh and reh["awards"] == {"best": "qxbot"}
    c = reh["competitors"][0]
    assert c["after_tax"] == 101_000 and c["detail"] == "rehearsal/qxbot.json"
    assert not {"spark", "positions", "daily", "recipe"} & set(c)
    assert s1["competitors"][0]["spark"] == [1, 2, 3] and "slim" not in s1     # the live season is untouched
    assert out["moves"] == {"season-1": [2]}
    assert s["seasons"][0]["competitors"][0]["spark"] == [1, 2, 3]            # the input is not modified
