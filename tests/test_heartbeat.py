"""The heartbeat's clock: market mode (a tick every 15 min) 9:00 AM to 4:50 PM ET on NYSE trading days, in New York
time so daylight saving needs no change; off-hours mode (every 60 min) at all other times, for crypto."""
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


def test_heartbeat_step_ticks_then_hands_off(tmp_path):
    """The workflow step runs the helper, starts a tick, and hands off to a fresh heartbeat when its mode ends."""
    script = _step_script("Start ticks (every 15 min in market hours, every 60 min otherwise), then hand off")
    (tmp_path / "scripts").mkdir()
    shutil.copy(HELPER, tmp_path / "scripts")
    shutil.copytree(ROOT / "arena", tmp_path / "arena", ignore=shutil.ignore_patterns("__pycache__"))
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = tmp_path / "gh.log"
    (bindir / "gh").write_text(f'#!/bin/sh\necho "$*" >> {log}\n')
    (bindir / "sleep").write_text("#!/bin/sh\nexit 0\n")
    for f in bindir.iterdir():
        f.chmod(0o755)
    # A Saturday long past: the mode has already ended, so the step starts one tick and hands off straight away.
    env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "REPO": "o/r", "NOW_UTC": "2020-01-04T12:00Z"}
    r = subprocess.run(["bash", "-e", "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Mode: offhours, a tick every 60 min" in r.stdout
    calls = log.read_text().splitlines()
    assert len(calls) == 2
    assert "workflows/tick.yml/dispatches" in calls[0]
    assert "workflows/heartbeat.yml/dispatches" in calls[1]


def test_keepalive_runs_at_any_hour():
    """Every tick that starts makes sure some heartbeat runs, whatever the time (no market-hours check left)."""
    from tests.test_workflows import _step_script as step
    script = step("tick.yml", "Start the heartbeat if none is running")
    assert "%H%M" not in script and "%u" not in script     # no market-hours window left
    assert "heartbeat.yml/dispatches" in script
    assert "failed in the last hour" in script             # a heartbeat that keeps failing isn't restarted in a loop
