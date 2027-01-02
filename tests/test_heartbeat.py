"""The heartbeat's clock: market mode (a tick every 15 min) 9:00 AM to 4:50 PM ET on NYSE trading days, in New York
time so daylight saving needs no change; off-hours mode (every 30 min since Dec 24, 60 before) at all other times, for crypto marks, stops and margin."""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "scripts" / "heartbeat_mode.py"


def run_helper(now: str) -> dict:
    r = subprocess.run([sys.executable, str(HELPER)], env={**os.environ, "NOW_UTC": now},
                       capture_output=True, text=True, check=True)
    return dict(line.split("=", 1) for line in r.stdout.split())


def utc(s: str) -> int:
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())


@pytest.mark.parametrize("now, mode, until", [
    ("2026-12-21T14:00Z", "market", "2026-12-21T21:50"),     # Monday 9:00 AM EST: market opens for the heartbeat
    ("2026-12-21T03:00Z", "offhours", "2026-12-21T14:00"),   # Monday 03:00 UTC (Sunday night in New York)
    ("2026-12-26T12:00Z", "offhours", "2026-12-28T14:00"),   # Saturday: off-hours until Monday 9:00 AM EST
    ("2026-12-18T21:55Z", "offhours", "2026-12-21T14:00"),   # Friday 4:55 PM EST: done for the week
    ("2026-12-18T21:45Z", "market", "2026-12-18T21:50"),     # Friday 4:45 PM EST: last few minutes
    ("2026-12-21T13:59Z", "offhours", "2026-12-21T14:00"),   # Monday 8:59 AM EST
    # Summer time (EDT, UTC-4): market hours 13:30-20:00 UTC are inside the 13:00-20:50 UTC window.
    ("2027-06-14T13:30Z", "market", "2027-06-14T20:50"),
    ("2027-06-14T20:00Z", "market", "2027-06-14T20:50"),
    ("2027-06-14T13:00Z", "market", "2027-06-14T20:50"),     # 9:00 AM EDT
    ("2027-06-14T12:59Z", "offhours", "2027-06-14T13:00"),
    ("2027-06-14T21:00Z", "offhours", "2027-06-15T13:00"),   # 5:00 PM EDT (a fixed-UTC window would say market)
    ("2027-03-15T13:15Z", "market", "2027-03-15T20:50"),     # first Monday after the March 14 clock change
    # Holidays and early closes come from arena/calendar.py.
    ("2026-12-25T15:00Z", "offhours", "2026-12-28T14:00"),   # Christmas
    ("2026-12-24T18:30Z", "market", "2026-12-24T18:50"),     # early close 1:00 PM: window ends 1:50 PM EST
    ("2026-12-24T19:00Z", "offhours", "2026-12-28T14:00"),
])
def test_mode(now, mode, until):
    got = run_helper(now)
    assert got["mode"] == mode
    assert int(got["interval"]) == (900 if mode == "market" else 1800)
    assert int(got["until"]) == utc(until)


def _step_script(name: str) -> str:
    from tests.test_workflows import _step_script as step
    return step("heartbeat.yml", name)


STEP = "Start ticks (every 15 min in market hours, every 30 min otherwise), then hand off"


