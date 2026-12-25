"""One bad League nickname must not stop the bots: the guard hides it (player shown by id) and the tick still saves.
Made-up test words are stored rot13 so the guard's own scan of the repo never finds them."""
import codecs
import json
import sys
from pathlib import Path

from arena import privacy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402


def w(s: str) -> str:
    return codecs.decode(s, "rot13")


WORD, TOWN = w("Mbeoynk"), w("Dhvagunira")          # both made up
NICK = f"Captain {WORD}"
LEAGUE = json.dumps({"competitors": {"p01": {"name": NICK, "goal": None, "params": {
    "type": "recipe", "holdings": {"QQQ": 0.5, "SPY": 0.5}, "rebalance": "monthly", "trailing_stop": 0.15,
    "stop_basis": "purchase", "park_in": "SPY"}}}})


def _all_text(root: Path) -> str:
    return "\n".join(p.read_text(errors="ignore") for p in root.rglob("*") if p.is_file() and ".git" not in p.parts)


def test_bad_nickname_is_hidden_and_bots_still_save(tmp_path, monkeypatch, capsys):
    import dry_run
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(LEAGUE))
    dry_run.run(str(tmp_path), days=1)
    summary = tmp_path / "site" / "summary.json"
    assert NICK in summary.read_text()                         # the dashboard shows League nicknames
    monkeypatch.setenv("PRIVATE_WORDS", f"{WORD}\n{TOWN}")
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(""))                         # the guard step has no roster secret: names come from the site JSON
    capsys.readouterr()

    assert privacy.main(["--redact", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "::warning::" in out and "p01" in out and "HIDDEN:" in out and "summary.json" in out
    assert WORD not in out and WORD.lower() not in out.lower()   # the log names files, never the word
    assert WORD not in _all_text(tmp_path)
    names = [c["name"] for s in json.loads(summary.read_text())["seasons"] for c in s["competitors"] if c["id"] == "p01"]
    assert names and set(names) == {"p01"}
    # Every bot's account is still there to save, and the strict guard now passes on the whole store.
    for sid in ("rehearsal", "family-practice"):
        assert list((tmp_path / "seasons" / sid / "state").glob("*.json"))
    assert (tmp_path / "seasons" / "family-practice" / "state" / "p01.json").exists()
    assert privacy.main([str(tmp_path)]) == 0


def test_other_matches_hidden_state_keys_kept(tmp_path, monkeypatch, capsys):
    title = f"Will {TOWN} get snow?"
    site = tmp_path / "site"
    site.mkdir()
    (site / "summary.json").write_text(json.dumps({"seasons": [{"competitors": [{"id": "p02", "name": "Ok Name"}]}],
                                                   "note": title, "n": 3}, separators=(",", ":")))
    led = tmp_path / "seasons" / "s" / "ledger" / "crystal"
    led.mkdir(parents=True)
    (led / "holdings.jsonl").write_text('{"d":"2026-12-21","w":{"a":1}}\n' + json.dumps({"d": "x", "w": {title: 0.5, "b": 0.5}}) + "\n")
    stt = tmp_path / "seasons" / "s" / "state"
    stt.mkdir(parents=True)
    (stt / "crystal.json").write_text(json.dumps({"positions": {"KX1:yes": {"title": title}}}))
    (site / "card.html").write_text(f"<p>Hello</p>\n<p>From {TOWN}</p>\n")
    monkeypatch.setenv("PRIVATE_WORDS", TOWN)

    assert privacy.main(["--redact", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert TOWN not in out and "::warning::" in out
    s = json.loads((site / "summary.json").read_text())
    assert s["note"] == privacy.HIDDEN and s["n"] == 3 and s["seasons"][0]["competitors"][0]["name"] == "Ok Name"
    rows = [json.loads(l) for l in (led / "holdings.jsonl").read_text().splitlines()]
    assert rows[0] == {"d": "2026-12-21", "w": {"a": 1}} and rows[1]["w"] == {privacy.HIDDEN: 0.5, "b": 0.5}
    st = json.loads((stt / "crystal.json").read_text())
    assert st["positions"]["KX1:yes"]["title"] == privacy.HIDDEN      # key the engine uses is untouched
    assert (site / "card.html").read_text() == f"<p>Hello</p>\n<p>From {privacy.HIDDEN}</p>\n"
    assert privacy.main([str(tmp_path)]) == 0


def test_match_in_a_state_key_is_not_renamed_and_still_blocks(tmp_path, monkeypatch, capsys):
    stt = tmp_path / "seasons" / "s" / "state"
    stt.mkdir(parents=True)
    (stt / "x.json").write_text(json.dumps({"positions": {TOWN: 1}}))
    monkeypatch.setenv("PRIVATE_WORDS", TOWN)
    assert privacy.main(["--redact", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "BLOCKED" in out and TOWN not in out
    assert TOWN in (stt / "x.json").read_text()


def test_clean_store_is_left_alone(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.json").write_text('{"name": "Bitcoin Betty"}')
    monkeypatch.setenv("PRIVATE_WORDS", TOWN)
    assert privacy.main(["--redact", str(tmp_path)]) == 0
    assert "::warning::" not in capsys.readouterr().out
    assert (tmp_path / "a.json").read_text() == '{"name": "Bitcoin Betty"}'


def test_printed_report_has_no_private_season_names(monkeypatch):
    from arena import live, season
    pub = {"id": "pub", "public": True, "competitors": {"bot": {"name": "Bot"}, "p01": {"name": NICK}}}
    priv = {"id": "secret-cup", "public": False, "competitors": {"aunt": {"name": NICK}}}
    monkeypatch.setattr(season, "all_seasons", lambda: [pub, priv])
    warnings = [f"{live._who(s, cid, c)} waited: no live price for 40% of its plan"
                for s in (pub, priv) for cid, c in s["competitors"].items()]
    rep = {"time": "t", "seasons": [{"id": "pub", "competitors": {"bot": {}, "p01": {}}},
                                    {"id": "secret-cup", "competitors": {"aunt": {}}}],
           "warnings": warnings, "options": {"pub/bot": {"listed": 1}, "secret-cup/aunt": {"listed": 2}}}
    printed = json.dumps(live.public_report(rep))
    assert NICK not in printed and WORD not in printed and "secret-cup" not in printed
    assert "Bot waited" in printed and "p01 waited" in printed and "aunt waited" in printed
    assert json.loads(printed)["options"] == {"pub/bot": {"listed": 1}}
    assert rep["seasons"][1]["id"] == "secret-cup"          # the tick's own report is not changed
