"""Practice wrap-up (P-20261223-1): the practice run's standings, frozen once final, plus the words in
reports/practice_wrapup.json, on one screen reachable from the About tab."""
import sys
import json
from pathlib import Path

import pytest

from arena import site

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def comp(cid, at, name=None, final=None, **kw):
    return {"id": cid, "name": name or cid.title(), "after_tax": at, "return_pct": at / 100_000 - 1, "started": True,
            "n_trades": 3, "strategy": kw.pop("strategy", cid), "final": final, **kw}


def season(sid, status, comps):
    return {"id": sid, "name": sid, "mode": "rehearsal", "start": "2026-12-21T09:30:00-05:00",
            "end": "2027-01-03T23:59:00-05:00", "status": status, "starting_cash": 100_000, "competitors": comps}


OFFICIAL = {"source": "official_close", "after_tax": 0}


def official(at):
    return {**OFFICIAL, "after_tax": at}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("STORE_DIR", str(tmp_path / "store"))
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "practice_wrapup.json").write_text(json.dumps({
        "intro": "Practice intro.", "updated": "2027-01-03", "league": "League note.",
        "bugs": [{"what": "A bug.", "fix": "The fix."}, "not a dict", {"fix": "no what"}],
        "bots": {"moonshot": "A line.", "_doc": "skip", "steady": 5}}))
    monkeypatch.setattr(site, "REPORTS_DIR", reports)
    return tmp_path


def test_live_practice_is_practice_so_far(env):
    built = [season("rehearsal", "live", [comp("moonshot", 90_000), comp("sp500", 100_500, benchmark=True), comp("steady", 101_000)]),
             {"id": "season-1", "mode": "official", "status": "upcoming", "competitors": []}]
    w = site.practice_wrapup(built)
    assert w["frozen"] is False
    (s,) = w["seasons"]
    assert s["kind"] == "bots" and [r["id"] for r in s["standings"]] == ["steady", "sp500", "moonshot"]
    assert w["bugs"] == [{"what": "A bug.", "fix": "The fix."}]          # odd rows are skipped, not fatal
    assert w["bots"] == [{"id": "moonshot", "name": "Moonshot", "line": "A line."}]
    assert w["intro"] == "Practice intro." and w["league_note"] == "League note."
    assert (env / "store" / site.PRACTICE_RECORD).exists()


def test_frozen_once_final_and_kept_after_season_1_starts(env):
    bots = season("rehearsal", "finished", [comp("moonshot", 80_000, final=official(81_000)),
                                            comp("crystal", 150_000, final={"source": "settled", "after_tax": 150_000}),
                                            comp("sp500", 100_200, benchmark=True, final=official(100_200))])
    league = season("family-practice", "finished", [comp("p01", 99_000, name="Qxplayer A", owner="family", strategy="recipe",
                                                         final=official(99_100)),
                                                    comp("sp500", 100_200, benchmark=True, final=official(100_200))])
    w = site.practice_wrapup([league, bots])
    assert w["frozen"] is True
    assert [s["kind"] for s in w["seasons"]] == ["bots", "league"]   # the bots first
    moon = next(r for r in w["seasons"][0]["standings"] if r["id"] == "moonshot")
    assert moon["after_tax"] == 81_000 and moon["final"] == "official_close"   # the official final, not the live value
    # Jan 4 onward: the practice seasons are gone or changed, Season 1 is live. The wrap-up stays the same.
    later = site.practice_wrapup([{"id": "season-1", "mode": "official", "status": "live", "competitors": [comp("moonshot", 120_000)]}])
    assert later["seasons"] == w["seasons"] and later["frozen"] is True
    changed = site.practice_wrapup([season("rehearsal", "finished", [comp("moonshot", 1, final=official(1))])])
    assert changed["seasons"] == w["seasons"]


def test_provisional_final_is_not_frozen(env):
    bots = season("rehearsal", "finished", [comp("moonshot", 80_000, final={"source": "live", "after_tax": 80_500}),
                                            comp("sp500", 100_200, benchmark=True, final=official(100_200))])
    w = site.practice_wrapup([bots])
    assert w["frozen"] is False and w["seasons"][0]["official"] is False
    assert w["seasons"][0]["standings"][1]["after_tax"] == 80_500


def test_league_player_missing_from_roster_keeps_its_row(env):
    site.practice_wrapup([season("family-practice", "live", [comp("p01", 101_000, name="Qxplayer A"), comp("p02", 99_000, name="Qxplayer B")])])
    w = site.practice_wrapup([season("family-practice", "live", [comp("p01", 102_000, name="Qxplayer A")])])
    rows = w["seasons"][0]["standings"]
    assert [(r["id"], r["after_tax"]) for r in rows] == [("p01", 102_000), ("p02", 99_000)]


def test_nothing_to_show_and_broken_files(env):
    assert site.practice_wrapup([{"id": "season-1", "mode": "official", "status": "live", "competitors": []}]) is None
    (env / "reports" / "practice_wrapup.json").write_text("{not json")
    (env / "store").mkdir(exist_ok=True)
    (env / "store" / site.PRACTICE_RECORD).write_text("[1, 2")
    w = site.practice_wrapup([season("rehearsal", "live", [comp("steady", 100_000)])])
    assert w["bugs"] == [] and w["bots"] == [] and w["intro"] is None and len(w["seasons"]) == 1


def test_build_writes_the_wrapup(tmp_path, monkeypatch):
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import dry_run
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    from datetime import datetime
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 10, 5)])
    w = json.loads((tmp_path / "site" / "practice_wrapup.json").read_text())
    assert {s["id"] for s in w["seasons"]} == {"rehearsal", "family-practice"}
    assert w["bugs"] and w["bots"]


def test_wrapup_words():
    """The committed words: the right shape, every bot a real Season 1 bot, short, no em dashes."""
    raw = (ROOT / "reports" / "practice_wrapup.json").read_text()
    assert "\u2014" not in raw and "\u2013" not in raw
    w = json.loads(raw)
    assert site._wrapup_text_ok(w)
    s1 = json.loads((ROOT / "config" / "seasons" / "season-1.json").read_text())["competitors"]
    bots = {k for k, c in s1.items() if not c.get("benchmark")}
    assert set(w["bots"]) == bots
    assert all(isinstance(v, str) and len(v) < 260 for v in w["bots"].values())
    assert all(b["what"] and b["fix"] and len(b["what"]) + len(b["fix"]) < 400 for b in w["bugs"])


def test_dashboard_has_the_screen():
    html = (ROOT / "dashboard" / "index.html").read_text()
    about = html.split('id="tab-about"', 1)[1].split("</section>", 1)[0]
    assert 'href="#practice"' in about
    assert 'id="tab-practice"' in html and 'id="practice-body"' in html
    router = (ROOT / "dashboard" / "js" / "router.js").read_text()
    assert 'practice: "practice"' in router and "renderPractice" in router
