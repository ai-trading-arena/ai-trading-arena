"""The League roster lives in config/league_roster.json (owner decision, Dec 25).

The file wins once it has players; while it has none, the FAMILY_LEAGUE secret is still read (transition), with a
warning. Both sources give the same players, the same recipes and the same entries-close fingerprints. The roster
check runs on the file in CI and in scripts/security_check.sh, and prints ids only. Nicknames here are artificial.
"""
import json
import subprocess
from pathlib import Path

import pytest

from arena import config, entries, roster_check, season

ROOT = Path(__file__).resolve().parents[1]
NICKS = ("Qxowner A", "Qxowner B", "Qxowner C")


def recipe(**h):
    return {"type": "recipe", "holdings": h or {"SPY": 0.6, "QQQ": 0.4}, "rebalance": "monthly", "trailing_stop": 1.0}


def player(name, **h):
    return {"name": name, "goal": None, "params": recipe(**h)}


def doc(**players):
    return {"_doc": "test roster", "competitors": players}


@pytest.fixture
def roster_file(tmp_path, monkeypatch):
    f = tmp_path / "league_roster.json"
    monkeypatch.setenv(season.ROSTER_FILE_ENV, str(f))
    monkeypatch.delenv("FAMILY_LEAGUE", raising=False)
    monkeypatch.setenv("STORE_DIR", str(tmp_path / "store"))
    monkeypatch.setattr(season, "_WARNED", set())
    monkeypatch.setattr(entries, "DAY", None)

    def put(d):
        f.write_text(json.dumps(d) if not isinstance(d, str) else d)
        return f
    return put


def league():
    return season.load("family-league")["competitors"]


def test_season_files_point_at_the_file():
    for sid in ("family-league", "family-practice"):
        raw = json.loads((season.SEASON_DIR / f"{sid}.json").read_text())
        assert raw["roster_file"] == "config/league_roster.json" and "roster_secret" not in raw
        assert list(raw["competitors"]) == ["sp500"]   # nicknames and recipes are only in the roster file


def test_committed_roster_file_has_the_secret_shape():
    raw = json.loads((config.CONFIG_DIR / "league_roster.json").read_text())
    assert set(raw) <= {"_doc", "competitors"} and isinstance(raw["competitors"], dict)
    assert all(season.ROSTER_ID.match(k) for k in raw["competitors"])
    assert "\u2014" not in json.dumps(raw)


def test_players_load_from_the_file(roster_file, capsys):
    roster_file(doc(p01=player(NICKS[0]), p02=player(NICKS[1], SPY=1.0)))
    comps = league()
    assert comps["p01"]["name"] == NICKS[0] and comps["p01"]["owner"] == "family" and comps["p01"]["strategy"] == "recipe"
    assert comps["p02"]["params"]["holdings"] == {"SPY": 1.0}
    assert "sp500" in comps
    prac = season.load("family-practice")["competitors"]
    assert {"p01", "p02"} <= set(prac)                 # the practice League reads the same file
    assert capsys.readouterr().err == ""              # no fallback, no warning


def test_missing_or_empty_file_falls_back_to_the_secret_with_a_warning(roster_file, monkeypatch, capsys):
    monkeypatch.setenv("FAMILY_LEAGUE", json.dumps(doc(p03=player(NICKS[2]))))
    for content in ({"_doc": "x", "competitors": {}}, None):
        monkeypatch.setattr(season, "_WARNED", set())
        if content is None:
            Path(season.roster_path({"roster_file": "x"})).unlink()
        else:
            roster_file(content)
        assert set(league()) == {"sp500", "p03"}
        err = capsys.readouterr().err
        assert "League roster still read from the FAMILY_LEAGUE secret; move it into config/league_roster.json" in err
        assert NICKS[2] not in err
    monkeypatch.delenv("FAMILY_LEAGUE")
    assert set(league()) == {"sp500"}                  # neither: no League players, and no error


def test_file_wins_over_the_secret_and_warns_by_id(roster_file, monkeypatch, capsys):
    roster_file(doc(p01=player(NICKS[0])))
    monkeypatch.setenv("FAMILY_LEAGUE", json.dumps(doc(p01=player(NICKS[1]), p02=player(NICKS[2]))))
    comps = league()
    assert set(comps) == {"sp500", "p01"} and comps["p01"]["name"] == NICKS[0]
    err = capsys.readouterr().err
    assert "only in the secret: p02" in err and "the file is used" in err
    assert not any(n in err for n in NICKS)
    # Same ids in both: no warning (recipes may differ while the owner moves over; the file is what trades).
    monkeypatch.setattr(season, "_WARNED", set())
    monkeypatch.setenv("FAMILY_LEAGUE", json.dumps(doc(p01=player(NICKS[1]))))
    league()
    assert capsys.readouterr().err == ""


