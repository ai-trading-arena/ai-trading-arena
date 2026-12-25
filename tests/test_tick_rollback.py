"""Automatic rollback in the trading tick (architecture review P0-3, owner approved Dec 24): CI's promote job records
the commit live is leaving as `live-previous` (fast-forward only), and a tick whose update crashes twice in a row
runs once on that code (scripts/tick_rollback.sh). Hermetic: a fake gh on PATH, git remotes on disk, the dress
rehearsal's offline tick on a throwaway store."""
from __future__ import annotations

import sys
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"
BASH = shutil.which("bash")
SCRIPT = ROOT / "scripts" / "tick_rollback.sh"
LIVE, PREV = "a" * 40, "b" * 40


def _jobs(wf):
    return yaml.safe_load((WF / wf).read_text())["jobs"]


def _git(cwd, *args, check=True):
    return subprocess.run(["git", "-c", "user.name=qx", "-c", "user.email=qx@example.invalid", *args], cwd=cwd,
                          check=check, capture_output=True, text=True)


# ---- the decision: two failures in a row, or the previous update was already a rollback ----

def _fake_gh(tmp_path, prev: str | None, runs: list[dict] | None) -> dict:
    """A gh that answers the two reads the decision makes: the live-previous ref and the completed tick runs."""
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    (tmp_path / "runs.json").write_text(json.dumps({"workflow_runs": runs or []}))
    (bin_ / "gh").write_text(
        "#!/usr/bin/env bash\n"
        f"echo \"$*\" >> {tmp_path / 'gh.log'}\n"
        'case "$*" in\n'
        f"  *git/ref/heads/live-previous*) {'echo ' + prev if prev else 'echo Not Found >&2; exit 1'} ;;\n"
        f"  *actions/workflows/tick.yml/runs*) {'cat ' + str(tmp_path / 'runs.json') if runs is not None else 'exit 1'} ;;\n"
        "  *) exit 1 ;;\n"
        "esac\n")
    (bin_ / "gh").chmod(0o755)
    return {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "GH_TOKEN": "qx-not-a-token", "REPO": "qx/arena",
            "GITHUB_RUN_ID": "900", "LIVE_SHA": LIVE}


def _store(tmp_path, last_row: dict | None = None) -> Path:
    """A committed store whose last saved row is `last_row`, plus the crashed attempt's own unsaved row on top
    (arena.live writes its run-log row even when nothing is saved)."""
    s = tmp_path / "store"
    (s / "runs").mkdir(parents=True, exist_ok=True)
    rows = [{"t": "2026-12-28T10:00:00-05:00", "warnings": []}] + ([last_row] if last_row else [])
    f = s / "runs" / "2026-12.jsonl"
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    subprocess.run(["git", "init", "-q", str(s)], check=True)
    _git(s, "add", "-A")
    _git(s, "commit", "-qm", "data")
    with f.open("a") as fh:
        fh.write(json.dumps({"t": "2026-12-28T15:00:00-05:00", "warnings": ["Qxbot skipped this update: KeyError"]}) + "\n")
    return s


def _run(i, conclusion, minutes_ago):
    t = (datetime(2026, 12, 28, 15, 0) - timedelta(minutes=minutes_ago)).isoformat() + "Z"
    return {"id": i, "status": "completed", "conclusion": conclusion, "created_at": t}


def _decide(tmp_path, prev=PREV, runs=None, last_row=None):
    env = _fake_gh(tmp_path, prev, runs)
    r = subprocess.run([BASH, str(SCRIPT), "decide", str(_store(tmp_path, last_row))], env=env, capture_output=True,
                       text=True, cwd=tmp_path)
    return r.returncode, dict(l.split("=", 1) for l in r.stdout.splitlines() if "=" in l), r.stderr


def test_two_failures_in_a_row_roll_back(tmp_path):
    code, out, err = _decide(tmp_path, runs=[_run(899, "failure", 15), _run(898, "success", 30)])
    assert code == 0 and out["previous_sha"] == PREV and "two in a row" in out["reason"]


