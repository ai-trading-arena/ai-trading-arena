"""Roster check: problems are named by player id only, never by nickname or recipe (Action logs are public)."""
import sys
from pathlib import Path
import json

import pytest

from arena import roster_check
from scripts.dry_run import SAMPLE_LEAGUE

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402

SECRET_TEXT = ("Test Pilot", "Rocket Fan", "QQQ", "NOPE", "0.7")


def run(monkeypatch, capsys, raw, argv=(), words=None):
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(raw))
    if words:
        monkeypatch.setenv("PRIVATE_WORDS", words)
    else:
        monkeypatch.delenv("PRIVATE_WORDS", raising=False)
    code = roster_check.main(list(argv))
    out = capsys.readouterr()
    return code, out.out + out.err


def roster(**players):
    return json.dumps({"competitors": players})


def player(name="Rocket Fan", **params):
    p = {"type": "recipe", "holdings": {"SPY": 0.6, "QQQ": 0.4}, "rebalance": "monthly", "trailing_stop": 1.0}
    p.update(params)
    return {"name": name, "goal": None, "params": p}


def assert_private(out):
    for s in SECRET_TEXT:
        assert s not in out, "the output must never show a nickname or recipe"


def test_sample_roster_passes(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, SAMPLE_LEAGUE)
    assert code == 0, out
    assert "\n1 players OK\n" in out   # stdout ends there; the transition warning (stderr) follows
    assert_private(out)


def test_trailing_comma_fails_without_echoing_the_text(monkeypatch, capsys):
    raw = SAMPLE_LEAGUE[:-3] + ",}}}"
    with pytest.raises(json.JSONDecodeError):
        json.loads(raw)
    code, out = run(monkeypatch, capsys, raw)
    assert code == 1
    assert "not valid JSON" in out
    assert_private(out)
    assert "monthly" not in out and "purchase" not in out


def test_empty_and_wrong_shape(monkeypatch, capsys):
    assert run(monkeypatch, capsys, "")[0] == 1
    code, out = run(monkeypatch, capsys, json.dumps({"p01": player()}))
    assert code == 1 and '"competitors"' in out
    assert_private(out)


def test_bad_id(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, roster(p01=player(), player2=player("Test Pilot")))
    assert code == 1
    assert "player #2: id must look like p01" in out
    assert "player2" not in out
    assert "player(s) OK. Fix config/league_roster.json and run this check again.\n" in out
    assert_private(out)


def test_duplicate_id(monkeypatch, capsys):
    one = json.dumps(player())
    code, out = run(monkeypatch, capsys, '{"competitors": {"p01": %s, "p01": %s}}' % (one, one))
    assert code == 1 and "player id p01 twice" in out
    assert_private(out)


def test_weights_over_100(monkeypatch, capsys):
    # Owner decision Dec 24: The League may borrow, up to the bots' margin limit (Reg T: 200% of the account).
    assert run(monkeypatch, capsys, roster(p01=player(holdings={"SPY": 0.7, "QQQ": 0.7})))[0] == 0
    code, out = run(monkeypatch, capsys, roster(p01=player(holdings={"SPY": 1.5, "QQQ": 0.7})))
    assert code == 1
    assert "p01: longs, shorts and options add up to more than 200% of the account" in out
    assert_private(out)


def test_unknown_symbol(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, roster(p01=player(), p02=player("Test Pilot", holdings={"NOPE": 0.5})))
    assert code == 1
    assert "p02: 1 holding(s) not in config/universe.json" in out
    assert "p01:" not in out.split("PROBLEM", 1)[1]
    assert_private(out)


def test_option_symbol_rejected(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, roster(p01=player(holdings={"QQQ 2027-01-15 C 500": 0.1, "SPY": 0.5})))
    assert code == 1
    assert "p01: 1 holding(s) are option symbols: options go in option_legs" in out
    assert_private(out)


def test_recipe_settings(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, roster(p01=player(rebalance="daily", trailing_stop=5, park_in="NOPE")))
    assert code == 1
    for msg in ("rebalance must be one of", "trailing_stop must be", "park_in is not in"):
        assert f"p01: {msg}" in out
    assert_private(out)


def test_next_change_needs_a_date_and_a_valid_recipe(monkeypatch, capsys):
    p = player()
    p["next"] = {"params": {"type": "recipe", "holdings": {"SPY": 1.5, "QQQ": 0.7}}}
    code, out = run(monkeypatch, capsys, roster(p01=p))
    assert code == 1
    assert '"effective" date' in out and "p01: next recipe: longs, shorts and options add up" in out
    p["next"] = {"effective": "2027-02-01", "params": {"type": "recipe", "holdings": {"SPY": 0.5}}}
    assert run(monkeypatch, capsys, roster(p01=p))[0] == 0


def test_nickname_checks(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, roster(p01=player(""), p02=player("x" * 40),
                                                p03=player("Test Pilot"), p04=player("test pilot")))
    assert code == 1
    assert "p01: needs a nickname" in out and "p02: nickname is longer" in out
    assert "p04: has the same nickname as p03" in out
    assert_private(out)


def test_private_word_in_nickname(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, roster(p01=player("Test Pilot"), p02=player()), words="rocket\nElsewhere")
    assert code == 1
    assert "p02: nickname contains a word from your private list" in out
    assert "p01:" not in out
    assert "rocket" not in out.lower() and "Elsewhere" not in out
    assert_private(out)


def test_new_vs_existing_ids(monkeypatch, capsys, tmp_path):
    d = tmp_path / "seasons" / "family-practice" / "state"
    d.mkdir(parents=True)
    for cid in ("p01", "p02", "sp500"):
        (d / f"{cid}.json").write_text("{}")
    code, out = run(monkeypatch, capsys, roster(p01=player(), p03=player("Test Pilot")), ["--store", str(tmp_path)])
    assert code == 0, out
    assert "p01: existing player" in out and "p03: new player" in out
    assert "p02: has an account in family-practice but is not in the roster" in out
    assert "sp500" not in out
    assert "\n2 players OK\n" in out
    assert_private(out)


def test_workflow_is_manual_read_only_and_quiet():
    from pathlib import Path
    wf = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "roster-check.yml").read_text()
    assert "workflow_dispatch" in wf and "schedule" not in wf and "push:" not in wf
    assert "contents: read" in wf and "write" not in wf
    assert wf.count("persist-credentials: false") == 2
    assert "set -x" not in wf and "echo" not in wf
    assert "python -m arena.roster_check --store store" in wf
    assert "config/league_roster.json" in wf