def _setup(tmp_path, now: str, runs: list | None = None, gh_fails: bool = False,
           cards: list | None = None):
    """A checkout with the helper, plus fake gh, date and sleep: the clock starts at `now` and only moves when the
    step sleeps; gh logs every call, serves the nightly's and the family card's run lists and records a dispatch as a new run."""
    (tmp_path / "scripts").mkdir()
    shutil.copy(HELPER, tmp_path / "scripts")
    shutil.copytree(ROOT / "arena", tmp_path / "arena", ignore=shutil.ignore_patterns("__pycache__"))
    bindir = tmp_path / "bin"
    bindir.mkdir()
    clock, log, runs_f = tmp_path / "clock", tmp_path / "gh.log", tmp_path / "runs.json"
    clock.write_text(str(utc(now.rstrip("Z"))))
    runs_f.write_text(json.dumps({"workflow_runs": [{"created_at": t} for t in (runs or [])]}))
    cards_f = tmp_path / "cards.json"
    cards_f.write_text(json.dumps({"workflow_runs": [{"created_at": t} for t in (cards or [])]}))
    real_date = shutil.which("date")
    (bindir / "date").write_text(
        f'#!/bin/bash\nfor a in "$@"; do [ "$a" = -d ] && exec {real_date} "$@"; done\n'
        f'exec {real_date} -d "@$(cat {clock})" "$@"\n')
    (bindir / "sleep").write_text(f'#!/bin/sh\necho $(( $(cat {clock}) + $1 )) > {clock}\n')
    fail = "exit 1" if gh_fails else f"cat {runs_f}"
    fail_card = "exit 1" if gh_fails else f"cat {cards_f}"
    (bindir / "gh").write_text(
        f'#!/bin/sh\necho "$*" >> {log}\ncase "$*" in\n'
        f'  *nightly.yml/runs*) {fail};;\n'
        f'  *nightly.yml/dispatches*) jq --arg t "$(date -u +%Y-%m-%dT%H:%M:%SZ)" '
        f"'.workflow_runs += [{{created_at: $t}}]' {runs_f} > {runs_f}.new && mv {runs_f}.new {runs_f};;\n"
        f'  *family-card.yml/runs*) {fail_card};;\n'
        f'  *family-card.yml/dispatches*) jq --arg t "$(date -u +%Y-%m-%dT%H:%M:%SZ)" '
        f"'.workflow_runs += [{{created_at: $t}}]' {cards_f} > {cards_f}.new && mv {cards_f}.new {cards_f};;\n"
        f'esac\n')
    for f in bindir.iterdir():
        f.chmod(0o755)
    env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "REPO": "o/r", "NOW_UTC": now}
    return env, log


