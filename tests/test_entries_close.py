"""Entries close (owner approved, Control room P-20261223-6): after Jan 2 a new player or a recipe changed outside
the monthly change window is refused, by id only; players already in are never affected; the owner can override."""
import json
import os
from pathlib import Path

import pytest

from arena import entries, roster_check, season as seasons

import dry_run  # noqa: E402

NAMES = ("Qxowner A", "Qxowner B", "Qxowner C")
SEASON = json.loads((seasons.SEASON_DIR / "family-league.json").read_text())


def recipe(**h):
    return {"type": "recipe", "holdings": h or {"SPY": 0.6, "QQQ": 0.4}, "rebalance": "monthly", "trailing_stop": 1.0}


def league(**players):
    return {cid: {"name": NAMES[i % len(NAMES)], "goal": None, "params": p} for i, (cid, p) in enumerate(players.items())}


def nickname_free(*texts):
    blob = json.dumps(texts)
    for n in NAMES:
        assert n not in blob, "no nickname in any output"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    monkeypatch.setattr(entries, "DAY", None)
    return tmp_path


def put(monkeypatch, comps):
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(json.dumps({"competitors": comps})))


def tick_record(day):
    return entries.record(day)


def test_season_file_has_the_rules():
    assert SEASON["rules"]["entries_close"] == "2027-01-02"
    assert SEASON["rules"]["change_days"] == ["2027-02-01", "2027-03-01"]
    assert SEASON["entries_overrides"] == []


def test_before_close_anything_goes(store, monkeypatch):
    base = league(p01=recipe())
    put(monkeypatch, {**base, **league(p02=recipe(SPY=1.0))})
    assert tick_record("2027-01-02") == []
    assert entries.read_lock("family-league") is None
    assert entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-01-02") == {}


def test_first_tick_after_close_records_ids_and_fingerprints_only(store, monkeypatch):
    put(monkeypatch, league(p01=recipe(), p02=recipe(SPY=1.0)))
    notes = tick_record("2027-01-03")
    lock_text = entries.lock_path("family-league").read_text()
    lock = json.loads(lock_text)
    assert set(lock["players"]) == {"p01", "p02"} and lock["closed"] == "2027-01-02"
    assert lock["players"]["p01"]["now"] == entries.fingerprint(recipe())
    assert "SPY" not in lock_text and "recipe" not in lock_text
    nickname_free(lock_text, notes)


def test_after_close_new_id_refused_existing_unchanged_passes(store, monkeypatch):
    put(monkeypatch, league(p01=recipe()))
    tick_record("2027-01-03")
    put(monkeypatch, league(p01=recipe(), p02=recipe(SPY=1.0)))
    v = entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-01-10")
    assert list(v) == ["p02"] and "joined after entries closed (2027-01-02)" in v["p02"]
    monkeypatch.setattr(entries, "DAY", "2027-01-10")
    s = seasons.load("family-league")
    assert "p02" not in s["competitors"] and "p01" in seasons.competitors(s)
    nickname_free(v)


def test_changed_recipe_outside_window_refused_inside_passes(store, monkeypatch):
    put(monkeypatch, league(p01=recipe()))
    tick_record("2027-01-03")
    # Outside the window: the recipe in effect changes mid-month.
    put(monkeypatch, league(p01=recipe(SPY=1.0)))
    v = entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-01-12")
    assert "outside the monthly change window" in v["p01"]
    monkeypatch.setattr(entries, "DAY", "2027-01-12")
    s = seasons.load("family-league")
    assert "p01" in s["competitors"] and "p01" not in seasons.competitors(s)   # keeps its account, doesn't trade
    # A "next" for a day that is not a change day is outside the window too.
    c = league(p01=recipe())
    c["p01"]["next"] = {"effective": "2027-01-20", "params": recipe(SPY=1.0)}
    put(monkeypatch, c)
    assert "not a change day" in entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-01-12")["p01"]
    # Inside the window: staged in "next" for Feb 1.
    c["p01"]["next"]["effective"] = "2027-02-01"
    put(monkeypatch, c)
    assert entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-01-12") == {}
    tick_record("2027-01-12")
    assert entries.read_lock("family-league")["players"]["p01"]["next"] == ["2027-02-01", entries.fingerprint(recipe(SPY=1.0))]
    # On Feb 1 it switches on and becomes the recorded recipe; cleaning up the secret later still passes.
    assert entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-02-01") == {}
    tick_record("2027-02-01")
    assert entries.read_lock("family-league")["players"]["p01"] == {"now": entries.fingerprint(recipe(SPY=1.0)), "next": None}
    put(monkeypatch, league(p01=recipe(SPY=1.0)))
    assert entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-02-09") == {}
    # Going back to the old recipe mid-February is a change outside the window.
    put(monkeypatch, league(p01=recipe()))
    assert "p01" in entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-02-09")


def test_change_staged_on_the_change_day_itself_passes(store, monkeypatch):
    put(monkeypatch, league(p01=recipe()))
    tick_record("2027-01-03")
    c = league(p01=recipe())
    c["p01"]["next"] = {"effective": "2027-03-01", "params": recipe(SPY=1.0)}
    put(monkeypatch, c)
    assert entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-03-01") == {}
    assert "p01" in entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-03-02")   # not recorded in time


