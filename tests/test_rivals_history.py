"""The rivalry's daily record (backlog R1): one row per New York day and season, each team's average and best bot
return, benchmark left out; the day's last update wins; a team that couldn't be reached is left out."""
import json

from arena import rivals


def _season(rs, sid="rehearsal"):
    comps = [{"id": f"b{i}", "return_pct": r, "started": True} for i, r in enumerate(rs)]
    return {"id": sid, "competitors": comps + [{"id": "sp500", "return_pct": 0.5, "started": True, "benchmark": True}]}


def test_record_day(tmp_path):
    them = [{"name": "Qxteam", "bots": [{"r": 0.02}, {"r": -0.01}, {"r": 0.9, "benchmark": True}]},
            {"name": "Qxdown", "error": "down"}]
    rivals.record_day(tmp_path, _season([0.01, 0.03]), them)
    rivals.record_day(tmp_path, _season([0.02, 0.04]), them)          # same day: replaced, not added
    rows = json.loads((tmp_path / rivals.HISTORY).read_text())
    assert len(rows) == 1 and rows[0]["season"] == "rehearsal"
    assert rows[0]["us"] == {"avg": 0.03, "best": 0.04, "n": 2}
    assert rows[0]["them"] == {"Qxteam": {"avg": 0.005, "best": 0.02, "n": 2}}
    rivals.record_day(tmp_path, _season([0.0], sid="season-1"), them)  # another season, same day: its own row
    assert len(json.loads((tmp_path / rivals.HISTORY).read_text())) == 2


def test_nothing_to_record_and_a_broken_file(tmp_path):
    rivals.record_day(tmp_path, _season([0.01]), [{"name": "Qxdown", "error": "down"}])
    assert not (tmp_path / rivals.HISTORY).exists()
    (tmp_path / rivals.HISTORY).write_text("{not json")
    rivals.record_day(tmp_path, _season([0.01]), [{"name": "Qxteam", "bots": [{"r": 0.0}]}])
    assert len(json.loads((tmp_path / rivals.HISTORY).read_text())) == 1
