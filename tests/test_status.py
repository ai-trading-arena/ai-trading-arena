"""The expected schedule (config/schedule.json), the end-of-tick self-check and status.json (architecture review P0
items 1, 2 and 6, Dec 24): calendar-aware verdicts at fake times, the dead-man check, ids only, never failing a tick.
Hermetic: a fake data branch and fake content in tmp_path, a fixed clock, no network."""
import sys
import json
import os
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from arena import calendar as cal, monitor, schedule

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _w(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj))


def _prev_td(d: date) -> date:
    d -= timedelta(days=1)
    while not cal.is_trading_day(d):
        d -= timedelta(days=1)
    return d


def make_arena(tmp_path, monkeypatch, now: datetime, tick_ago=timedelta(minutes=8), decided: dict | None = None,
               rows: list[dict] | None = None):
    """A healthy arena at `now` (practice seasons live): a fresh tick, every account decided when it should have,
    and the content main should have by then."""
    store, root = tmp_path / "store", tmp_path / "repo"
    monkeypatch.setenv("STORE_DIR", str(store))
    today = now.date()
    stock_day = today if cal.is_trading_day(today) and now >= schedule.at(today, "09:45") else _prev_td(today)
    cb_day = today if now >= schedule.at(today, "10:00") else today - timedelta(days=1)
    t = (now - tick_ago).isoformat()
    rows = rows if rows is not None else [{"t": t, "session": cal.session(now - tick_ago), "seconds": 40, "source": "alpaca",
                                           "trades": 0, "warnings": []}]
    _w(store / "runs" / f"{now:%Y-%m}.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
    decided = decided or {}
    for cid in ("qxbot", "qxother"):
        _w(store / "seasons" / "rehearsal" / "state" / f"{cid}.json",
           {"cash": 100000.0, "start_cash": 100000.0, "lots": {}, "last_decision": decided.get(cid, stock_day.isoformat())})
    _w(store / "seasons" / "rehearsal" / "state" / "qxball.json",
       {"kind": "event", "cash": 100000.0, "start_cash": 100000.0, "positions": {},
        "last_decision": decided.get("qxball", cb_day.isoformat())})
    _w(store / "site" / "summary.json", {"tick": {"time": t}})
    bar = today if cal.is_trading_day(today) and now >= datetime.combine(today, cal.close_time(today), cal.ET) + timedelta(hours=10) else _prev_td(today)
    _w(root / "data" / "history" / "SPY.csv", f"Date,Open,High,Low,Close,Volume\n{bar},1,1,1,1,1\n")
    _w(root / "data" / "events.json", {"updated": (now - timedelta(hours=6)).isoformat(), "events": [], "problems": []})
    _w(root / "data" / "backtest" / "results.json", {"generated": (now - timedelta(hours=6)).isoformat()})
    _w(root / "config" / "claude_pick.json", {"as_of": _prev_td(today + timedelta(days=1)).isoformat() if now.hour >= 23 else _prev_td(today).isoformat(),
                                              "reasoning": "Qx test pick.", "targets": {"SPY": 0.4}})
    _w(root / "reports" / "CHANGELOG.md", f"# Changelog\n\n- {today}: Qx test line.\n")
    return store, root


def levels(res):
    return {c["key"]: c["level"] for c in res["checks"]}


def bad(res):
    return {c["key"]: c["level"] for c in res["checks"] if c["level"] != "OK"}


# ---- the spec itself ----

def test_schedule_file_matches_the_defaults_and_covers_every_process():
    raw = json.loads((ROOT / "config" / "schedule.json").read_text())
    strip = lambda d: {k: strip(v) if isinstance(v, dict) else v for k, v in d.items() if not k.startswith("_")}
    raw = strip(raw)
    # The built-in fallback is the same table, so a broken file changes nothing but adds a WARN.
    for k, v in schedule.DEFAULTS.items():
        if k != "workflows":
            assert raw[k] == v, k
    # Every workflow that runs on its own is judged by some section of the table.
    scheduled = {p.name for p in (ROOT / ".github" / "workflows").glob("*.yml") if "schedule:" in p.read_text()}
    scheduled |= {"ci.yml", "pages.yml"}   # every push, and dispatched by promote
    assert scheduled <= set(raw["workflows"]), scheduled - set(raw["workflows"])
    for wf, section in raw["workflows"].items():
        assert section in raw, (wf, section)
    assert "\u2014" not in (ROOT / "config" / "schedule.json").read_text()


def test_broken_schedule_file_falls_back_and_says_so(tmp_path):
    bad_file = tmp_path / "schedule.json"
    bad_file.write_text("{ not json")
    sc = schedule.load(bad_file)
    assert sc["tick"]["market"]["warn_gap_min"] == 25


def test_heartbeat_reads_the_same_table():
    import importlib.util
    spec = importlib.util.spec_from_file_location("hb", ROOT / "scripts" / "heartbeat_mode.py")
    hb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hb)
    sc = schedule.load()["heartbeat"]
    assert hb.MARKET_INTERVAL == sc["market_every_min"] * 60 and hb.OFFHOURS_INTERVAL == sc["offhours_every_min"] * 60
    w = schedule.market_window(date(2026, 12, 24))
    assert hb._window(date(2026, 12, 24)) == w and f"{w[1]:%H:%M}" == "13:50"