def test_one_failure_does_not_roll_back(tmp_path):
    code, out, err = _decide(tmp_path, runs=[_run(899, "success", 15), _run(898, "failure", 30)])
    assert code == 1 and not out and "first failure" in err


def test_previous_update_was_a_rollback_rolls_back_again(tmp_path):
    """A rollback tick succeeds (so the next tick isn't counted as a failure); its run-log row says it was one."""
    row = {"t": "2026-12-28T14:45:00-05:00", "warnings": [], "rolled_back": True, "live_code": LIVE[:12]}
    code, out, _ = _decide(tmp_path, runs=[_run(899, "success", 15)], last_row=row)
    assert code == 0 and "already ran on the previous code" in out["reason"]


@pytest.mark.parametrize("prev, why", [(LIVE, "same commit as live"), (None, "no live-previous branch"),
                                       ("not-a-sha", "did not read as a commit")])
def test_no_rollback_without_older_code(tmp_path, prev, why):
    code, out, err = _decide(tmp_path, prev=prev, runs=[_run(899, "failure", 15)],
                             last_row={"t": "2026-12-28T14:45:00-05:00", "rolled_back": True})
    assert code == 1 and not out and why in err


def test_decision_skips_this_run_and_cancelled_runs_and_fails_safe(tmp_path):
    runs = [_run(900, "failure", 1), _run(899, "cancelled", 10), _run(898, "failure", 20), _run(897, "success", 35)]
    assert _decide(tmp_path, runs=runs)[0] == 0
    for sub, runs in (("b", [_run(900, "failure", 1), _run(899, "cancelled", 10), _run(898, "success", 20)]),
                      ("c", None)):                                       # c: the run list can't be read
        (tmp_path / sub).mkdir()
        assert _decide(tmp_path / sub, runs=runs)[0] == 1


def test_decision_never_sees_trading_secrets():
    """The decision step gets the job token to read runs; the update never does, and the decision gets no secrets."""
    steps = {s.get("name"): s for s in _jobs("tick.yml")["tick"]["steps"]}
    dec = steps["Rollback decision"]
    assert set(dec["env"]) == {"GH_TOKEN", "REPO"} and "secrets." not in json.dumps(dec)
    for name in ("Tick and private-words guard", "Rollback, one update on the previous release"):
        assert "GH_TOKEN" not in steps[name]["env"] and "github.token" not in json.dumps(steps[name])


# ---- the tick step: exit 3 hands over to the decision, anything else is the tick's result as before ----

@pytest.mark.parametrize("rc, has_script, want_exit, crashed", [
    (0, True, 0, False), (3, True, 0, True), (3, False, 3, False), (4, True, 4, False), (1, True, 1, False)])
def test_tick_step_hands_a_crash_to_the_rollback_decision(tmp_path, rc, has_script, want_exit, crashed):
    run = next(s["run"] for s in _jobs("tick.yml")["tick"]["steps"] if s.get("name") == "Tick and private-words guard")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "tick_update.sh").write_text(f"#!/usr/bin/env bash\nexit {rc}\n")
    (tmp_path / "scripts" / "tick_update.sh").chmod(0o755)
    if has_script:
        shutil.copy(SCRIPT, tmp_path / "scripts" / "tick_rollback.sh")
    out = tmp_path / "out.txt"
    out.write_text("")
    r = subprocess.run([BASH, "-e", "-c", run], cwd=tmp_path, env={**os.environ, "GITHUB_OUTPUT": str(out)},
                       capture_output=True, text=True)
    assert r.returncode == want_exit, r.stdout + r.stderr
    assert ("crashed=true" in out.read_text()) == crashed


# ---- the rollback run on a real (dress-rehearsal) store ----

AT = "2026-12-23T10:30"


