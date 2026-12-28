"""League player profiles (owner, Dec 26): reports/league_profiles.json gives each player's style line, intro message
and Claude's latest note; the site keeps only those fields, as strings, and a broken file never stops a build."""
import json

from arena import site


def _write(tmp_path, monkeypatch, doc):
    (tmp_path / "league_profiles.json").write_text(doc if isinstance(doc, str) else json.dumps(doc))
    monkeypatch.setattr(site, "REPORTS_DIR", tmp_path)


def test_profile_fields_are_kept_and_cleaned(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, {"players": {"p01": {
        "style": "Qx style", "intro": ["**Hi**", "", "line", 5, "x" * 900], "latest": {"date": "2027-01-08", "text": "Up 2%"},
        "script": "<b>no</b>"}}})
    p = site._league_profile("p01")
    assert {k: p[k] for k in ("style", "intro", "latest")} == {"style": "Qx style", "intro": ["**Hi**", "", "line", "x" * 400],
                                                              "latest": {"date": "2027-01-08", "text": "Up 2%"}}
    assert "script" not in p


def test_card_fields_are_kept_and_cleaned(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, {"players": {"p01": {
        "emblem": "X", "tagline": "Qx line", "labels": {"SPY": "Qx fund", "QQQ": 5, "x" * 30: "y"},
        "rule": {"name": "Qx Rule", "text": "Qx text", "extra": "no"}, "signoff": "Qx bye"}}})
    p = site._league_profile("p01")
    assert p["emblem"] == "X" and p["tagline"] == "Qx line" and p["signoff"] == "Qx bye"
    assert p["labels"] == {"SPY": "Qx fund", "x" * 12: "y"}
    assert p["rule"] == {"name": "Qx Rule", "text": "Qx text"}
    assert site._league_profile("p02") is None


def test_missing_or_broken_file_gives_no_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(site, "REPORTS_DIR", tmp_path)
    assert site._league_profile("p01") is None
    _write(tmp_path, monkeypatch, "{not json")
    assert site._league_profile("p01") is None
    _write(tmp_path, monkeypatch, {"players": {"p01": {"style": 3, "intro": "not a list", "latest": "x"}}})
    assert site._league_profile("p01") is None


def test_committed_profiles_file():
    doc = json.loads((site.REPORTS_DIR / "league_profiles.json").read_text())
    roster = json.loads((site.config.CONFIG_DIR / "league_roster.json").read_text())["competitors"]
    assert set(roster) <= set(doc["players"])                      # every player has a profile
    assert all(k.startswith("p") and len(k) == 3 for k in doc["players"])   # keyed by id, never by name
    text = json.dumps(doc, ensure_ascii=False)
    assert "\u2014" not in text
    for p in doc["players"].values():
        assert set(p) <= {"style", "intro", "latest", "emblem", "tagline", "labels", "rule", "signoff"} and isinstance(p["style"], str)
    for pid, comp in roster.items():   # every holding has the player's own label (L0)
        assert set(comp["params"]["holdings"]) <= set(doc["players"][pid].get("labels") or {}), pid


def test_league_week_headlines(tmp_path, monkeypatch):
    (tmp_path / "league_week.json").write_text(json.dumps({
        "_doc": "x", "family-league": {"date": "2027-01-09", "headline": "Qx strikes silver", "extra": 1},
        "bad": {"headline": 5}, "family-practice": "no"}))
    monkeypatch.setattr(site, "REPORTS_DIR", tmp_path)
    assert site._league_week_headlines() == {"family-league": {"date": "2027-01-09", "headline": "Qx strikes silver"}}


def test_league_rivalries(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, {"players": {}, "rivalries": [
        {"a": "p04", "b": "p06", "title": "Qx list", "text": "Qx text", "extra": 1},
        {"a": "Qxname", "b": "p06"}, "no"]})
    assert site._league_rivalries() == [{"a": "p04", "b": "p06", "title": "Qx list", "text": "Qx text"}]