def test_broken_file_is_not_swapped_for_the_secret(roster_file, monkeypatch, capsys):
    roster_file('{"competitors": {"p01": {"name": "Qxowner A", "params": {}}},}')
    monkeypatch.setenv("FAMILY_LEAGUE", json.dumps(doc(p02=player(NICKS[1]))))
    fam = season.load("family-league")
    assert fam.get("roster_error") and "p01" not in fam["competitors"] and "p02" not in fam["competitors"]
    assert any(s["id"] == "season-1" for s in season.all_seasons())   # the bots still trade
    err = capsys.readouterr().err
    assert "could not be read" in err and "Qxowner" not in err and "competitors" not in err


def test_monthly_next_switch_from_the_file(roster_file):
    old, new = recipe(SPY=1.0), recipe(AAPL=0.5, SPY=0.5)
    for eff, expect in (("2099-02-01", old), ("2000-02-01", new)):
        roster_file(doc(p01={"name": NICKS[0], "params": dict(old), "next": {"effective": eff, "params": new}}))
        assert league()["p01"]["params"] == expect


def test_same_roster_from_secret_and_file_gives_the_same_players_and_fingerprints(roster_file, monkeypatch):
    """The move must not change a single trade: same ids, same recipes (so the same targets), and the same
    entries-close fingerprints, before, on and after the deadline and on a change day."""
    staged = recipe(AAPL=0.3, SPY=0.7)
    roster = doc(p01=player(NICKS[0]), p02=player(NICKS[1], SPY=1.0),
                 p03={**player(NICKS[2], QQQ=1.0), "next": {"effective": "2027-02-01", "params": staged}})
    text = json.dumps(roster, indent=2)
    s = json.loads((season.SEASON_DIR / "family-league.json").read_text())

    def snapshot():
        monkeypatch.setattr(season, "_WARNED", set())
        comps = league()
        out = {"ids": sorted(comps),
               "params": {k: season.strategy_params(v) for k, v in comps.items() if k.startswith("p")},
               "raw": entries.raw_roster(s)}
        lock = None
        for day in ("2027-01-03", "2027-01-15", "2027-02-01", "2027-02-02"):
            refused, lock, _ = entries.evaluate(s, out["raw"], lock, day)
            out[day] = (refused, json.dumps(lock, sort_keys=True))
            out["fp" + day] = {k: entries.override_line(k, out["raw"], day) for k in out["raw"]}
        return out

    monkeypatch.setenv("FAMILY_LEAGUE", json.dumps(roster))
    roster_file({"competitors": {}})
    from_secret = snapshot()
    monkeypatch.delenv("FAMILY_LEAGUE")
    roster_file(text)
    from_file = snapshot()
    assert from_secret == from_file
    assert from_file["ids"] == ["p01", "p02", "p03", "sp500"]
    lock = json.loads(from_file["2027-01-03"][1])
    assert set(lock["players"]) == {"p01", "p02", "p03"}
    assert lock["players"]["p01"]["now"] == entries.fingerprint(roster["competitors"]["p01"]["params"])
    assert json.loads(from_file["2027-02-02"][1])["players"]["p03"]["now"] == entries.fingerprint(staged)


def test_tick_records_entries_from_the_file(roster_file, tmp_path):
    roster_file(doc(p01=player(NICKS[0]), p02=player(NICKS[1], SPY=1.0)))
    notes = entries.record("2027-01-04")
    assert any("2 player(s) recorded as in" in n for n in notes)
    lock = entries.read_lock("family-league")
    assert set(lock["players"]) == {"p01", "p02"}
    assert not any(n in json.dumps(lock) for n in NICKS)


# ---- the roster check on the file ----

def check_file(monkeypatch, capsys, path, *extra):
    monkeypatch.delenv("PRIVATE_WORDS", raising=False)
    code = roster_check.main(["--file", str(path), *extra])
    out = capsys.readouterr()
    return code, out.out + out.err


def assert_ids_only(out):
    assert not any(n in out for n in NICKS) and "Qxowner" not in out
    assert "QQQ" not in out and "NOPE" not in out


def test_roster_check_on_a_file(roster_file, monkeypatch, capsys):
    f = roster_file(doc(p01=player(NICKS[0]), p02=player(NICKS[1], SPY=1.0)))
    code, out = check_file(monkeypatch, capsys, f)
    assert code == 0 and out.strip().endswith("2 players OK"), out
    assert_ids_only(out)
    f = roster_file(doc(p01=player(NICKS[0]), player2=player(NICKS[1])))
    code, out = check_file(monkeypatch, capsys, f)
    assert code == 1 and "player #2: id must look like p01" in out and "player2" not in out
    assert out.strip().endswith(f"Fix {f} and run this check again.")
    assert_ids_only(out)
    f = roster_file(doc(p01=player(NICKS[0]), p02=player(NICKS[1], NOPE=0.5, QQQ=2.0)))
    code, out = check_file(monkeypatch, capsys, f)
    assert code == 1 and "p02: 1 holding(s) not in config/universe.json" in out and "p01:" not in out.split("PROBLEM", 1)[1]
    assert_ids_only(out)
    f = roster_file('{"competitors": {"p01": %s, "p01": %s}}' % (json.dumps(player(NICKS[0])), json.dumps(player(NICKS[1]))))
    code, out = check_file(monkeypatch, capsys, f)
    assert code == 1 and "player id p01 twice" in out
    assert_ids_only(out)


