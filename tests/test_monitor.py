from pathlib import Path
"""arena.monitor: the "is everything OK right now" check, on a fake data branch, fake content and a fixed clock."""
import json
from datetime import datetime, timedelta

import pytest

from arena import calendar as cal, monitor

NOW = datetime(2026, 12, 22, 14, 0, tzinfo=cal.ET)   # a Tuesday, market hours, practice seasons live


def _w(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj))


@pytest.fixture
def arena(tmp_path, monkeypatch):
    """A healthy arena at NOW: a fresh tick, every account decided today, fresh content on main."""
    store, root = tmp_path / "store", tmp_path / "repo"
    monkeypatch.setenv("STORE_DIR", str(store))
    t = (NOW - timedelta(minutes=8)).isoformat()
    _w(store / "runs" / "2026-12.jsonl", json.dumps({"t": t, "session": "regular", "seconds": 40, "source": "alpaca",
                                                     "trades": 0, "warnings": []}) + "\n")
    for cid in ("qxbot", "qxother"):
        _w(store / "seasons" / "rehearsal" / "state" / f"{cid}.json",
           {"cash": 100000.0, "start_cash": 100000.0, "lots": {}, "last_decision": "2026-12-22"})
    _w(store / "seasons" / "rehearsal" / "state" / "qxball.json",
       {"kind": "event", "cash": 100000.0, "start_cash": 100000.0, "positions": {}, "last_decision": "2026-12-22"})
    _w(store / "site" / "summary.json", {"tick": {"time": t}})
    _w(root / "data" / "history" / "SPY.csv", "Date,Open,High,Low,Close,Volume\n2026-12-21,1,1,1,1,1\n")
    _w(root / "data" / "events.json", {"updated": "2026-12-22T07:00:00+00:00", "events": [], "problems": []})
    _w(root / "data" / "backtest" / "results.json", {"generated": "2026-12-22T08:00:00Z"})
    _w(root / "config" / "claude_pick.json", {"as_of": "2026-12-21", "reasoning": "Qx test pick.", "targets": {"SPY": 0.4}})
    _w(root / "reports" / "CHANGELOG.md", "# Changelog\n\n## 2026-12-20\n- 2026-12-22: Qx test line.\n")
    return store, root


def _run(root, now=NOW, **kw):
    return monitor.status(now, root, **kw)


def _levels(res):
    return {c["key"]: c["level"] for c in res["checks"]}


def test_healthy_arena_is_all_ok(arena):
    res = _run(arena[1])
    assert res["verdict"] == "All OK" and res["fails"] == 0 and res["fail_key"] == ""
    assert "Trading updates" in monitor.text(res)


def test_late_ticks_warn_then_fail_by_market_hours(arena):
    root = arena[1]
    # config/schedule.json: in market hours WARN after 25 minutes (one tick missed), FAIL after 45 (two in a row).
    assert _levels(_run(root, NOW + timedelta(minutes=10)))["tick_age"] == "OK"
    assert _levels(_run(root, NOW + timedelta(minutes=25)))["tick_age"] == "WARN"
    res = _run(root, NOW + timedelta(minutes=40))
    assert _levels(res)["tick_age"] == "FAIL" and res["fail_key"].startswith("2026-12-22-")
    # Overnight one tick an hour is normal: 70 minutes is fine, 5 hours is not.
    night = datetime(2026, 12, 22, 22, 0, tzinfo=cal.ET)
    runs = arena[0] / "runs" / "2026-12.jsonl"
    runs.write_text(json.dumps({"t": (night - timedelta(minutes=70)).isoformat(), "warnings": []}) + "\n")
    assert _levels(_run(root, night))["tick_age"] == "OK"
    assert _levels(_run(root, night + timedelta(minutes=30)))["tick_age"] == "WARN"    # 100 minutes
    assert _levels(_run(root, night + timedelta(hours=4)))["tick_age"] == "FAIL"