@pytest.mark.parametrize("d,kind", [(date(2026, 12, 22), "trading day"), (date(2026, 12, 24), "half day"),
                                    (date(2026, 12, 25), "holiday"), (date(2026, 12, 26), "weekend")])
def test_day_plan_is_calendar_aware(d, kind):
    plan = schedule.plan(d)
    text = " ".join(e["what"] for e in plan)
    assert schedule.day_kind(d) == kind
    assert ("every live stock bot decides" in text) == (kind in ("trading day", "half day"))
    assert ("family card" in text) == (d.weekday() == 5)
    assert ("nightly" in text) == (d.weekday() < 5)          # Dec 25 still runs the nightly (no new bar, harmless)
    assert "Crystal Ball" in text                             # every day
    if kind == "half day":
        assert any(e["at"] == "13:00" and "early" in e["what"] for e in plan)


# ---- verdicts at fake times ----

def test_normal_market_day(tmp_path, monkeypatch):
    now = datetime(2026, 12, 22, 14, 0, tzinfo=cal.ET)
    root = make_arena(tmp_path, monkeypatch, now)[1]
    res = monitor.status(now, root)
    assert bad(res) == {} and res["verdict"] == "All OK"


def test_half_day_switches_to_hourly_after_the_early_close(tmp_path, monkeypatch):
    # Dec 24 closes at 1 PM: market mode ends 1:50 PM, so at 3 PM a 75-minute gap is normal (it would FAIL at 3 PM
    # on a full day, when ticks still come every 15 minutes).
    now = datetime(2026, 12, 24, 15, 0, tzinfo=cal.ET)
    root = make_arena(tmp_path, monkeypatch, now, tick_ago=timedelta(minutes=75))[1]
    assert levels(monitor.status(now, root))["tick_age"] == "OK"
    full = datetime(2026, 12, 23, 15, 0, tzinfo=cal.ET)
    root = make_arena(tmp_path, monkeypatch, full, tick_ago=timedelta(minutes=75))[1]
    assert levels(monitor.status(full, root))["tick_age"] == "FAIL"
    # Before the early close the 15-minute rule holds.
    noon = datetime(2026, 12, 24, 12, 30, tzinfo=cal.ET)
    root = make_arena(tmp_path, monkeypatch, noon, tick_ago=timedelta(minutes=30))[1]
    assert levels(monitor.status(noon, root))["tick_age"] == "WARN"


def test_holiday_needs_no_stock_decision_but_crystal_ball_still_scans(tmp_path, monkeypatch):
    now = datetime(2026, 12, 25, 11, 30, tzinfo=cal.ET)   # Christmas: market closed, Kalshi open
    store, root = make_arena(tmp_path, monkeypatch, now, tick_ago=timedelta(minutes=50))
    res = monitor.status(now, root)
    assert bad(res) == {}, bad(res)
    _w(store / "seasons" / "rehearsal" / "state" / "qxball.json",
       {"kind": "event", "cash": 100000.0, "start_cash": 100000.0, "positions": {}, "last_decision": "2026-12-24"})
    assert levels(monitor.status(now, root))["missed_decision"] == "FAIL"   # no scan by 11 AM: FAIL the same day


def test_weekend_is_quiet(tmp_path, monkeypatch):
    now = datetime(2026, 12, 26, 14, 0, tzinfo=cal.ET)    # Saturday: Thursday's (half day) decisions stand
    root = make_arena(tmp_path, monkeypatch, now, tick_ago=timedelta(minutes=70))[1]
    res = monitor.status(now, root)
    assert bad(res) == {}, bad(res)
    assert levels(monitor.status(now + timedelta(hours=2), root))["tick_age"] == "FAIL"   # 3 h 10 min: the clock stopped