def test_override_accepts_exactly_that_player_and_recipe(store, monkeypatch):
    put(monkeypatch, league(p01=recipe()))
    tick_record("2027-01-03")
    put(monkeypatch, league(p01=recipe(), p02=recipe(SPY=1.0)))
    over = {**SEASON, "entries_overrides": [{"id": "p02", "recipe": entries.fingerprint(recipe(SPY=1.0))}]}
    refused, new, notes = entries.evaluate(over, entries.raw_roster(SEASON), entries.read_lock("family-league"), "2027-01-10")
    assert refused == {} and new["players"]["p02"]["now"] == entries.fingerprint(recipe(SPY=1.0))
    assert any("p02" in n and "accepted by the owner" in n for n in notes)
    # A different recipe for that id is not covered by the override.
    put(monkeypatch, league(p01=recipe(), p02=recipe(QQQ=1.0)))
    assert "p02" in entries.verdicts(over, entries.raw_roster(SEASON), "2027-01-10")
    # Through the season file, as the owner would do it.
    put(monkeypatch, league(p01=recipe(), p02=recipe(SPY=1.0)))
    monkeypatch.setattr(entries, "SEASON_DIR", store / "cfg")
    (store / "cfg").mkdir()
    (store / "cfg" / "family-league.json").write_text(json.dumps(over))
    tick_record("2027-01-10")
    put(monkeypatch, league(p01=recipe(), p02=recipe(SPY=1.0)))
    assert entries.verdicts(SEASON, entries.raw_roster(SEASON), "2027-01-11") == {}   # now recorded: no override needed
    nickname_free(notes)


def test_roster_check_refuses_by_id_and_prints_the_override(store, monkeypatch, capsys):
    put(monkeypatch, league(p01=recipe()))
    tick_record("2027-01-03")
    put(monkeypatch, league(p01=recipe(SPY=1.0), p02=recipe()))
    raw = Path(os.environ["ARENA_ROSTER_FILE"]).read_text()
    probs, notes, ok = roster_check.check(raw, store, day="2027-01-10")
    assert ok == 0 and len(probs) == 2
    assert probs[0].startswith("p01: changed its recipe outside") and probs[1].startswith("p02: joined after")
    assert entries.fingerprint(recipe(SPY=1.0)) in probs[0] and "entries_overrides" in probs[1]
    nickname_free(probs, notes)
    assert "SPY" not in json.dumps(probs)
    # Before the deadline the check only says when entries close.
    probs, notes, ok = roster_check.check(raw, store, day="2027-01-01")
    assert probs == [] and ok == 2 and any("entries close 2027-01-02" in n for n in notes)
    # Unchanged roster after close: clean.
    put(monkeypatch, league(p01=recipe()))
    probs, _, ok = roster_check.check(Path(os.environ["ARENA_ROSTER_FILE"]).read_text(), store, day="2027-01-10")
    assert probs == [] and ok == 1


def test_season_load_drops_late_player_by_id(store, monkeypatch):
    put(monkeypatch, league(p01=recipe()))
    tick_record("2027-01-03")
    put(monkeypatch, league(p01=recipe(), p07=recipe()))
    monkeypatch.setattr(entries, "DAY", "2027-01-05")
    s = seasons.load("family-league")
    assert s["entries_refused"] == {"p07": "joined after entries closed (2027-01-02)"}
    w = f"{s['name']}: p07 {s['entries_refused']['p07']}, so it sits out"   # the tick's warning (arena/live.py)
    nickname_free(w, s["entries_refused"])


def test_unset_or_broken_roster_records_nothing(store, monkeypatch):
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(""))
    assert tick_record("2027-01-03") == [] and entries.read_lock("family-league") is None
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file("{not json"))
    assert tick_record("2027-01-03") == [] and entries.read_lock("family-league") is None


def test_a_recipe_staged_for_the_opening_day_is_the_opening_recipe():
    """Dec 31 (reset rehearsal): p09's competition recipe was staged in "next" for Jan 4, the League's first day. The
    lock taken after entries closed held the practice recipe, so on Jan 4 the switch looked like an unapproved change
    and the player sat out. The season's first day counts as a switch day."""
    from arena import entries
    season = {"id": "family-league", "mode": "family", "start": "2027-01-04T09:30:00-05:00",
              "rules": {"entries_close": "2027-01-02", "change_days": ["2027-02-01", "2027-03-01"]}}
    practice, comp = {"type": "recipe", "holdings": {"SPY": 1.0}}, {"type": "recipe", "holdings": {"QQQ": 1.0}}
    roster = {"p01": {"params": practice, "next": {"effective": "2027-01-04", "params": comp}}}
    refused, lock, _ = entries.evaluate(season, roster, None, "2027-01-03")
    assert refused == {} and lock["players"]["p01"]["next"][0] == "2027-01-04"
    refused, lock, _ = entries.evaluate(season, roster, lock, "2027-01-04")
    assert refused == {} and lock["players"]["p01"]["now"] == entries.fingerprint(comp)
    other = {"p01": {"params": practice, "next": {"effective": "2027-01-11", "params": comp}}}   # not a switch day
    assert "p01" in entries.evaluate(season, other, None, "2027-01-03")[0]