def test_green_tick_that_trades_nothing_is_caught(arena):
    """A tick can succeed while a bot quietly sits out: its decision date gives it away."""
    store, root = arena
    f = store / "seasons" / "rehearsal" / "state" / "qxbot.json"
    st = json.loads(f.read_text())
    st["last_decision"] = "2026-12-21"
    f.write_text(json.dumps(st))
    # Due by 9:50 AM ET: still nothing at 10:05 is a WARN, at 10:30 a FAIL the same day (not only the next day).
    assert "late_decision" not in _levels(_run(root, datetime(2026, 12, 22, 10, 0, tzinfo=cal.ET)))
    assert _levels(_run(root, datetime(2026, 12, 22, 10, 10, tzinfo=cal.ET)))["late_decision"] == "WARN"
    res = _run(root)
    assert _levels(res)["missed_decision"] == "FAIL" and "rehearsal/qxbot" in monitor.text(res)
    # The next trading day it has missed a whole day: that's a FAIL.
    nxt = datetime(2026, 12, 23, 9, 50, tzinfo=cal.ET)
    (store / "runs" / "2026-12.jsonl").write_text(json.dumps({"t": (nxt - timedelta(minutes=5)).isoformat(), "warnings": []}) + "\n")
    assert _levels(_run(root, nxt))["missed_day"] == "FAIL"


def test_latest_tick_warnings_become_plain_lines(arena):
    store, root = arena
    t = (NOW - timedelta(minutes=5)).isoformat()
    w = ["no prices from any source, so nobody traded this update", "Qxbot held off trading: no live price for QQQ",
         "League practice: the player list (roster file) could not be read, so its players sat out this update"]
    with (store / "runs" / "2026-12.jsonl").open("a") as f:
        f.write(json.dumps({"t": t, "source": None, "warnings": w}) + "\n")
    lv = _levels(_run(root))
    assert lv["no_prices"] == "FAIL" and lv["roster"] == "FAIL" and lv["held"] == "WARN"


def test_entries_closed_players_sitting_out_warn_by_id(arena):
    store, root = arena
    w = ["The League: p07 joined after entries closed (2027-01-02), so it sits out"]
    with (store / "runs" / "2026-12.jsonl").open("a") as f:
        f.write(json.dumps({"t": (NOW - timedelta(minutes=5)).isoformat(), "source": "alpaca", "warnings": w}) + "\n")
    res = _run(root)
    assert _levels(res)["entries_closed"] == "WARN" and "p07 joined after entries closed" in monitor.text(res)


def test_crystal_ball_outage_and_stuck_settlement(arena):
    store, root = arena
    with (store / "runs" / "2026-12.jsonl").open("w") as f:
        for m in (100, 70, 40, 10):
            f.write(json.dumps({"t": (NOW - timedelta(minutes=m)).isoformat(),
                                "warnings": ["Crystal Ball skipped this update: prediction-market data problem (Timeout)"]}) + "\n")
    f = store / "seasons" / "rehearsal" / "state" / "qxball.json"
    st = json.loads(f.read_text())
    st["positions"] = {"KXQX-1:yes": {"qty": 10, "cost": 5.0, "side": "yes", "close_time": "2026-12-20T20:00:00Z"}}
    st["cash"] -= 5.0
    f.write_text(json.dumps(st))
    _w(store / "seasons" / "rehearsal" / "ledger" / "qxball" / "trades.jsonl",
       json.dumps({"time": "2026-12-20T10:00:00-05:00", "side": "buy", "sym": "KXQX-1:yes", "qty": 10, "price": 0.5, "fees": 0.0}) + "\n")
    lv = _levels(_run(root))
    assert lv["kalshi"] == "FAIL" and lv["unsettled"] == "WARN" and "ledger" not in lv


def test_ledger_drift_fails(arena):
    store, root = arena
    f = store / "seasons" / "rehearsal" / "state" / "qxother.json"
    st = json.loads(f.read_text())
    st["cash"] += 500
    f.write_text(json.dumps(st))
    res = _run(root)
    assert _levels(res)["ledger"] == "FAIL" and "rehearsal/qxother" in monitor.text(res)