def test_first_tick_of_a_market_day(tmp_path, monkeypatch):
    now = datetime(2026, 12, 22, 9, 20, tzinfo=cal.ET)
    root = make_arena(tmp_path, monkeypatch, now, tick_ago=timedelta(minutes=69))[1]   # last tick 8:11, none since 9:00
    assert levels(monitor.status(now, root))["first_tick"] == "WARN"
    assert levels(monitor.status(now.replace(minute=35), root))["first_tick"] == "FAIL"
    assert "first_tick" not in levels(monitor.status(now.replace(hour=9, minute=10), root))


def test_missed_decision_fails_the_same_day(tmp_path, monkeypatch):
    now = datetime(2026, 12, 24, 10, 35, tzinfo=cal.ET)   # the half day: decisions are still due at 9:45
    root = make_arena(tmp_path, monkeypatch, now, decided={"qxbot": "2026-12-23"})[1]
    res = monitor.status(now, root)
    assert levels(res)["missed_decision"] == "FAIL" and "rehearsal/qxbot" in monitor.text(res)
    assert levels(monitor.status(now.replace(minute=10), root))["late_decision"] == "WARN"
    assert "late_decision" not in levels(monitor.status(now.replace(hour=9, minute=55), root))


def test_player_who_joins_mid_season_owes_nothing_before_joining(tmp_path, monkeypatch):
    """Dec 25: four League players joined on the holiday and were wrongly reported as missing Dec 24's decision."""
    now = datetime(2026, 12, 25, 12, 43, tzinfo=cal.ET)
    store, root = make_arena(tmp_path, monkeypatch, now)
    new = {"cash": 100000.0, "start_cash": 100000.0, "lots": {}}

    def join(created):
        _w(store / "seasons" / "rehearsal" / "state" / "qxnew.json", {**new, "meta": {"created": created}})
    join("2026-12-25T12:37:13-05:00")
    assert bad(monitor.status(now, root)) == {}
    # Joining after the half day's 1 PM close owes nothing for that day; joining before it does.
    join("2026-12-24T13:05:00-05:00")
    assert bad(monitor.status(now, root)) == {}
    join("2026-12-24T12:37:00-05:00")
    assert levels(monitor.status(now, root))["missed_day"] == "FAIL"
    # From the next trading day (Mon Dec 28) the usual rule holds for the holiday joiner too.
    join("2026-12-25T12:37:13-05:00")
    mon = datetime(2026, 12, 28, 10, 35, tzinfo=cal.ET)
    root = make_arena(tmp_path, monkeypatch, mon)[1]
    lv = levels(monitor.status(mon, root))
    assert lv["missed_decision"] == "FAIL" and "missed_day" not in lv


def test_crystal_ball_that_opens_mid_season_owes_nothing_before_opening(tmp_path, monkeypatch):
    now = datetime(2026, 12, 23, 10, 40, tzinfo=cal.ET)
    store, root = make_arena(tmp_path, monkeypatch, now)
    for created, level in (("2026-12-22T17:00:00-05:00", None), ("2026-12-22T11:00:00-05:00", "FAIL")):
        _w(store / "seasons" / "rehearsal" / "state" / "qxball.json",
           {"kind": "event", "cash": 100000.0, "start_cash": 100000.0, "positions": {}, "meta": {"created": created}})
        assert levels(monitor.status(now, root)).get("missed_day") == level


def test_pending_bot_is_never_due(tmp_path, monkeypatch):
    now = datetime(2026, 12, 22, 14, 0, tzinfo=cal.ET)
    store, root = make_arena(tmp_path, monkeypatch, now, decided={"qxbot": "2026-12-19"})
    monkeypatch.setattr(monitor.config, "CONFIG_DIR", tmp_path / "cfg")
    _w(tmp_path / "cfg" / "seasons" / "rehearsal.json", {"id": "rehearsal", "start": "2026-12-21T09:30:00-05:00",
                                                         "end": "2027-01-03T23:59:00-05:00", "competitors": {"qxbot": {"pending": True}}})
    lv = levels(monitor.status(now, root))
    assert "missed_day" not in lv and "missed_decision" not in lv