def test_roster_check_private_word_in_a_nickname(roster_file, monkeypatch, capsys):
    f = roster_file(doc(p01=player(NICKS[0]), p02=player("Qxtown Rockets")))
    monkeypatch.setenv("PRIVATE_WORDS", "qxtown")
    code = roster_check.main(["--file", str(f)])
    out = capsys.readouterr().out
    assert code == 1 and "p02: nickname contains a word from your private list" in out
    assert "qxtown" not in out.lower() and "Rockets" not in out


def test_empty_roster_only_passes_with_allow_empty(roster_file, monkeypatch, capsys):
    f = roster_file({"_doc": "x", "competitors": {}})
    assert check_file(monkeypatch, capsys, f)[0] == 1
    code, out = check_file(monkeypatch, capsys, f, "--allow-empty")
    assert code == 0 and "the roster has no players yet" in out and "top-level key" not in out
    assert check_file(monkeypatch, capsys, f.parent / "missing.json", "--allow-empty")[0] == 1


def test_default_check_reads_what_the_league_trades_on(roster_file, monkeypatch, capsys):
    roster_file({"competitors": {}})
    monkeypatch.setenv("FAMILY_LEAGUE", json.dumps(doc(p01=player(NICKS[0]))))
    assert roster_check.main([]) == 0
    assert "checking the FAMILY_LEAGUE secret" in capsys.readouterr().out
    roster_file(doc(p01=player(NICKS[0]), player9=player(NICKS[1])))
    assert roster_check.main([]) == 1
    out = capsys.readouterr().out
    assert "checking config/league_roster.json" in out and "Fix config/league_roster.json" in out
    assert_ids_only(out)


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def test_ids_are_never_reused(tmp_path):
    """From the file's git history: an id that left the roster comes back only as the same player."""
    repo = tmp_path / "repo"
    (repo / "config").mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    rel = "config/league_roster.json"

    def commit(d):
        (repo / rel).write_text(json.dumps(d))
        _git(repo, "add", rel)
        _git(repo, "commit", "-qm", "roster")

    commit(doc())
    commit(doc(p01=player(NICKS[0]), p02=player(NICKS[1])))
    commit(doc(p01=player(NICKS[0])))                                    # p02 left
    probs, notes = roster_check.history_lines(doc(p01=player(NICKS[0]), p02=player(NICKS[2]))["competitors"], repo, rel)
    assert probs == ["p02: this id left the roster in an earlier commit, and ids are never reused: give a new "
                     "player the next unused id"]
    probs, _ = roster_check.history_lines(doc(p01=player(NICKS[0]), p02=player(NICKS[1]))["competitors"], repo, rel)
    assert probs == []                                                   # the same player back (a mistake put right)
    probs, notes = roster_check.history_lines(doc(p01=player(NICKS[2]), p03=player(NICKS[1]))["competitors"], repo, rel)
    assert probs == [] and notes == ["p01: nickname changed since the last commit; make sure it is still the same "
                                     "person (ids are never reused)"]
    assert not any(n in " ".join(probs + notes) for n in NICKS)
    assert roster_check.history_lines({}, tmp_path / "not-a-repo", rel)[1] == ["git history not available: reused ids not checked"]


def test_ci_and_security_check_run_the_roster_check_on_the_file():
    sec = (ROOT / "scripts" / "security_check.sh").read_text()
    assert "python -m arena.roster_check --file config/league_roster.json" in sec
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    assert "python -m arena.roster_check --file config/league_roster.json" in ci
    test_job = ci.split("\n  workflow-lint:", 1)[0]
    assert "League roster check" in test_job and "fetch-depth: 0" in test_job   # the history check needs every commit
    # The private-words guard scans the whole checkout, config/ included.
    from arena import privacy
    assert "config" not in privacy.SKIP_DIRS and "config" not in privacy.SKIP_TOP_DIRS
    assert "python -m arena.privacy ." in test_job and "python -m arena.privacy ." in sec


def test_committed_roster_file_passes_the_check(monkeypatch, capsys):
    monkeypatch.delenv(season.ROSTER_FILE_ENV)
    code, out = check_file(monkeypatch, capsys, config.CONFIG_DIR / "league_roster.json", "--allow-empty")
    assert code == 0, out