def test_stale_content_on_main(arena):
    store, root = arena
    _w(root / "config" / "claude_pick.json", {"as_of": "2026-12-19", "reasoning": "Qx.", "targets": {"SPY": 0.4}})
    assert _levels(_run(root))["pick"] == "WARN"
    _w(root / "config" / "claude_pick.json", {"as_of": "2026-12-16", "reasoning": "Qx.", "targets": {"SPY": 0.4}})
    assert _levels(_run(root))["pick"] == "FAIL"
    _w(root / "config" / "claude_pick.json", {"as_of": "2026-12-21", "reasoning": "Qx.", "targets": {"QXFAKE": 0.4}})
    assert _levels(_run(root))["pick"] == "FAIL"
    # History: Dec 21's bar is fine on Dec 22 afternoon; by Wednesday morning Dec 22's is due, by Thursday it is a FAIL.
    assert _levels(_run(root, datetime(2026, 12, 23, 9, 0, tzinfo=cal.ET)))["history"] == "WARN"
    assert _levels(_run(root, datetime(2026, 12, 24, 9, 0, tzinfo=cal.ET)))["history"] == "FAIL"
    _w(root / "reports" / "CHANGELOG.md", "## 2026-12-20\n- 2026-12-18: Qx.\n")
    _w(root / "data" / "events.json", {"updated": "2026-12-10T00:00:00Z"})
    lv = _levels(_run(root))
    assert lv["sessions"] == "WARN" and lv["events"] == "WARN"


def test_website_lag(arena):
    store, root = arena
    t_old = (NOW - timedelta(hours=4)).isoformat()
    _w(store / "site" / "summary.json", {"tick": {"time": t_old}})
    lv = _levels(_run(root, site={"tick": {"time": t_old}}))
    assert lv["site_data"] == "FAIL" and lv["site_live"] == "FAIL"
    t_mid = (NOW - timedelta(minutes=45)).isoformat()
    _w(store / "site" / "summary.json", {"tick": {"time": t_mid}})
    lv = _levels(_run(root, site={"tick": {"time": t_mid}}))
    assert lv["site_data"] == "WARN" and lv["site_live"] == "WARN"
    fresh = (NOW - timedelta(minutes=8)).isoformat()
    assert _levels(_run(root, site={"tick": {"time": fresh}}))["site_live"] == "OK"


def _run_row(path, conclusion, created, status="completed", branch="main", name="Qx"):
    return {"path": f".github/workflows/{path}", "name": name, "status": status, "conclusion": conclusion,
            "created_at": created, "head_branch": branch}


def test_actions_runs_and_releases(arena):
    root = arena[1]
    runs = {"workflow_runs": [
        _run_row("tick.yml", "failure", "2026-12-22T18:50:00Z"),
        _run_row("tick.yml", "success", "2026-12-22T18:30:00Z"),
        _run_row("nightly.yml", "success", "2026-12-22T01:40:00Z"),   # Monday evening's run (8:40 PM ET)
        _run_row("heartbeat.yml", None, "2026-12-22T14:00:00Z", status="in_progress"),
        _run_row("ci.yml", "failure", "2026-12-22T18:00:00Z"),
    ]}
    rel = [{"tag_name": "insider-data", "assets": [{"name": "purchases.csv.gz", "updated_at": "2026-12-22T00:00:00Z"},
                                                   {"name": "recent.csv.gz", "updated_at": "2026-12-10T00:00:00Z"}]}]
    lv = _levels(_run(root, runs=runs, releases=rel))
    assert lv["run:tick.yml"] == "FAIL" and lv["run:ci.yml"] == "WARN" and "heartbeat" not in lv
    assert lv["insider_recent"] == "WARN" and lv["kalshi_data"] == "WARN" and "run:nightly.yml" not in lv
    runs["workflow_runs"] = [r for r in runs["workflow_runs"] if r["path"].endswith("tick.yml")]
    assert _levels(_run(root, runs=runs, releases=[]))["heartbeat"] == "WARN"
    assert _levels(_run(root, releases=[]))["insider_data"] == "FAIL"


