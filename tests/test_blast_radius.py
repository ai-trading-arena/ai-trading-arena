"""Blast radius of the live tick (architecture review M1, M2, S1, S3, Dec 23): one bot's error, a failed site build,
an unreadable content file from main, slow rivals or a slow Kalshi never cost the other bots their trades."""
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _day2():
    from arena import calendar as cal
    return datetime(2026, 12, 22, 10, 0, tzinfo=cal.ET)


def _state(store: Path, cid: str, sid: str = "rehearsal") -> dict:
    return json.loads((store / "seasons" / sid / "state" / f"{cid}.json").read_text())


def _lines(store: Path, cid: str, kind: str, sid: str = "rehearsal") -> int:
    f = store / "seasons" / sid / "ledger" / cid / f"{kind}.jsonl"
    return len(f.read_text().splitlines()) if f.exists() else 0


def _runs(store: Path) -> list[dict]:
    return [json.loads(l) for f in sorted((store / "runs").glob("*.jsonl")) for l in f.read_text().splitlines()]


@pytest.fixture(scope="module")
def _day1_base(tmp_path_factory):
    import dry_run
    base = tmp_path_factory.mktemp("day1")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
        mp.setenv("ARENA_ROSTER_FILE", str(tmp_path_factory.getbasetemp() / "no-league-roster.json"))   # module fixture: not the real League
        mp.setenv("STORE_DIR", str(base))   # dry_run sets it too; the context puts the old value back
        dry_run.run(str(base), days=1)
    return base


@pytest.fixture
def day1(_day1_base, tmp_path, monkeypatch):
    """A store after one dress-rehearsal tick (Dec 21), ready for a second tick on Dec 22 (a fresh copy per test)."""
    import shutil
    import dry_run
    store = tmp_path / "store"
    shutil.copytree(_day1_base, store)
    monkeypatch.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
    monkeypatch.setenv("STORE_DIR", str(store))
    dry_run.stay_offline(monkeypatch, settled=True)   # the day-2 tick runs offline, as the rehearsal's second day does
    return store


def test_one_bot_error_skips_only_that_bot(day1, monkeypatch):
    from arena import live, store
    before = _state(day1, "steady")
    eq_before = {c: _lines(day1, c, "equity") for c in ("steady", "aggressive")}
    real = store.save_state

    def save_state(sid, cid, st):   # fails after the bot's trades and equity point were appended to its ledgers
        if cid == "steady":
            raise RuntimeError("boom in the test")
        real(sid, cid, st)
    monkeypatch.setattr(store, "save_state", save_state)
    rep = live.tick(_day2())
    assert "Steady skipped this update: RuntimeError: boom in the test" in rep["warnings"]
    assert next(r for r in rep["seasons"] if r["id"] == "rehearsal")["competitors"]["steady"] == "skipped (error)" and not rep["nothing_saved"]
    assert _state(day1, "steady") == before                                   # its last saved state stays
    assert _lines(day1, "steady", "equity") == eq_before["steady"]             # and its half-written ledger lines are undone
    assert _state(day1, "aggressive")["last_decision"] == "2026-12-22"         # everyone else traded and saved
    assert _lines(day1, "aggressive", "equity") == eq_before["aggressive"] + 1
    assert any("Steady skipped this update" in w for w in _runs(day1)[-1]["warnings"])


def test_private_league_error_shows_type_only(day1, monkeypatch):
    from arena import live, season
    monkeypatch.setattr(season, "is_public", lambda s: s["id"] != "family-practice")

    def boom(*a, **k):
        raise KeyError("a private detail")
    real = live.run_competitor
    monkeypatch.setattr(live, "run_competitor", lambda t, s, cid, *a: boom() if s["id"] == "family-practice" else real(t, s, cid, *a))
    rep = live.tick(_day2())
    w = [x for x in rep["warnings"] if "skipped this update" in x]
    assert w and all(x.endswith(": KeyError") for x in w) and not any("private detail" in x for x in rep["warnings"])


