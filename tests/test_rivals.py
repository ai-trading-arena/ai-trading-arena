"""Rival arenas config (config/rivals.json): any number up to 3, https only, optional slot map, team score rule."""
import json

from arena import site


def test_rivals_config(tmp_path):
    f = tmp_path / "rivals.json"
    f.write_text(json.dumps({"team_score": "best", "rivals": [
        {"name": "Qxteam", "scoreboard_url": "https://qxteam.github.io/arena/", "slots": {"rocket": "moonshot"}},
        {"name": "Zyteam", "scoreboard_url": "http://zyteam.github.io/arena/"},
        {"name": "Wvteam"}]}))
    rivals, rule = site._rivals(f)
    assert rule == "best"
    assert rivals == [{"name": "Qxteam", "scoreboard_url": "https://qxteam.github.io/arena/", "slots": {"rocket": "moonshot"}}]
    f.write_text(json.dumps({"team_score": "<b>", "rivals": []}))
    assert site._rivals(f) == ([], "average")
    assert site._rivals(tmp_path / "missing.json") == ([], "average")


def test_real_config_keeps_one_rival():
    rivals, rule = site._rivals(site.config.CONFIG_DIR / "rivals.json")
    assert [r["name"] for r in rivals] == ["Gemini"] and rule == "average"