def _run_step(tmp_path, env, log) -> tuple[str, list[str]]:
    r = subprocess.run(["bash", "-e", "-c", _step_script(STEP)], cwd=tmp_path, env=env, capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout, log.read_text().splitlines()


def test_heartbeat_step_ticks_then_hands_off(tmp_path):
    """The workflow step runs the helper, starts a tick, and hands off to a fresh heartbeat when its mode ends."""
    # Saturday 2026-12-26 20:30 UTC: off-hours until Monday, so the run stops after about 5h45m: 12 half-hourly ticks.
    # A Saturday, but the nightly already ran that day, so the only calls are ticks, one nightly check and the hand-off.
    env, log = _setup(tmp_path, "2026-12-26T20:30Z", runs=["2026-12-26T01:40:00Z"])
    out, calls = _run_step(tmp_path, env, log)
    assert "Mode: offhours, a tick every 30 min" in out
    ticks = [c for c in calls if "workflows/tick.yml/dispatches" in c]
    assert len(ticks) == 12
    assert "workflows/heartbeat.yml/dispatches" in calls[-1]
    assert sum("nightly.yml/runs" in c for c in calls) == 1     # once it has seen today's run it stops asking
    assert not any("nightly.yml/dispatches" in c for c in calls)


def test_heartbeat_accepts_the_hourly_answer_of_an_older_live_helper(tmp_path):
    """The step comes from main but the helper from live: until live has the 30-minute helper, its 3600 answer
    still runs (hourly), and anything else still stops the heartbeat."""
    env, log = _setup(tmp_path, "2026-12-26T20:30Z", runs=["2026-12-26T01:40:00Z"])
    until = utc("2026-12-28T14:00")
    (tmp_path / "scripts" / "heartbeat_mode.py").write_text(f"print('mode=offhours\\ninterval=3600\\nuntil={until}')\n")
    out, calls = _run_step(tmp_path, env, log)
    assert "a tick every 60 min" in out and sum("tick.yml/dispatches" in c for c in calls) == 6
    (tmp_path / "scripts" / "heartbeat_mode.py").write_text(f"print('mode=offhours\\ninterval=60\\nuntil={until}')\n")
    r = subprocess.run(["bash", "-e", "-c", _step_script(STEP)], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert r.returncode == 1 and "unexpected answer" in r.stdout


def _nightly_kicks(calls):
    return [c for c in calls if "workflows/nightly.yml/dispatches" in c]


@pytest.mark.parametrize("now", [
    "2026-12-22T03:00Z",    # Tuesday (Monday's close): GitHub hasn't started it
    "2026-12-26T02:05Z",    # Saturday (Friday's close)
])
def test_heartbeat_starts_a_late_nightly_once(tmp_path, now):
    env, log = _setup(tmp_path, now, runs=["2026-12-21T07:55:00Z"])     # yesterday's late run doesn't count
    out, calls = _run_step(tmp_path, env, log)
    assert len(_nightly_kicks(calls)) == 1
    assert "nightly job had not started today: started it" in out
    assert any("tick.yml/dispatches" in c for c in calls)     # ticks go on as usual
    # A second heartbeat the same day sees the run it started and leaves it alone.
    log.write_text("")
    _out, calls = _run_step(tmp_path, env, log)
    assert not _nightly_kicks(calls)


def test_heartbeat_waits_for_the_nightly_cron_then_kicks_within_the_hour(tmp_path):
    """Before 02:00 UTC the 01:37 cron still has its chance; the first beat after 02:00 starts it."""
    env, log = _setup(tmp_path, "2026-12-23T01:10Z")      # Wednesday
    out, calls = _run_step(tmp_path, env, log)
    kicks = _nightly_kicks(calls)
    assert len(kicks) == 1
    assert "02:10 nightly job had not started today" in out
    assert calls.index(kicks[0]) > next(i for i, c in enumerate(calls) if "tick.yml/dispatches" in c)


@pytest.mark.parametrize("now, runs", [
    ("2026-12-22T03:00Z", ["2026-12-22T01:41:00Z"]),     # it ran on time
    ("2026-12-22T09:00Z", ["2026-12-22T07:55:00Z"]),     # it ran late, but it ran
    ("2026-12-20T03:00Z", []),                           # Sunday: no nightly (no close on Saturday)
    ("2026-12-21T03:00Z", []),                           # Monday: no nightly (no close on Sunday)
])
def test_heartbeat_leaves_the_nightly_alone(tmp_path, now, runs):
    env, log = _setup(tmp_path, now, runs=runs)
    _out, calls = _run_step(tmp_path, env, log)
    assert not _nightly_kicks(calls)
    if now.startswith(("2026-12-20", "2026-12-21")):
        assert not any("nightly.yml" in c for c in calls)     # no API call at all on Sunday and Monday


def test_heartbeat_carries_on_when_the_runs_api_fails(tmp_path):
    env, log = _setup(tmp_path, "2026-12-22T03:00Z", gh_fails=True)
    out, calls = _run_step(tmp_path, env, log)
    assert "::warning::could not read the nightly runs" in out
    assert not _nightly_kicks(calls)
    assert any("tick.yml/dispatches" in c for c in calls)
    assert "workflows/heartbeat.yml/dispatches" in calls[-1]


def _card_kicks(calls):
    return [c for c in calls if "workflows/family-card.yml/dispatches" in c]


@pytest.mark.parametrize("now, cards, started", [
    ("2027-01-02T13:03Z", ["2026-12-26T19:06:35Z"], "14:33"),    # Saturday 8:03 AM EST: started at 9:33
    ("2027-01-02T13:49Z", [], "14:49"),                          # the latest beat before 10 AM: 9:49
    ("2027-01-02T16:00Z", ["2027-01-02T01:00:00Z"], "16:00"),    # a Friday evening run doesn't count
    ("2027-06-12T12:40Z", [], "13:40"),                          # summer time: 9:40 AM EDT
])
def test_heartbeat_starts_a_late_family_card_once(tmp_path, now, cards, started):
    day = now[:10]
    env, log = _setup(tmp_path, now, runs=[f"{day}T01:40:00Z"], cards=cards)
    out, calls = _run_step(tmp_path, env, log)
    assert len(_card_kicks(calls)) == 1
    assert f"{started} family card had not started today: started it" in out
    log.write_text("")      # a second heartbeat the same day leaves it alone
    _out, calls = _run_step(tmp_path, env, log)
    assert not _card_kicks(calls)


@pytest.mark.parametrize("now, cards", [
    ("2027-01-02T14:30Z", ["2027-01-02T13:41:00Z"]),     # GitHub ran it on time
    ("2027-01-03T14:30Z", []),                           # Sunday
    ("2027-01-02T02:30Z", []),                           # Friday 9:30 PM in New York, Saturday in UTC
])
def test_heartbeat_leaves_the_family_card_alone(tmp_path, now, cards):
    env, log = _setup(tmp_path, now, runs=[f"{now[:10]}T01:40:00Z"], cards=cards)
    _out, calls = _run_step(tmp_path, env, log)
    assert not _card_kicks(calls)


def test_heartbeat_carries_on_when_the_card_runs_cannot_be_read(tmp_path):
    env, log = _setup(tmp_path, "2027-01-02T15:00Z", gh_fails=True)
    out, calls = _run_step(tmp_path, env, log)
    assert "::warning::could not read the family card runs" in out
    assert not _card_kicks(calls)
    assert any("tick.yml/dispatches" in c for c in calls)
    assert "workflows/heartbeat.yml/dispatches" in calls[-1]


def test_keepalive_runs_at_any_hour():
    """Every tick that starts makes sure some heartbeat runs, whatever the time (no market-hours check left)."""
    from tests.test_workflows import _step_script as step
    script = step("tick.yml", "Start the heartbeat if none is running")
    assert "%H%M" not in script and "%u" not in script     # no market-hours window left
    assert "heartbeat.yml/dispatches" in script
    assert "failed in the last hour" in script             # a heartbeat that keeps failing isn't restarted in a loop


ONCE = "Skip a late scheduled run when tonight's nightly already ran"


def _run_once(tmp_path, now: str, event: str, runs: list[dict], gh_fails: bool = False) -> tuple[str, str]:
    """The nightly's first step with a fake gh (serves `runs`) and a fake clock; returns (skip output, log)."""
    from tests.test_workflows import _step_script as step
    bindir = tmp_path / "bin"
    bindir.mkdir()
    runs_f, out_f = tmp_path / "runs.json", tmp_path / "out"
    runs_f.write_text(json.dumps({"workflow_runs": runs}))
    out_f.write_text("")
    real_date = shutil.which("date")
    (bindir / "date").write_text(f'#!/bin/bash\nexec {real_date} -d "@{utc(now.rstrip("Z"))}" "$@"\n')
    (bindir / "gh").write_text("#!/bin/sh\nexit 1\n" if gh_fails else f"#!/bin/sh\ncat {runs_f}\n")
    for f in bindir.iterdir():
        f.chmod(0o755)
    env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "REPO": "o/r", "RUN_ID": "900",
           "EVENT": event, "GITHUB_OUTPUT": str(out_f)}
    r = subprocess.run(["bash", "-e", "-c", step("nightly.yml", ONCE)], cwd=tmp_path, env=env, capture_output=True,
                       text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr
    return out_f.read_text().strip(), r.stdout


def _r(i, created, status="completed", conclusion="success"):
    return {"id": i, "created_at": created, "status": status, "conclusion": conclusion}


ME = _r(900, "2026-12-22T07:55:00Z", "in_progress", None)       # the late scheduled run itself


@pytest.mark.parametrize("runs, event, skip", [
    # Dec 22: the heartbeat started tonight's nightly at 03:00; GitHub's scheduled run arrives at 07:55.
    ([ME, _r(899, "2026-12-22T03:00:10Z")], "schedule", True),
    ([ME, _r(899, "2026-12-22T03:00:10Z", "in_progress", None)], "schedule", True),
    ([ME, _r(899, "2026-12-22T03:00:10Z", conclusion="failure")], "schedule", False),   # it failed: try again
    ([ME, _r(898, "2026-12-21T07:55:00Z")], "schedule", False),                          # yesterday's doesn't count
    ([ME], "schedule", False),                                                           # only itself
    ([ME, _r(899, "2026-12-22T03:00:10Z")], "workflow_dispatch", False),                 # by hand: always in full
])
def test_late_scheduled_nightly_skips_when_tonights_already_ran(tmp_path, runs, event, skip):
    out, log = _run_once(tmp_path, "2026-12-22T08:00Z", event, runs)
    assert out == f"skip={'true' if skip else 'false'}"
    assert ("skipping this late scheduled run" in log) == skip


def test_nightly_runs_in_full_when_the_run_list_cannot_be_read(tmp_path):
    out, log = _run_once(tmp_path, "2026-12-22T08:00Z", "schedule", [], gh_fails=True)
    assert out == "skip=false" and "could not read the nightly runs" in log


def test_nightly_long_job_waits_for_the_check():
    text = (ROOT / ".github" / "workflows" / "nightly.yml").read_text()
    assert "needs: once" in text and "if: needs.once.outputs.skip != 'true'" in text
    assert "${{ github.run_id }}" in text and "$RUN_ID" in text      # passed through env, never pasted into the script