def test_nothing_saved_only_when_every_bot_fails(day1, monkeypatch):
    from arena import live

    def boom(*a, **k):
        raise ValueError("all down")
    monkeypatch.setattr(live, "run_competitor", boom)
    monkeypatch.setattr(live, "_tick_prediction", boom)
    rep = live.tick(_day2())
    assert rep["nothing_saved"] is True
    assert _runs(day1)[-1]["t"] == rep["time"]   # the run log still has the tick


def test_site_build_failure_keeps_last_site_and_saves_state(day1, monkeypatch):
    from arena import live, site
    summary = (day1 / "site" / "summary.json").read_bytes()
    def build(rep=None):
        from arena import store
        store.write_site("new_file.json", {"half": "written"})
        store.write_site("summary.json", {"half": "written"})
        raise TypeError("site bug")
    monkeypatch.setattr(site, "build", build)
    rep = live.tick(_day2())
    assert (day1 / "site" / "summary.json").read_bytes() == summary and not (day1 / "site" / "new_file.json").exists()
    assert rep["site_built"] is False and not rep["nothing_saved"]
    assert any("website kept its last version" in w and "TypeError" in w for w in rep["warnings"])
    assert _state(day1, "aggressive")["last_decision"] == "2026-12-22"
    assert any("website kept its last version" in w for w in _runs(day1)[-1]["warnings"])


def test_bad_content_files_never_stop_the_tick(day1, monkeypatch, tmp_path):
    """Content overlaid from main skips CI: broken reports, calendar and pick give warnings, never a stopped tick."""
    from arena import claude_pick, live, site
    reports = tmp_path / "reports_qx"
    reports.mkdir()
    (reports / "changes.json").write_text("{not json")
    (reports / "bot_notes.json").write_text(json.dumps(["a list, not an object"]))
    (reports / "league_ideas.json").write_text(json.dumps({"players": ["wrong shape"]}))
    events = tmp_path / "events_qx.json"
    events.write_text("{oops")
    pick = tmp_path / "claude_pick.json"
    pick.write_text('{"as_of": "2026-12-21", "targets": {"SPY": ')
    monkeypatch.setattr(site, "REPORTS_DIR", reports)
    monkeypatch.setattr(site, "EVENTS_FILE", events)
    monkeypatch.setattr(claude_pick, "PATH", pick)
    rep = live.tick(_day2())
    assert not rep["nothing_saved"] and rep["site_built"] is True
    assert _state(day1, "aggressive")["last_decision"] == "2026-12-22"
    assert "Claude's Pick held: no fresh pick" in rep["warnings"]
    for name in ("changes.json", "bot_notes.json", "events_qx.json"):
        assert any(w.startswith(name) and "could not be read" in w for w in rep["warnings"]), name
    summary = json.loads((day1 / "site" / "summary.json").read_text())
    assert summary["bots"] and summary["events"] == []
    assert any("changes.json" in w for w in summary["tick"]["warnings"])     # on the site's health line too
    assert any("changes.json" in w for w in _runs(day1)[-1]["warnings"])     # and in the run log


@pytest.mark.parametrize("text,want", [
    ("{oops", []),
    (json.dumps([1]), []),
    (json.dumps({"events": "x"}), []),
    (json.dumps({"events": [{"date": 5}, "x", {"kind": "fed"}, {"date": "2026-12-30", "kind": "fed"}]}), ["2026-12-30"]),
])
def test_event_calendar_shapes(monkeypatch, tmp_path, text, want):
    from arena import site
    f = tmp_path / "events.json"
    f.write_text(text)
    monkeypatch.setattr(site, "EVENTS_FILE", f)
    assert [e["date"] for e in site._event_list()] == want


def test_change_rows_without_a_bot_are_skipped(day1, monkeypatch, tmp_path):
    from arena import site
    reports = tmp_path / "reports_qx"
    reports.mkdir()
    (reports / "changes.json").write_text(json.dumps([{"what": "no bot"}, "a string", {"bot": "steady", "what": "ok"}]))
    monkeypatch.setattr(site, "REPORTS_DIR", reports)
    out = site.build(None)
    assert [c["what"] for c in out["bots"]["steady"]["changes"]] == ["ok"]