@pytest.fixture
def store(tmp_path, monkeypatch):
    """A dress-rehearsal store committed as a git repo, like the tick's data-branch checkout."""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import dry_run
    for k in ("PRIVATE_WORDS", "RIVALS_FETCH", "ALPACA_API_KEY", "ALPACA_SECRET_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    d = tmp_path / "store"
    monkeypatch.setenv("STORE_DIR", str(d))
    dry_run.run(str(d), days=2)
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    _git(d, "add", "-A")
    _git(d, "commit", "-qm", "data")
    monkeypatch.setenv("ARENA_DRY_RUN_AT", AT)   # tick_update.sh runs the offline tick instead of arena.live
    return d


def _older_checkout(tmp_path) -> Path:
    """The previous release's code in its own folder (here the same files, linked, so only the folder differs)."""
    old = tmp_path / "rollback-code"
    old.mkdir()
    for p in ROOT.iterdir():
        if p.name not in (".git", ".claude", "out"):
            (old / p.name).symlink_to(p)
    return old


def _crash_whole_update(tmp_path, monkeypatch, only_in: Path | None):
    """A release whose whole update crashes (nothing saved): a sitecustomize breaks arena.live.tick, in every
    process started in `only_in` (the new release's folder), or everywhere when None (the data is at fault)."""
    d = tmp_path / "inject"
    d.mkdir()
    cond = f"os.getcwd() == {str(only_in.resolve())!r}" if only_in else "True"
    (d / "sitecustomize.py").write_text(
        "import os, sys\n"
        f"if {cond}:\n"
        f"    sys.path.insert(0, {str(ROOT)!r})\n"
        "    from arena import live\n"
        "    def tick(*a, **k):\n"
        "        raise RuntimeError('qxbroken release')\n"
        "    live.tick = tick\n")
    monkeypatch.setenv("PYTHONPATH", str(d))


def _rows(store):
    return [json.loads(l) for f in sorted((store / "runs").glob("*.jsonl")) for l in f.read_text().splitlines() if l]


def test_crashing_release_falls_back_to_the_previous_code_and_saves(store, tmp_path, monkeypatch):
    before = _rows(store)
    old = _older_checkout(tmp_path)
    _crash_whole_update(tmp_path, monkeypatch, only_in=ROOT)
    r = subprocess.run([str(ROOT / "scripts" / "tick_update.sh"), str(store)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 3                                                   # the candidate crashed: nothing saved
    summary = tmp_path / "summary.md"
    env = {**os.environ, "LIVE_SHA": LIVE, "PREV_SHA": PREV, "GITHUB_STEP_SUMMARY": str(summary)}
    r = subprocess.run([str(SCRIPT), "run", str(store), str(old)], cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "::warning title=Rollback::Running on the previous code: the newest release failed twice" in r.stdout
    assert "Rollback" in summary.read_text()
    rows = _rows(store)
    assert len(rows) == len(before) + 1 and rows[:-1] == before               # exactly one new update, marked
    new = rows[-1]
    assert new["t"].startswith(AT) and new["rolled_back"] is True
    assert new["live_code"] == LIVE[:12] and new["previous_code"] == PREV[:12]
    assert _git(store, "status", "--porcelain").stdout.strip()                # something to save, as a normal tick
    st = json.loads((store / "seasons" / "rehearsal" / "state" / "cautious.json").read_text())
    assert st["last_decision"] == AT[:10]                                      # the bots really traded on the old code


def test_old_code_failing_too_saves_nothing(store, tmp_path, monkeypatch):
    """The guard rail: if the previous release fails on the same data, the data is at fault. Stop, never loop."""
    old = _older_checkout(tmp_path)
    _crash_whole_update(tmp_path, monkeypatch, only_in=None)
    r = subprocess.run([str(SCRIPT), "run", str(store), str(old)], cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, "LIVE_SHA": LIVE, "PREV_SHA": PREV})
    assert r.returncode == 3 and "the previous code failed too" in r.stdout
    assert _git(store, "status", "--porcelain").stdout.strip() == ""           # the store is back as checked out
    assert r.stdout.count("qxbroken") <= 2                                     # one attempt, no retries


def test_rollback_tick_shows_in_status_json(tmp_path, monkeypatch):
    """The monitor (and so status.json, the watchdog's one file) says the bots run the previous code, as a WARN."""
    import sys
    from arena import calendar as cal, monitor
    sys.path.insert(0, str(ROOT / "tests"))
    from test_status import make_arena
    now = datetime(2026, 12, 28, 14, 0, tzinfo=cal.ET)
    row = {"t": (now - timedelta(minutes=8)).isoformat(), "session": "regular", "seconds": 40, "source": "alpaca",
           "trades": 0, "warnings": [], "rolled_back": True, "live_code": LIVE[:12], "previous_code": PREV[:12]}
    store, root = make_arena(tmp_path, monkeypatch, now, rows=[row])
    monkeypatch.delenv("PRIVATE_WORDS", raising=False)
    res = monitor.status(now, root)
    line = next(c for c in res["checks"] if c["key"] == "rollback")
    assert line["level"] == "WARN"
    assert line["text"].startswith("Running on the previous code: the newest release failed twice; Claude's checks will fix it")
    assert LIVE[:12] in line["text"] and PREV[:12] in line["text"] and "\u2014" not in line["text"]
    doc = monitor.write_status(store, res, live_sha=LIVE)
    assert doc["rolled_back"] is True and doc["rollback"]["live"] == LIVE[:12] and doc["rollback"]["previous"] == PREV[:12]
    assert doc["overall"] != "OK"
    row.pop("rolled_back")
    (store / "runs" / f"{now:%Y-%m}.jsonl").write_text(json.dumps(row) + "\n")
    doc = monitor.write_status(store, monitor.status(now, root))
    assert doc["rolled_back"] is False and doc["rollback"] is None
    assert "rollback" not in {c["id"] for c in doc["checks"]}


# ---- workflow structure: who writes live-previous, and how the tick reads it ----

def test_tick_rollback_checks_out_live_previous_without_credentials():
    steps = _jobs("tick.yml")["tick"]["steps"]
    names = [s.get("name") or s.get("uses", "").split("@")[0] for s in steps]
    co = [s for s in steps if s.get("uses", "").startswith("actions/checkout@") and s["with"].get("path") == "rollback-code"]
    assert len(co) == 1 and co[0]["with"]["persist-credentials"] is False
    assert co[0]["with"]["ref"] == "${{ steps.decide.outputs.previous_sha }}"   # exactly the commit the decision read
    assert co[0]["if"] == "steps.decide.outputs.previous_sha != ''"
    order = ["Tick and private-words guard", "Rollback decision", "Rollback, one update on the previous release",
             "Self-check (status.json)", "Save state"]
    assert [names.index(n) for n in order] == sorted(names.index(n) for n in order)
    assert names.index("Rollback decision") < steps.index(co[0]) < names.index("Rollback, one update on the previous release")
    roll = steps[names.index("Rollback, one update on the previous release")]
    assert "scripts/overlay_content.sh" in roll["run"] and "scripts/tick_rollback.sh run store rollback-code" in roll["run"]
    guard = steps[names.index("Tick and private-words guard")]
    assert {k: v for k, v in guard["env"].items()} == {k: v for k, v in roll["env"].items() if k != "PREV_SHA"}
    dec = steps[names.index("Rollback decision")]
    assert dec["if"] == "steps.tick.outputs.crashed == 'true'" and "exit 3" in dec["run"]
    assert int(_jobs("tick.yml")["tick"]["timeout-minutes"]) <= 10


def _promote_run() -> str:
    step = next(s for s in _jobs("ci.yml")["promote"]["steps"] if s.get("name") == "Move live to this tested commit")
    return step["run"]


def test_promote_writes_live_previous_only_as_a_fast_forward():
    run = _promote_run()
    pushes = [l.strip() for l in run.splitlines() if "git push" in l]
    assert any('"$old:refs/heads/live-previous"' in p for p in pushes)
    for p in pushes:
        assert "--force" not in p and " -f " not in p and ":+" not in p and '"+' not in p and "--delete" not in p
    assert run.index("refs/heads/live-previous") < run.index('"$GITHUB_SHA:refs/heads/live"')   # recorded first
    assert "merge-base --is-ancestor origin/live-previous" in run


def test_nothing_else_writes_live_previous():
    hits = []
    for f in [*WF.glob("*.yml"), *(ROOT / "scripts").glob("*")]:
        if f.is_file():
            for l in f.read_text(errors="ignore").splitlines():
                if "live-previous" in l and re.search(r"git push|git update-ref|/git/refs|git branch", l):
                    hits.append(f"{f.name}: {l.strip()}")
    assert hits and all(h.startswith("ci.yml:") for h in hits), hits
    assert len([h for h in hits if "git push" in h]) == 1


def _remote(tmp_path):
    """A bare 'GitHub' with main and live, a clone like the promote job's checkout, and a no-op gh."""
    bare, work = tmp_path / "origin.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    subprocess.run(["git", "clone", "-q", str(bare), str(work)], check=True, capture_output=True)
    _git(work, "checkout", "-qb", "main")
    shas = []
    for i in range(4):
        (work / "f.txt").write_text(str(i))
        _git(work, "add", "f.txt")
        _git(work, "commit", "-qm", f"c{i}")
        shas.append(_git(work, "rev-parse", "HEAD").stdout.strip())
    _git(work, "push", "-q", "origin", "main")
    _git(work, "push", "-q", "origin", f"{shas[0]}:refs/heads/live")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "gh").write_text("#!/usr/bin/env bash\nexit 0\n")
    (bin_ / "gh").chmod(0o755)
    return bare, work, shas, bin_


def _promote(tmp_path, work, bin_, sha):
    summary = tmp_path / "summary.md"
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "GITHUB_SHA": sha, "GITHUB_REPOSITORY": "qx/arena",
           "GH_TOKEN": "qx", "GITHUB_STEP_SUMMARY": str(summary)}
    r = subprocess.run([BASH, "-e", "-c", _promote_run()], cwd=work, env=env, capture_output=True, text=True)
    return r, summary.read_text() if summary.exists() else ""


def _ref(bare, name):
    r = subprocess.run(["git", "-C", str(bare), "rev-parse", "-q", "--verify", f"refs/heads/{name}"],
                       capture_output=True, text=True)
    return r.stdout.strip() or None


def test_promote_records_live_previous_then_moves_live(tmp_path):
    bare, work, shas, bin_ = _remote(tmp_path)
    r, summary = _promote(tmp_path, work, bin_, shas[1])                        # first time: creates the branch
    assert r.returncode == 0, r.stderr
    assert _ref(bare, "live") == shas[1] and _ref(bare, "live-previous") == shas[0]
    assert "live-previous recorded" in summary
    r, _ = _promote(tmp_path, work, bin_, shas[3])                              # next release: a fast-forward
    assert r.returncode == 0 and _ref(bare, "live") == shas[3] and _ref(bare, "live-previous") == shas[1]
    r, _ = _promote(tmp_path, work, bin_, shas[2])                              # an older, slower run: nothing moves
    assert r.returncode == 0 and _ref(bare, "live") == shas[3] and _ref(bare, "live-previous") == shas[1]
    r, _ = _promote(tmp_path, work, bin_, shas[3])                              # a re-run: live-previous stays
    assert r.returncode == 0 and _ref(bare, "live-previous") == shas[1]


def test_promote_still_moves_live_when_live_previous_cannot_move(tmp_path):
    """live-previous somewhere live never was (it can't fast-forward): warn, say so in the summary, still promote."""
    bare, work, shas, bin_ = _remote(tmp_path)
    _git(work, "checkout", "-q", "--orphan", "stray")
    (work / "g.txt").write_text("x")
    _git(work, "add", "g.txt")
    _git(work, "commit", "-qm", "stray")
    _git(work, "push", "-q", "origin", "HEAD:refs/heads/live-previous")
    stray = _ref(bare, "live-previous")
    _git(work, "checkout", "-q", "main")
    r, summary = _promote(tmp_path, work, bin_, shas[1])
    assert r.returncode == 0, r.stderr
    assert _ref(bare, "live") == shas[1] and _ref(bare, "live-previous") == stray   # never forced
    assert "::warning::live-previous is not behind live" in r.stdout and "no rollback for this release" in summary