def test_family_card_saturday(arena):
    root = arena[1]
    sat = datetime(2026, 12, 26, 12, 0, tzinfo=cal.ET)
    lv = _levels(_run(root, sat, runs={"workflow_runs": [_run_row("heartbeat.yml", None, "2026-12-26T16:00:00Z", status="in_progress")]}))
    assert lv["family_card"] == "WARN"
    ok = {"workflow_runs": [_run_row("family-card.yml", "success", "2026-12-26T14:45:00Z"),
                            _run_row("heartbeat.yml", None, "2026-12-26T16:00:00Z", status="in_progress")]}
    assert "family_card" not in _levels(_run(root, sat, runs=ok))


def test_same_problem_same_day_same_key(arena):
    root = arena[1]
    a = _run(root, NOW + timedelta(minutes=70))["fail_key"]
    b = _run(root, NOW + timedelta(minutes=130))["fail_key"]
    c = _run(root, NOW + timedelta(days=1, minutes=70))["fail_key"]
    assert a and a == b and c != a


def test_cli_exit_code(arena, tmp_path, capsys):
    root = arena[1]
    out = tmp_path / "o.json"
    import arena.monitor as m
    orig = m.config.ROOT
    m.config.ROOT = root
    try:
        assert m.main(["--now", NOW.isoformat(), "--json", str(out)]) == 0
        assert m.main(["--now", (NOW + timedelta(hours=2)).isoformat()]) == 1
    finally:
        m.config.ROOT = orig
    assert json.loads(out.read_text())["verdict"] == "All OK"
    assert "FAIL" in capsys.readouterr().out


def test_no_em_dashes_in_alerts():
    from pathlib import Path
    assert "\u2014" not in Path(monitor.__file__).read_text()