def test_bot_that_skips_every_update(tmp_path, monkeypatch):
    now = datetime(2026, 12, 22, 14, 0, tzinfo=cal.ET)
    crash = "Qxbot skipped this update: KeyError('QXFAKE')"
    kalshi = "Crystal Ball skipped this update: prediction-market data problem (Timeout)"
    rows = [{"t": (now - timedelta(minutes=m)).isoformat(), "session": "regular", "source": "alpaca",
             "warnings": [crash, kalshi] if m < 40 else []} for m in (68, 53, 38, 23, 8)]
    root = make_arena(tmp_path, monkeypatch, now, rows=rows)[1]
    res = monitor.status(now, root)
    lv = levels(res)
    assert lv["bot_skips"] == "FAIL" and "Qxbot (3 in a row" in monitor.text(res)
    assert "Crystal Ball (" not in monitor.text(res)          # a Kalshi outage is the kalshi check's job
    rows[-2]["warnings"] = []
    root = make_arena(tmp_path, monkeypatch, now, rows=rows)[1]
    lv = levels(monitor.status(now, root))
    assert lv.get("bot_skip") == "WARN" and "bot_skips" not in lv


def test_yahoo_backup_once_is_a_warn_not_a_fail(tmp_path, monkeypatch):
    now = datetime(2026, 12, 22, 14, 0, tzinfo=cal.ET)
    rows = [{"t": (now - timedelta(minutes=m)).isoformat(), "session": "regular", "seconds": 30,
             "source": "yahoo (backup)" if m == 120 else "alpaca", "warnings": []} for m in range(248, 0, -15)]
    root = make_arena(tmp_path, monkeypatch, now, rows=rows)[1]
    lv = levels(monitor.status(now, root))
    assert "health" not in lv and "backup_prices" not in lv
    for r in rows[-5:-1]:
        r["source"] = "yahoo (backup)"
    root = make_arena(tmp_path, monkeypatch, now, rows=rows)[1]
    assert levels(monitor.status(now, root))["backup_prices"] == "FAIL"   # 5 in 24 h: more than 3


def _ci(sha, conclusion, created, updated=None):
    return {"path": ".github/workflows/ci.yml", "name": "CI", "status": "completed", "conclusion": conclusion,
            "created_at": created, "updated_at": updated or created, "head_branch": "main", "event": "push", "head_sha": sha}


def test_live_behind_main_after_a_green_ci(tmp_path, monkeypatch):
    now = datetime(2026, 12, 22, 14, 0, tzinfo=cal.ET)    # 19:00 UTC
    root = make_arena(tmp_path, monkeypatch, now)[1]
    runs = {"workflow_runs": [_ci("b" * 40, "success", "2026-12-22T18:10:00Z", "2026-12-22T18:20:00Z"),
                              _ci("a" * 40, "success", "2026-12-22T15:00:00Z"),
                              {"path": ".github/workflows/heartbeat.yml", "status": "in_progress", "created_at": "2026-12-22T14:00:00Z"}]}
    lv = levels(monitor.status(now, root, runs=runs, live_sha="a" * 40))
    assert lv["live_lag"] == "FAIL"                            # green 40 minutes ago, live still on the old commit
    assert "live_lag" not in levels(monitor.status(now - timedelta(minutes=25), root, runs=runs, live_sha="a" * 40))
    assert levels(monitor.status(now, root, runs=runs, live_sha="b" * 40))["live_lag"] == "OK"
    assert "live_lag" not in levels(monitor.status(now, root, runs=runs))   # no live commit given: not judged
    # A red CI on main: live rightly stays put (WARN); the evening before a season opens it is a FAIL.
    runs["workflow_runs"].insert(0, _ci("c" * 40, "failure", "2026-12-22T18:40:00Z"))
    assert levels(monitor.status(now, root, runs=runs, live_sha="b" * 40))["run:ci.yml"] == "WARN"
    jan3 = datetime(2027, 1, 3, 20, 0, tzinfo=cal.ET)
    assert levels(monitor.status(jan3, root, runs=runs, live_sha="b" * 40))["run:ci.yml"] == "FAIL"


# ---- status.json ----

