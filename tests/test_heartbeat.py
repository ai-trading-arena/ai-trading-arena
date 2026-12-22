"""The heartbeat's clock: market mode (a tick every 15 min) 9:00 AM to 4:50 PM ET on NYSE trading days, in New York
time so daylight saving needs no change; off-hours mode (every 60 min) at all other times, for crypto."""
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
    assert int(got["interval"]) == (900 if mode == "market" else 3600)
    assert int(got["until"]) == utc(until)


def _step_script(name: str) -> str:
    from tests.test_workflows import _step_script as step
    return step("heartbeat.yml", name)


STEP = "Start ticks (every 15 min in market hours, every 60 min otherwise), then hand off"


def _setup(tmp_path, now: str, runs: list | None = None, gh_fails: bool = False):
    """A checkout with the helper, plus fake gh, date and sleep: the clock starts at `now` and only moves when the
    step sleeps; gh logs every call, serves the nightly's run list and records a nightly dispatch as a new run."""
    (tmp_path / "scripts").mkdir()
    shutil.copy(HELPER, tmp_path / "scripts")
    shutil.copytree(ROOT / "arena", tmp_path / "arena", ignore=shutil.ignore_patterns("__pycache__"))
    bindir = tmp_path / "bin"
    bindir.mkdir()
    clock, log, runs_f = tmp_path / "clock", tmp_path / "gh.log", tmp_path / "runs.json"
    clock.write_text(str(utc(now.rstrip("Z"))))
    runs_f.write_text(json.dumps({"workflow_runs": [{"created_at": t} for t in (runs or [])]}))
    real_date = shutil.which("date")
    (bindir / "date").write_text(
        f'#!/bin/bash\nfor a in "$@"; do [ "$a" = -d ] && exec {real_date} "$@"; done\n'
        f'exec {real_date} -d "@$(cat {clock})" "$@"\n')
    (bindir / "sleep").write_text(f'#!/bin/sh\necho $(( $(cat {clock}) + $1 )) > {clock}\n')
    fail = "exit 1" if gh_fails else f"cat {runs_f}"
    (bindir / "gh").write_text(
        f'#!/bin/sh\necho "$*" >> {log}\ncase "$*" in\n'
        f'  *nightly.yml/runs*) {fail};;\n'
        f'  *nightly.yml/dispatches*) jq --arg t "$(date -u +%Y-%m-%dT%H:%M:%SZ)" '
        f"'.workflow_runs += [{{created_at: $t}}]' {runs_f} > {runs_f}.new && mv {runs_f}.new {runs_f};;\n"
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
    # Saturday 2026-12-26 20:30 UTC: off-hours until Monday, so the run stops after about 5h45m: 6 hourly ticks.
    # A Saturday, but the nightly already ran that day, so the only calls are ticks, one nightly check and the hand-off.
    env, log = _setup(tmp_path, "2026-12-26T20:30Z", runs=["2026-12-26T01:40:00Z"])
    out, calls = _run_step(tmp_path, env, log)
    assert "Mode: offhours, a tick every 60 min" in out
    ticks = [c for c in calls if "workflows/tick.yml/dispatches" in c]
    assert len(ticks) == 6
    assert "workflows/heartbeat.yml/dispatches" in calls[-1]
    assert sum("nightly.yml/runs" in c for c in calls) == 1     # once it has seen today's run it stops asking
    assert not any("nightly.yml/dispatches" in c for c in calls)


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
    """Before 02:00 UTC the 01:37 cron still has its chance; the first hourly beat after 02:00 starts it."""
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


def test_keepalive_runs_at_any_hour():
    """Every tick that starts makes sure some heartbeat runs, whatever the time (no market-hours check left)."""
    from tests.test_workflows import _step_script as step
    script = step("tick.yml", "Start the heartbeat if none is running")
    assert "%H%M" not in script and "%u" not in script     # no market-hours window left
    assert "heartbeat.yml/dispatches" in script
    assert "failed in the last hour" in script             # a heartbeat that keeps failing isn't restarted in a loop