def test_monitor_workflow_never_fails_or_emails(tmp_path):
    """Owner, Dec 23: no failure emails; Claude's checks fix what the monitor finds. The Check step shows FAIL
    lines as warnings and succeeds, even when the monitor itself crashes."""
    import os
    import shutil
    import subprocess
    from test_workflows import _step_script
    bash = shutil.which("bash")
    (tmp_path / "arena").mkdir()
    (tmp_path / "arena" / "monitor.py").write_text("")
    (tmp_path / "out").mkdir()
    (tmp_path / "bin").mkdir()
    fake = tmp_path / "bin" / "python"
    # The fake python is the monitor and also the private-words guard (L4): the guard "finds" a word when HIT is set.
    guard = 'if [ "$2" = arena.privacy ]; then [ -n "$HIT" ] && exit 1; exit 0; fi\n'
    fake.write_text('#!/bin/sh\n' + guard + 'echo "Arena status: 1 problem, 0 to watch"\necho "FAIL  Qx broke"\n'
                    'printf 2026-12-22-abc > out/fail_key.txt\nexit 1\n')
    fake.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "GITHUB_OUTPUT": str(tmp_path / "gho"),
           "GITHUB_STEP_SUMMARY": str(tmp_path / "sum")}
    r = subprocess.run([bash, "-e", "-c", _step_script("monitor.yml", "Check")], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "::warning::FAIL  Qx broke" in r.stdout, r.stdout + r.stderr
    # A private word in the text: nothing of it reaches the log, the summary or an annotation, only the counts.
    r = subprocess.run([bash, "-e", "-c", _step_script("monitor.yml", "Check")], cwd=tmp_path, env={**env, "HIT": "1"},
                       capture_output=True, text=True)
    summary = (tmp_path / "sum").read_text().split("```")[-2]
    assert r.returncode == 0 and "Qx broke" not in r.stdout + summary, r.stdout
    assert "1 FAIL, 0 WARN (text hidden" in summary and "held a private word" in r.stdout
    fake.write_text("#!/bin/sh\n" + guard + "echo Traceback\nexit 1\n")
    (tmp_path / "out" / "fail_key.txt").unlink(missing_ok=True)
    r = subprocess.run([bash, "-e", "-c", _step_script("monitor.yml", "Check")], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "monitor itself failed" in r.stdout
    import yaml
    steps = [st.get("name") for j in yaml.safe_load((Path(__file__).resolve().parents[1] / ".github/workflows/monitor.yml").read_text())["jobs"].values() for st in j["steps"]]
    assert "Alert" not in steps
    doc = yaml.safe_load((Path(__file__).resolve().parents[1] / ".github/workflows/monitor.yml").read_text())
    check = next(st for j in doc["jobs"].values() for st in j["steps"] if st.get("name") == "Check")
    assert check["env"]["PRIVATE_WORDS"] == "${{ secrets.PRIVATE_WORDS }}"
    assert "env -u PRIVATE_WORDS python -m arena.monitor" in check["run"]        # the monitor never gets the list
    run = check["run"]
    assert run.index("arena.privacy out/status.txt") < run.index("cat out/status.txt") < run.index("GITHUB_STEP_SUMMARY")
    # Once a day plus by hand (efficiency scan E7, Dec 24): every tick runs the same check at its end.
    crons = [c["cron"] for c in (doc.get("on") or doc.get(True))["schedule"]]
    assert len(crons) == 1 and crons[0].split()[1].isdigit() and crons[0].split()[2:] == ["*", "*", "*"]


def test_ended_season_needs_official_finals(arena):
    store, root = arena
    # The practice runs end Jan 3, 11:59 PM ET; the nightly job saves official finals the next evening.
    later = datetime(2027, 1, 5, 9, 0, tzinfo=cal.ET)
    assert _levels(_run(root, later))["final:rehearsal"] == "WARN"
    assert _levels(_run(root, datetime(2027, 1, 6, 9, 0, tzinfo=cal.ET)))["final:rehearsal"] == "FAIL"
    for f in (store / "seasons" / "rehearsal" / "state").glob("*.json"):
        st = json.loads(f.read_text())
        st["final"] = {"source": "official_close"} if st.get("kind") != "event" else {"source": "last_update"}
        f.write_text(json.dumps(st))
    assert "final:rehearsal" not in _levels(_run(root, later))


def test_crystal_ball_half_the_scans_skipped(arena):
    store, root = arena
    with (store / "runs" / "2026-12.jsonl").open("w") as f:
        for h, bad in ((10, True), (11, False), (12, True), (13, False)):
            f.write(json.dumps({"t": datetime(2026, 12, 22, h, 5, tzinfo=cal.ET).isoformat(),
                                "warnings": ["Crystal Ball skipped this update: prediction-market data problem (Qx)"] if bad else []}) + "\n")
    assert "kalshi" not in _levels(_run(root))          # exactly half: not more than half
    with (store / "runs" / "2026-12.jsonl").open("a") as f:
        f.write(json.dumps({"t": datetime(2026, 12, 22, 13, 50, tzinfo=cal.ET).isoformat(),
                            "warnings": ["Crystal Ball skipped this update: prediction-market data problem (Qx)"]}) + "\n")
    assert _levels(_run(root))["kalshi"] == "FAIL"


def test_pick_older_than_two_trading_days(arena):
    root = arena[1]
    _w(root / "config" / "claude_pick.json", {"as_of": "2026-12-18", "reasoning": "Qx.", "targets": {"SPY": 0.4}})
    # Made Friday night: Monday and Tuesday are 2 trading days, still a WARN; Wednesday is the 3rd: FAIL.
    assert _levels(_run(root))["pick"] == "WARN"
    assert _levels(_run(root, datetime(2026, 12, 23, 9, 0, tzinfo=cal.ET)))["pick"] == "FAIL"
    _w(root / "config" / "claude_pick.json", {"as_of": "2026-12-19", "reasoning": "Qx.", "targets": {"SPY": 0.4}})
    assert _levels(_run(root, datetime(2026, 12, 21, 14, 0, tzinfo=cal.ET)))["pick"] == "OK"   # Saturday's, on Monday


def test_no_successful_nightly_since_last_weekday(arena):
    root = arena[1]
    hb = _run_row("heartbeat.yml", None, "2026-12-22T19:00:00Z", status="in_progress")
    # Tuesday 2 PM: Monday evening's run is due; one that failed doesn't count.
    runs = {"workflow_runs": [hb, _run_row("nightly.yml", "failure", "2026-12-22T01:40:00Z")]}
    assert _levels(_run(root, runs=runs))["nightly"] == "FAIL"
    runs["workflow_runs"].append(_run_row("nightly.yml", "success", "2026-12-22T07:55:00Z"))   # started late, fine
    assert "nightly" not in _levels(_run(root, runs=runs))
    # Monday morning: Friday evening's run counts (none run on the weekend).
    mon = datetime(2026, 12, 28, 9, 0, tzinfo=cal.ET)
    fri = {"workflow_runs": [hb, _run_row("nightly.yml", "success", "2026-12-26T01:40:00Z")]}
    assert "nightly" not in _levels(_run(root, mon, runs=fri))


def test_data_branch_commit_age(arena):
    import os
    import subprocess
    store, root = arena
    env = {**os.environ, "GIT_AUTHOR_NAME": "qx", "GIT_AUTHOR_EMAIL": "qx@example.invalid", "GIT_COMMITTER_NAME": "qx",
           "GIT_COMMITTER_EMAIL": "qx@example.invalid", "GIT_COMMITTER_DATE": (NOW - timedelta(hours=4)).isoformat()}
    for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "tick"]):
        subprocess.run(["git", "-C", str(store), *cmd], check=True, env=env, capture_output=True)
    assert _levels(_run(root))["data_commit"] == "FAIL"                                          # 4 h in market hours
    assert "data_commit" not in _levels(_run(root, datetime(2026, 12, 22, 12, 30, tzinfo=cal.ET)))   # 2.5 h: fine