def test_bad_backtest_and_odds_files_are_skipped(tmp_path, monkeypatch):
    from arena import config, site, tickctx
    bt = tmp_path / "backtest"
    bt.mkdir()
    (bt / "results.json").write_text(json.dumps({"generated": "x"}))   # missing keys
    (bt / "odds.json").write_text("{")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    tickctx.start()
    assert site._backtest() is None
    assert site._load_optional(bt / "odds.json", None) is None
    assert any("results.json" in w for w in tickctx.peek()) and any("odds.json" in w for w in tickctx.peek())
    tickctx.stop()


def test_events_loader_in_strategies_never_raises(monkeypatch, tmp_path):
    import pandas as pd
    from arena import config, strategies
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "events.json").write_text('{"events": [{"date": "2026-01-01"}]}')   # no kind
    monkeypatch.setattr(config, "ROOT", tmp_path)
    assert not strategies._fed_eve(pd.date_range("2026-01-01", periods=3)).any()


# ---- overlay_content.sh keeps the live copy of JSON that doesn't parse ----

def _git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=qx", "-c", "user.email=qx@example.invalid", *args], cwd=cwd, check=True,
                   capture_output=True, text=True)


def test_overlay_keeps_live_copy_of_broken_json(tmp_path):
    origin, live = tmp_path / "origin.git", tmp_path / "live"
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    live.mkdir()
    _git(live, "init", "-q", "-b", "live")
    (live / "reports").mkdir()
    (live / "reports" / "changes.json").write_text('[{"bot": "steady"}]')
    (live / "data").mkdir()
    (live / "data" / "events.json").write_text('{"events": []}')
    _git(live, "add", "-A")
    _git(live, "commit", "-qm", "live")
    _git(live, "remote", "add", "origin", str(origin))
    _git(live, "push", "-q", "origin", "live:main")
    work = tmp_path / "main"
    _git(tmp_path, "clone", "-q", "-b", "main", str(origin), str(work))
    (work / "reports" / "changes.json").write_text('[{"bot": "steady"},')          # broken on main
    (work / "reports" / "bot_notes.json").write_text("{nope")                     # broken and new on main
    (work / "reports" / "fine.json").write_text('{"ok": 1}')
    (work / "data" / "events.json").write_text('{"events": [{"date": "2027-01-28", "kind": "fed"}]}')
    _git(work, "add", "-A")
    _git(work, "commit", "-qm", "main")
    _git(work, "push", "-q", "origin", "main")
    r = subprocess.run(["bash", str(ROOT / "scripts" / "overlay_content.sh")], cwd=live, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (live / "reports" / "changes.json").read_text() == '[{"bot": "steady"}]'            # the live copy
    assert not (live / "reports" / "bot_notes.json").exists()                                   # live has none
    assert json.loads((live / "reports" / "fine.json").read_text()) == {"ok": 1}                # good content still comes
    assert "2027-01-28" in (live / "data" / "events.json").read_text()
    assert "reports/changes.json from main is not valid JSON" in r.stdout
    assert "reports/bot_notes.json from main is not valid JSON" in r.stdout


# ---- rivals: at most hourly, one 20 s budget, never raises ----

def _rival_cfg(tmp_path, n=3):
    cfg = tmp_path / "rivals.json"
    cfg.write_text(json.dumps({"rivals": [{"name": f"Qxteam{i}", "scoreboard_url": f"https://qxteam{i}.github.io/a/"} for i in range(n)]}))
    return cfg


def _summary(start="2026-12-21T09:30:00-05:00"):
    return {"seasons": [{"id": "rehearsal", "mode": "rehearsal", "start": start, "starting_cash": 100000,
                         "competitors": [{"id": "rocket", "name": "Qx Rocket", "after_tax": 101000, "return_pct": 0.01,
                                          "detail": "rehearsal/rocket.json"}]}]}


def test_rivals_fetch_at_most_hourly(tmp_path, monkeypatch):
    from arena import rivals
    cfg, calls = _rival_cfg(tmp_path, 1), []
    monkeypatch.setattr(rivals, "_get_json", lambda url, host: calls.append(url) or _summary())
    monkeypatch.setenv("RIVALS_FETCH", "1")
    assert rivals.publish(tmp_path / "site", {"start": "2026-12-21"}, cfg) is not None and len(calls) == 1
    assert rivals.publish(tmp_path / "site", {"start": "2026-12-21"}, cfg) is None and len(calls) == 1   # fresh: kept
    f = tmp_path / "site" / "rivals.json"
    old = json.loads(f.read_text())
    old["fetched_at"] = "2026-01-01T00:00:00+00:00"
    f.write_text(json.dumps(old))
    assert rivals.publish(tmp_path / "site", {"start": "2026-12-21"}, cfg) is not None and len(calls) == 2
    cfg.write_text(json.dumps({"rivals": [{"name": "Qxother", "scoreboard_url": "https://qxother.github.io/a/"}]}))
    assert rivals.publish(tmp_path / "site", {"start": "2026-12-21"}, cfg) is not None and len(calls) == 3   # new team list


def test_rivals_share_one_time_budget(tmp_path, monkeypatch):
    from arena import rivals
    cfg = _rival_cfg(tmp_path, 3)

    def slow(url, host):
        time.sleep(0.7)
        return _summary()
    monkeypatch.setattr(rivals, "_get_json", slow)
    monkeypatch.setattr(rivals, "BUDGET_S", 1.5)
    monkeypatch.setenv("RIVALS_FETCH", "1")
    t0 = time.monotonic()
    out = rivals.publish(tmp_path / "site", {"start": "2026-12-21"}, cfg)
    assert time.monotonic() - t0 < 2.5
    assert [t.get("error") for t in out["teams"]] == [None, "down", "down"]


def test_rival_budget_counts_fair_start_curves_and_reuses_bases(tmp_path, monkeypatch):
    from arena import rivals
    team = rivals.sanitize(_summary("2026-12-19T09:30:00-05:00"))
    team.update(name="Qxteam0", _base="https://qxteam0.github.io/a/data/", _host="qxteam0.github.io")
    spent = rivals.Budget(0)
    assert rivals.fair_start([team], "2026-12-21", get=spent) == "2026-12-21" and "base" not in team["bots"][0]
    prev = [{"name": "Qxteam0", "base_day": "2026-12-21", "bots": [{"id": "rocket", "base": 100500.0}]}]
    assert rivals.fair_start([team], "2026-12-21", get=spent, prev=prev) == "2026-12-21"
    assert team["bots"][0]["base"] == 100500.0 and team["base_day"] == "2026-12-21"   # no request needed


def test_rivals_never_raise(tmp_path, monkeypatch):
    from arena import rivals, tickctx
    tickctx.start()

    def bad(path):
        raise KeyError("broken")
    monkeypatch.setattr(rivals, "load_config", bad)
    monkeypatch.setenv("RIVALS_FETCH", "1")
    assert rivals.publish(tmp_path / "site", None, tmp_path / "rivals.json") is None
    assert any("rival scoreboards were not refreshed" in w for w in tickctx.drain())
    tickctx.stop()


def test_rivals_skip_when_the_tick_is_short_of_time(tmp_path, monkeypatch):
    from arena import rivals, tickctx
    cfg = _rival_cfg(tmp_path, 1)
    monkeypatch.setattr(rivals, "_get_json", lambda url, host: pytest.fail("fetched with no time left"))
    monkeypatch.setenv("RIVALS_FETCH", "1")
    tickctx.start(5)
    assert rivals.publish(tmp_path / "site", None, cfg) is None
    assert any("running low on time" in w for w in tickctx.drain())
    tickctx.stop()


# ---- one time budget for the tick ----

def test_kalshi_requests_stop_when_the_budget_is_spent(monkeypatch):
    from arena import kalshi, tickctx
    monkeypatch.setattr(kalshi, "safe_get", lambda *a, **k: pytest.fail("requested with no time left"))
    tickctx.start(0)
    with pytest.raises(TimeoutError):
        kalshi._get("/markets")
    tickctx.stop()


def test_kalshi_timeout_capped_by_the_budget(monkeypatch):
    from arena import kalshi, tickctx
    seen = {}

    class R:
        status_code = 200

        def json(self):
            return {"ok": 1}

        def raise_for_status(self):
            pass
    monkeypatch.setattr(kalshi, "safe_get", lambda url, **k: seen.update(k) or R())
    monkeypatch.setattr(kalshi.time, "sleep", lambda s: None)
    tickctx.start(12)
    assert kalshi._get("/markets") == {"ok": 1} and seen["timeout"] <= 12
    tickctx.stop()
    kalshi._get("/markets")
    assert seen["timeout"] == 30


def test_crystal_ball_skips_its_scan_when_time_is_short(day1, monkeypatch):
    from arena import kalshi, live, tickctx
    monkeypatch.setattr(kalshi, "closing_soon", lambda *a, **k: pytest.fail("scanned with no time left"))
    monkeypatch.setattr(kalshi, "markets", lambda *a, **k: pytest.fail("scanned with no time left"))
    real = tickctx.start
    monkeypatch.setattr(tickctx, "start", lambda seconds=1: real(1))   # a tick with 1 second to spare
    rep = live.tick(_day2())
    assert "Crystal Ball skipped its market scan: this update was running low on time" in rep["warnings"]
    assert _state(day1, "crystal")["trades"] and not rep["nothing_saved"]


def test_kalshi_series_list_cached_for_the_day(tmp_path, monkeypatch):
    from arena import live
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    monkeypatch.setenv("KALSHI_CACHE_DIR", str(tmp_path / "kc"))
    calls = []

    class K:
        @staticmethod
        def series_in(cats):
            calls.append(cats)
            return {"KXQX": "Climate and Weather"}
    assert live._series_today(K, "all", "2026-12-22") == {"KXQX": "Climate and Weather"}
    assert live._series_today(K, "all", "2026-12-22") == {"KXQX": "Climate and Weather"} and len(calls) == 1
    live._series_today(K, ["Climate and Weather"], "2026-12-22")   # other categories: fetched again
    live._series_today(K, "all", "2026-12-23")                     # a new day: fetched again
    assert len(calls) == 3
    (tmp_path / "kc" / "kalshi_series.json").write_text("{broken")
    assert live._series_today(K, "all", "2026-12-23") and len(calls) == 4


def test_tickctx_budget():
    from arena import tickctx
    tickctx.stop()
    assert tickctx.left() == float("inf") and tickctx.cap(20) == 20
    tickctx.start(10)
    assert 9 < tickctx.left() <= 10 and tickctx.cap(45, reserve=5) <= 5 and tickctx.cap(1) == 1
    tickctx.warn("qx")
    tickctx.warn("qx")
    assert tickctx.drain() == ["qx"] and tickctx.drain() == []
    tickctx.stop()


# ---- tests never touch the network (tests/conftest.py) ----

def test_network_is_blocked_in_tests():
    import requests
    from arena import kalshi, safety
    NetworkBlocked = RuntimeError   # tests/conftest.py's NetworkBlocked is a RuntimeError
    with pytest.raises(NetworkBlocked, match="must not use the network"):
        requests.get("https://api.elections.kalshi.com/trade-api/v2/series")
    with pytest.raises(NetworkBlocked, match="must not use the network"):
        safety.safe_get("https://query1.finance.yahoo.com/v8/x")
    with pytest.raises(NetworkBlocked, match="must not use the network"):
        kalshi._get("/series")
    import socket
    s = socket.socket()
    try:
        with pytest.raises(NetworkBlocked, match="must not use the network"):
            s.connect(("192.0.2.1", 443))
    finally:
        s.close()