def test_status_file_ids_only_since_and_needs_owner(tmp_path, monkeypatch):
    now = datetime(2026, 12, 22, 14, 0, tzinfo=cal.ET)
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(json.dumps({"competitors": {"p01": {"name": "Qxnick Zed"}}})))
    monkeypatch.setenv("PRIVATE_WORDS", "Qxsecret")
    w = ["Qxnick Zed skipped this update: ValueError", "League practice: the player list (roster secret) could not be read, so its players sat out this update",
         "Qxbot held off trading: Qxsecret price missing"]
    rows = [{"t": (now - timedelta(minutes=m)).isoformat(), "session": "regular", "source": "alpaca", "warnings": w} for m in (23, 8)]
    store, root = make_arena(tmp_path, monkeypatch, now, rows=rows)
    doc = monitor.write_status(store, monitor.status(now, root), live_sha="f" * 40)
    for f in (store / "status.json", store / "site" / "status.json"):
        raw = f.read_text()
        assert "Qxnick" not in raw and "Qxsecret" not in raw and "\u2014" not in raw
    lines = {c["id"]: c for c in doc["checks"]}
    assert "p01 (2 in a row" in lines["bot_skips"]["text"]
    assert lines["held"]["text"] == monitor.HIDDEN
    assert lines["roster"]["needs_owner"] and not lines["bot_skips"]["needs_owner"] and doc["needs_owner"]
    assert doc["overall"] == "FAIL" and doc["code"] == "f" * 12 and doc["day"] == "trading day" and doc["mode"] == "market"
    # since-when: carried forward while a check keeps its level, reset when it changes.
    later = now + timedelta(minutes=15)
    rows.append({"t": (later - timedelta(minutes=1)).isoformat(), "session": "regular", "source": "alpaca", "warnings": w[1:2]})
    _w(store / "runs" / f"{now:%Y-%m}.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
    doc2 = monitor.write_status(store, monitor.status(later, root))
    l2 = {c["id"]: c for c in doc2["checks"]}
    assert l2["roster"]["since"] == lines["roster"]["since"] == now.isoformat(timespec="seconds")
    assert doc2["overall_since"] == doc["overall_since"]
    assert "bot_skips" not in l2


def test_status_summary_and_stale_times(tmp_path, monkeypatch):
    now = datetime(2026, 12, 22, 14, 0, tzinfo=cal.ET)
    store, root = make_arena(tmp_path, monkeypatch, now)
    doc = monitor.write_status(store, monitor.status(now, root))
    assert doc["overall"] == "OK" and doc["summary"] == "All systems normal"
    assert doc["stale_warn_after"].startswith("2026-12-22T14:3") and doc["stale_fail_after"].startswith("2026-12-22T15:0")
    site = json.loads((store / "site" / "status.json").read_text())
    assert site["generated"] == doc["generated"] and site["checks"]


@pytest.mark.parametrize("gen,at,want", [
    ("2026-12-22T09:45", "2026-12-22T10:00", "OK"),     # market hours: 15 minutes
    ("2026-12-22T09:45", "2026-12-22T10:20", "WARN"),   # 35 minutes (over 30)
    ("2026-12-22T09:45", "2026-12-22T10:50", "FAIL"),   # 65 minutes (over 60): the arena is down
    ("2026-12-22T08:11", "2026-12-22T09:20", "OK"),     # market mode just began: the hourly rule still holds
    ("2026-12-22T08:11", "2026-12-22T09:31", "FAIL"),   # no tick since 8:11 by 9:31
    ("2026-12-22T22:00", "2026-12-22T23:10", "OK"),     # overnight: 75 minutes
    ("2026-12-22T22:00", "2026-12-23T00:00", "WARN"),
    ("2026-12-26T10:00", "2026-12-26T14:00", "FAIL"),   # weekend, 4 hours
    ("2026-12-25T10:00", "2026-12-25T11:10", "OK"),     # holiday: hourly
])
def test_dead_man_check(gen, at, want):
    g = datetime.fromisoformat(gen).replace(tzinfo=cal.ET)
    t = datetime.fromisoformat(at).replace(tzinfo=cal.ET)
    assert monitor.staleness({"generated": g.isoformat()}, t)[0] == want


def test_watch_cli_on_a_stale_or_missing_file(tmp_path, capsys):
    f = tmp_path / "status.json"
    assert monitor.main(["--watch", str(f), "--now", "2026-12-22T10:00:00-05:00"]) == 1
    f.write_text(json.dumps({"generated": "2026-12-22T09:50:00-05:00"}))
    assert monitor.main(["--watch", str(f), "--now", "2026-12-22T10:00:00-05:00"]) == 0
    assert monitor.main(["--watch", str(f), "--now", "2026-12-22T11:30:00-05:00"]) == 1
    assert "looks down" in capsys.readouterr().out


# ---- the tick step never fails the tick ----

def _tick_steps():
    import yaml
    return yaml.safe_load((ROOT / ".github/workflows/tick.yml").read_text())["jobs"]["tick"]["steps"]


def test_self_check_step_is_after_the_update_before_the_save_and_cannot_fail():
    steps = _tick_steps()
    names = [s.get("name") for s in steps]
    i = names.index("Self-check (status.json)")
    assert names.index("Tick and private-words guard") < i < names.index("Save state") < names.index("Assemble site")
    st = steps[i]
    assert st["continue-on-error"] is True and st["timeout-minutes"] <= 3
    assert "FAMILY_LEAGUE" not in st["env"] and "ALPACA_API_KEY" not in st["env"]   # no trading secrets


@pytest.mark.parametrize("python_exit", [0, 1, 3, 124])
def test_tick_status_script_always_exits_zero(tmp_path, python_exit):
    bash = shutil.which("bash")
    (tmp_path / "bin").mkdir()
    fake = tmp_path / "bin" / "python"
    fake.write_text(f"#!/bin/sh\necho fake monitor\nexit {python_exit}\n")
    fake.chmod(0o755)
    (tmp_path / "store").mkdir()
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}
    env.pop("GH_TOKEN", None)
    r = subprocess.run([bash, str(ROOT / "scripts" / "tick_status.sh"), str(tmp_path / "store")], cwd=tmp_path,
                       env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    if python_exit > 1:
        assert "::warning::" in r.stdout
    # And the workflow step around it swallows even a script that fails.
    import test_workflows
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "tick_status.sh").write_text("#!/bin/sh\nexit 7\n")
    (tmp_path / "scripts" / "tick_status.sh").chmod(0o755)
    r = subprocess.run([bash, "-e", "-c", test_workflows._step_script("tick.yml", "Self-check (status.json)")],
                       cwd=tmp_path, env=env, capture_output=True, text=True)
    assert r.returncode == 0