def test_health_needs_a_look_fails(arena, monkeypatch):
    from arena import health
    monkeypatch.setattr(health, "summary", lambda days, now=None: {"verdict": "Needs a look: 3 of 26 market-hour updates ran"})
    res = _run(arena[1])
    assert _levels(res)["health"] == "FAIL" and "3 of 26" in monitor.text(res)


def test_website_data_near_its_size_budget_warns(arena):
    """Dec 29: the real summary.json reached 150.6 KB while tests only measured the dry-run sample."""
    store, root = arena
    assert "site_size" not in _levels(_run(root))
    t = (NOW - timedelta(minutes=8)).isoformat()
    _w(store / "site" / "summary.json", json.dumps({"tick": {"time": t}, "pad": "x" * (monitor.SUMMARY_WARN_BYTES + 10)}))
    res = _run(root)
    assert _levels(res)["site_size"] == "WARN" and "KB" in next(c["text"] for c in res["checks"] if c["key"] == "site_size")


def test_a_real_money_bot_with_negative_cash_fails_in_an_official_season(arena, monkeypatch):
    """Rivals' rules v5: a Real-Money Cup bot never borrows. Practice seasons are left out (pre-Dec 28 margin)."""
    from arena import config
    store, root = arena
    cfgdir = root / "config"
    _w(cfgdir / "rivals.json", {"buckets": {"qxbot": "real_money"}})
    _w(cfgdir / "seasons" / "qxseason.json", {"id": "qxseason", "mode": "official", "start": "2026-12-01", "end": "2027-04-02"})
    monkeypatch.setattr(config, "CONFIG_DIR", cfgdir)
    _w(store / "seasons" / "qxseason" / "state" / "qxbot.json", {"cash": 12.5})
    assert "real_money_cash" not in _levels(_run(root))
    _w(store / "seasons" / "qxseason" / "state" / "qxbot.json", {"cash": -17.53})
    res = _run(root)
    assert _levels(res)["real_money_cash"] == "FAIL" and "qxseason/qxbot" in next(c["text"] for c in res["checks"] if c["key"] == "real_money_cash")