def test_tick_status_script_writes_real_status(tmp_path, monkeypatch):
    """The real script on a fake store: status.json in the store and the site, no secrets needed."""
    now = datetime.now(cal.ET)
    store, _ = make_arena(tmp_path, monkeypatch, now)
    env = {**os.environ, "STORE_DIR": str(store), "PYTHONPATH": str(ROOT)}
    for k in ("GH_TOKEN", "PRIVATE_WORDS", "FAMILY_LEAGUE"):
        env.pop(k, None)
    r = subprocess.run([shutil.which("bash"), str(ROOT / "scripts" / "tick_status.sh"), str(store)], cwd=ROOT,
                       env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    doc = json.loads((store / "status.json").read_text())
    assert doc["overall"] in ("OK", "WARN", "FAIL") and re.match(r"\d{4}-\d\d-\d\dT", doc["generated"])
    assert (store / "site" / "status.json").exists()


def test_tick_status_gives_the_token_to_gh_and_the_word_list_to_the_guard_only(tmp_path):
    """Security scan L3 (Dec 24): the monitor gets neither GH_TOKEN nor PRIVATE_WORDS; gh gets the token, the guard
    the word list (and never the token)."""
    bash = shutil.which("bash")
    (tmp_path / "bin").mkdir()
    log = tmp_path / "seen"
    (tmp_path / "bin" / "python").write_text(
        f'#!/bin/sh\necho "$2 token=${{GH_TOKEN:+yes}} words=${{PRIVATE_WORDS:+yes}}" >> {log}\nexit 0\n')
    (tmp_path / "bin" / "gh").write_text(f'#!/bin/sh\necho "gh token=${{GH_TOKEN:+yes}}" >> {log}\necho "{{}}"\n')
    for f in (tmp_path / "bin").iterdir():
        f.chmod(0o755)
    (tmp_path / "store" / "site").mkdir(parents=True)
    (tmp_path / "store" / "status.json").write_text("{}")
    (tmp_path / "store" / "site" / "status.json").write_text("{}")
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "GH_TOKEN": "x", "REPO": "o/r",
           "PRIVATE_WORDS": "Qxword"}
    r = subprocess.run([bash, str(ROOT / "scripts" / "tick_status.sh"), str(tmp_path / "store")], cwd=tmp_path,
                       env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    seen = log.read_text().splitlines()
    assert "arena.monitor token= words=" in seen and "arena.privacy token= words=yes" in seen
    if shutil.which("jq"):
        assert "gh token=yes" in seen
