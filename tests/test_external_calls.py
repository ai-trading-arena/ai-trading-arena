"""Paths that reach the bots without passing CI, and outside calls that fail now and then (architecture review,
Dec 24): workflow files are linted and keep their critical structure, nightly price files from main are checked
before a tick uses them, the insider download survives the nightly replacing its files, and Alpaca, Kalshi, git
and pip get a retry within the tick's time budget. Everything here is hermetic: fake gh, fake git remotes on disk,
fake HTTP responses."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest
import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"
BASH = shutil.which("bash")


def _wf(name: str) -> dict:
    return yaml.safe_load((WF / name).read_text())


def _on(doc: dict) -> dict:
    return doc.get("on", doc.get(True)) or {}   # YAML 1.1 reads a bare `on` key as True


# ---- every workflow parses, is pinned, has a timeout, and its shell steps are valid bash ----

@pytest.mark.parametrize("wf", sorted(p.name for p in WF.glob("*.yml")))
def test_workflow_parses_with_pinned_actions_and_timeouts(wf):
    doc = _wf(wf)
    assert isinstance(doc, dict) and doc.get("jobs"), f"{wf} has no jobs"
    assert _on(doc), f"{wf} has no triggers"
    for jname, job in doc["jobs"].items():
        assert "timeout-minutes" in job, f"{wf}: job {jname} has no timeout-minutes (GitHub's default is 6 hours)"
        assert 0 < int(job["timeout-minutes"]) <= 350, f"{wf}: job {jname}"
        uses = [job["uses"]] if "uses" in job else [s["uses"] for s in job.get("steps", []) if "uses" in s]
        for u in uses:
            assert u.startswith("./") or re.search(r"@[0-9a-f]{40}$", u), f"{wf}: {jname} uses {u} without a SHA"


def _run_blocks():
    for f in sorted(WF.glob("*.yml")):
        for jname, job in _wf(f.name)["jobs"].items():
            for i, s in enumerate(job.get("steps", [])):
                if "run" in s and s.get("shell", "bash") == "bash":
                    yield f"{f.name}:{jname}:{s.get('name') or i}", s["run"]


@pytest.mark.parametrize("where, script", list(_run_blocks()), ids=lambda x: x if ":" in str(x) else "")
def test_every_run_step_is_valid_bash(where, script):
    """A missing `fi` or quote in tick.yml would fail every tick; `bash -n` catches it here (actionlint in CI adds
    shellcheck's error checks)."""
    r = subprocess.run([BASH, "-n"], input=script, capture_output=True, text=True)
    assert r.returncode == 0, f"{where}: {r.stderr}"


def test_ci_lints_workflows_with_a_pinned_actionlint():
    jobs = _wf("ci.yml")["jobs"]
    lint = jobs["workflow-lint"]
    assert lint["permissions"] == {"contents": "read"}
    step = next(s for s in lint["steps"] if "actionlint" in s.get("name", ""))
    assert re.fullmatch(r"\d+\.\d+\.\d+", step["env"]["ACTIONLINT_VERSION"])
    assert re.fullmatch(r"[0-9a-f]{64}", step["env"]["ACTIONLINT_SHA256"])
    assert "sha256sum -c" in step["run"]
    assert step["run"].index("sha256sum -c") < step["run"].index("tar xzf")   # checked before it is unpacked or run
    assert "workflow-lint" in jobs["promote"]["needs"]                          # a lint failure holds live back


# ---- tick.yml and heartbeat.yml keep their critical structure (they reach production from main) ----

def _steps(job: dict) -> list[str]:
    return [s.get("name") or s.get("uses", "").split("@")[0] for s in job["steps"]]


def test_tick_workflow_keeps_its_critical_structure():
    doc = _wf("tick.yml")
    assert "workflow_dispatch" in _on(doc)                                 # the heartbeat starts it
    assert doc["permissions"] == {"contents": "write", "actions": "read"}   # actions: read for the self-check (status.json)
    assert doc["concurrency"] == {"group": "arena-writer", "cancel-in-progress": False}
    tick = doc["jobs"]["tick"]
    assert int(tick["timeout-minutes"]) <= 10 and "permissions" not in tick
    co = [s for s in tick["steps"] if s.get("uses", "").startswith("actions/checkout@")]
    assert co[0]["with"]["ref"] == "live" and co[0]["with"]["persist-credentials"] is False   # code from live
    assert co[1]["with"]["ref"] == "data" and co[1]["with"]["path"] == "store"
    assert co[1]["with"]["persist-credentials"] is False                   # no saved write token (M1, Dec 24)
    names = _steps(tick)
    order = ["Code from live (passed CI), content from main", "actions/setup-python", "Whale bot data",
             "Price panel cache", "Tick and private-words guard", "Save state", "Assemble site"]
    at = [names.index(n) for n in order]                                   # other steps may be added in between
    assert at == sorted(at), names
    guard = next(s for s in tick["steps"] if s.get("name") == "Tick and private-words guard")
    assert "scripts/tick_update.sh store" in guard["run"]
    deploy = doc["jobs"]["deploy"]
    assert deploy["permissions"] == {"pages": "write", "id-token": "write"} and deploy["needs"] == "tick"
    assert deploy["concurrency"] == PAGES_DEPLOY                            # one queue for every Pages deploy (E4)
    # Kalshi's series list has its own cache entry keyed on the New York day, restored before the tick (P2/E8):
    # the panel cache never saves on a hit, so a list kept under its key was fetched again every tick.
    kc = next(s for s in tick["steps"] if s.get("name") == "Kalshi series cache")
    assert kc["uses"].startswith("actions/cache@") and kc["with"]["key"] == "kalshi-series-${{ steps.kday.outputs.day }}"
    day = next(s for s in tick["steps"] if s.get("id") == "kday")
    assert "TZ=America/New_York date +%F" in day["run"] and "GITHUB_OUTPUT" in day["run"]
    assert guard["env"]["KALSHI_CACHE_DIR"] == kc["with"]["path"]
    panel = next(s for s in tick["steps"] if s.get("name") == "Price panel cache")
    assert not kc["with"]["path"].startswith(panel["with"]["path"])         # not inside the panel cache's folder
    assert names.index("Kalshi series day") < names.index("Kalshi series cache") < names.index("Tick and private-words guard")
    keep = doc["jobs"]["keepalive"]
    assert keep["permissions"] == {"actions": "write"} and int(keep["timeout-minutes"]) <= 5
    assert keep["if"] == "github.event_name == 'schedule'"                 # not on ticks the heartbeat started (E6)
    assert "heartbeat.yml/dispatches" in keep["steps"][0]["run"]
    for jname, job in doc["jobs"].items():
        if jname != "tick":
            assert "secrets." not in str(job), f"tick.yml job {jname} must not see secrets"


PAGES_DEPLOY = {"group": "pages-deploy", "cancel-in-progress": False}


def test_every_pages_deploy_shares_one_queue_and_runs_once_per_commit():
    """E4 (Dec 24): a main push deployed from pages.yml's push trigger and again from promote's dispatch, in other
    queues than the tick's deploy, so an older site could finish last. Now every job that deploys Pages is in one
    group, and pages.yml starts only by dispatch (promote after CI, the family card, by hand)."""
    deployers = []
    for f in sorted(WF.glob("*.yml")):
        doc = _wf(f.name)
        for jname, job in doc["jobs"].items():
            if any(s.get("uses", "").startswith("actions/deploy-pages@") for s in job.get("steps", [])):
                deployers.append(f"{f.name}:{jname}")
                assert job.get("concurrency") == PAGES_DEPLOY, f"{f.name}:{jname}"
                assert (doc.get("concurrency") or {}).get("group") != "pages-deploy", f.name   # job level only
    assert deployers == ["pages.yml:deploy", "tick.yml:deploy"]
    pages = _wf("pages.yml")
    assert set(_on(pages)) == {"workflow_dispatch"}                          # no second deploy on push
    assert pages["jobs"]["build"]["concurrency"]["group"] != "pages-deploy"
    assert "pages.yml/dispatches" in str(_wf("ci.yml")["jobs"]["promote"])    # promote still redeploys after CI
    assert "pages.yml" in (WF / "family-card.yml").read_text()


def test_heartbeat_workflow_keeps_its_critical_structure():
    doc = _wf("heartbeat.yml")
    assert "workflow_dispatch" in _on(doc) and _on(doc).get("schedule")
    assert doc["permissions"] == {"contents": "read", "actions": "write"}
    assert doc["concurrency"] == {"group": "market-heartbeat", "cancel-in-progress": False}
    beat = doc["jobs"]["beat"]
    assert 300 <= int(beat["timeout-minutes"]) < 360                       # hands off before GitHub's 6-hour limit
    co = beat["steps"][0]
    assert co["uses"].startswith("actions/checkout@") and co["with"]["ref"] == "live"
    assert co["with"]["persist-credentials"] is False
    assert "secrets." not in (WF / "heartbeat.yml").read_text()
    run = beat["steps"][1]["run"]
    assert "tick.yml/dispatches" in run
    assert "heartbeat.yml/dispatches" in run.split("done")[-1]              # hands off after the loop
    assert "python3 scripts/heartbeat_mode.py" in run and 'exit 1' in run   # a broken helper stops, never loops
    # Backup start times (E11, Dec 24): three on weekdays (six before), the two off-hours ones unchanged.
    crons = [c["cron"] for c in _on(doc)["schedule"]]
    weekday = [c for c in crons if c.endswith("* * 1-5")]
    assert len(weekday) == 3 and len(crons) == 5, crons
    assert min(int(c.split()[1]) for c in weekday) == 13                    # one before the open in EDT and EST


# ---- M1 (security scan, Dec 24): no job that reads outside data keeps a write token in .git ----

PUSHERS = {"tick.yml": {"tick": ["Save state"]},
           "nightly.yml": {"fetch": ["Save final results", "Commit"]},
           "family-card.yml": {"card": ["Save and publish"]}}


@pytest.mark.parametrize("wf", sorted(PUSHERS))
def test_write_token_reaches_only_the_push_steps(wf):
    doc = _wf(wf)
    for jname, job in doc["jobs"].items():
        for s in job.get("steps", []):
            if s.get("uses", "").startswith("actions/checkout@"):
                assert s["with"]["persist-credentials"] is False, f"{wf}:{jname} keeps a token in .git"
        pushers = PUSHERS[wf].get(jname, [])
        for s in job.get("steps", []):
            name, run, env = s.get("name", ""), s.get("run", ""), s.get("env") or {}
            if "git push" in run or "push -q" in run:
                assert name in pushers, f"{wf}:{name} pushes"
            if name in pushers:
                assert env.get("PUSH_TOKEN") == "${{ github.token }}"
                assert "sgit()" in run and re.search(r"(?<![s\w-])git (push|pull|commit|fetch)", run) is None, name
                assert "credential.helper=" in run and "core.hooksPath=/dev/null" in run
                assert "credential.https://github.com.helper=!f()" in run and '"password=$PUSH_TOKEN"' in run
                for line in run.splitlines():
                    if re.search(r"\bpython3?\b", line):
                        assert "env -u PUSH_TOKEN" in line, line        # the token never reaches Python
            else:
                assert "PUSH_TOKEN" not in json.dumps(s), f"{wf}:{name}"
            # A step that holds the job token hands it to gh only: Python and the update never get it.
            if "github.token" in json.dumps(env) and name not in pushers:
                for line in run.splitlines():
                    if re.search(r"(^|\s)python3?\s", line):
                        assert "env -u GH_TOKEN" in line, f"{wf}:{name}: {line}"
    tick_like = PUSHERS[wf]
    assert all(n in [s.get("name") for s in doc["jobs"][j]["steps"]] for j, ns in tick_like.items() for n in ns)


def test_tick_update_never_holds_the_token():
    steps = {s.get("name"): s for s in _wf("tick.yml")["jobs"]["tick"]["steps"]}
    for n in ("Tick and private-words guard", "Rollback, one update on the previous release", "Price panel cache"):
        assert "github.token" not in json.dumps(steps[n]), n


def _save_state_env(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    (bindir / "sleep").write_text("#!/bin/sh\nexit 0\n")
    (bindir / "sleep").chmod(0o755)
    return {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1", "PUSH_TOKEN": "Qxt0ken-not-real"}


def test_tick_save_state_pushes_without_a_saved_token_or_the_stores_hooks(tmp_path):
    """The Save state step on a fake remote: it commits and pushes, nothing writes the token into .git, and a hook
    an earlier step could have planted in the store (pre-commit, pre-push) never runs."""
    from test_workflows import _step_script

    def git(*a, cwd):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True,
                              capture_output=True, text=True)

    origin, seed = tmp_path / "origin.git", tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "data", str(origin)], check=True)
    git("init", "-q", "-b", "data", str(seed), cwd=tmp_path)
    (seed / "state.json").write_text("{}")
    git("add", "-A", cwd=seed)
    git("commit", "-qm", "seed", cwd=seed)
    git("push", "-q", str(origin), "data", cwd=seed)
    git("clone", "-q", "-b", "data", str(origin), "store", cwd=tmp_path)
    store = tmp_path / "store"
    (store / "state.json").write_text('{"cash": 1}')
    planted = tmp_path / "planted"
    for hook in ("pre-commit", "pre-push", "post-rewrite", "reference-transaction"):
        h = store / ".git" / "hooks" / hook
        h.write_text(f"#!/bin/sh\necho {hook} >> {planted}\nenv >> {planted}\n")
        h.chmod(0o755)
    r = subprocess.run([BASH, "-e", "-c", _step_script("tick.yml", "Save state")], cwd=store,
                       env=_save_state_env(tmp_path), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    shown = subprocess.run(["git", "show", "data:state.json"], cwd=origin, capture_output=True, text=True, check=True)
    assert shown.stdout == '{"cash": 1}'
    assert not planted.exists()
    assert "Qxt0ken" not in (store / ".git" / "config").read_text() + r.stdout + r.stderr


def test_push_steps_share_one_git_helper():
    """The four push steps define the same sgit() (one reviewed definition, copied: the tick runs live's scripts,
    so a helper script would reach it only after CI promotes it)."""
    from test_workflows import _step_script
    defs = set()
    for wf, jobs in PUSHERS.items():
        for names in jobs.values():
            for n in names:
                run = _step_script(wf, n)
                defs.add(run[run.index("sgit() {"):run.index("}\n", run.index("; f'")) + 2])
    assert len(defs) == 1, defs


# ---- overlay_content.sh: price files from main are checked like JSON ----

def _git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=qx", "-c", "user.email=qx@example.invalid", *args], cwd=cwd, check=True,
                   capture_output=True, text=True)


HEAD = "Date,Open,High,Low,Close,Volume\n"


def _csv(*rows) -> str:
    return HEAD + "".join(f"{d},{c},{c},{c},{c},100\n" for d, c in rows)


GOOD_LIVE = _csv(("2026-12-21", 100), ("2026-12-22", 101))


def _repos(tmp_path, main_files: dict, live_files: dict | None = None):
    """A live checkout whose origin has a main branch with `main_files` changed on top of the live copies."""
    origin, live = tmp_path / "origin.git", tmp_path / "live"
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    live.mkdir()
    _git(live, "init", "-q", "-b", "live")
    for rel, text in (live_files or {"data/history/SPY.csv": GOOD_LIVE, "data/history/QQQ.csv": GOOD_LIVE}).items():
        (live / rel).parent.mkdir(parents=True, exist_ok=True)
        (live / rel).write_text(text)
    _git(live, "add", "-A")
    _git(live, "commit", "-qm", "live")
    _git(live, "remote", "add", "origin", str(origin))
    _git(live, "push", "-q", "origin", "live:main")
    work = tmp_path / "main"
    _git(tmp_path, "clone", "-q", "-b", "main", str(origin), str(work))
    for rel, text in main_files.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text)
    _git(work, "add", "-A")
    _git(work, "commit", "-qm", "main")
    _git(work, "push", "-q", "origin", "main")
    return live


def _overlay(live, env=None):
    return subprocess.run([BASH, str(ROOT / "scripts" / "overlay_content.sh")], cwd=live, capture_output=True,
                          text=True, env=env, timeout=60)


NEWER = _csv(("2026-12-21", 100), ("2026-12-22", 101), ("2026-12-23", 102))


@pytest.mark.parametrize("bad, why", [
    ("Date,Close\n2026-12-23,1\n", "columns are not"),
    (HEAD, "has no price rows"),
    (_csv(("2026-12-21", 100), ("2026-12-23", 101), ("2026-12-22", 102)), "not in increasing order"),
    (_csv(("2026-12-21", 100), ("2026-12-21", 100)), "not in increasing order"),
    (_csv(("2026-12-21", 100), ("2026-12-22", "nan")), "implausible close"),
    (_csv(("2026-12-21", 100), ("2026-12-22", "")), "has no close"),
    (_csv(("2026-12-21", 100), ("2026-12-22", -3)), "implausible close"),
    (_csv(("2026-12-21", 100), ("2026-12-22", 9000)), "jumps more than"),
    (_csv(("2026-12-21", 100)), "before the live copy"),                    # truncated: ends earlier than live
    (HEAD + "2026-12-21,1,1,1\n", "is short"),
    (HEAD + "12/21/2026,1,1,1,1,1\n", "no valid date"),
])
def test_overlay_keeps_live_copy_of_a_bad_price_file(tmp_path, bad, why):
    live = _repos(tmp_path, {"data/history/SPY.csv": bad, "data/history/QQQ.csv": NEWER})
    r = _overlay(live)
    assert r.returncode == 0, r.stderr
    assert (live / "data/history/SPY.csv").read_text() == GOOD_LIVE              # the live copy
    assert (live / "data/history/QQQ.csv").read_text() == NEWER                  # good content still comes
    line = next(x for x in r.stdout.splitlines() if "SPY.csv" in x)
    assert line.startswith("::warning::data/history/SPY.csv from main") and why in line
    assert "keeps the live copy" in line


def test_overlay_leaves_out_a_bad_new_price_file_and_checks_dividends(tmp_path):
    live = _repos(tmp_path, {"data/history/NEW.csv": "garbage\n",
                             "data/history/actions/dividends.csv": "when,what\n1,2\n",
                             "data/history/SPY.csv": NEWER})
    r = _overlay(live)
    assert r.returncode == 0, r.stderr
    assert not (live / "data/history/NEW.csv").exists()
    assert not (live / "data/history/actions/dividends.csv").exists()
    assert "data/history/NEW.csv from main columns are not" in r.stdout and "leaves it out" in r.stdout
    assert (live / "data/history/SPY.csv").read_text() == NEWER


def test_overlay_accepts_the_real_price_history():
    """No false alarms on the committed history (reverse-split funds run into the billions, crypto moves a lot)."""
    script = (ROOT / "scripts" / "overlay_content.sh").read_text()
    py = script.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
    r = subprocess.run(["python3", "-I", "-c", py, "data/history"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout == "", r.stdout + r.stderr


def test_overlay_goes_on_with_live_copies_when_main_cannot_be_fetched(tmp_path):
    live = _repos(tmp_path, {"data/history/SPY.csv": NEWER})
    _git(live, "remote", "set-url", "origin", str(tmp_path / "missing.git"))
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "sleep").write_text("#!/bin/sh\nexit 0\n")
    (bindir / "sleep").chmod(0o755)
    r = _overlay(live, env={**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}"})
    assert r.returncode == 0, r.stderr
    assert "could not fetch main's content after 3 tries" in r.stdout
    assert (live / "data/history/SPY.csv").read_text() == GOOD_LIVE


# ---- get_insider_data.sh: survives the nightly's --clobber upload, never fails the job ----

def _tarball(path: Path, n: int = 2) -> None:
    src = path.parent / "src"
    (src / "prices").mkdir(parents=True, exist_ok=True)
    for i in range(n):
        (src / "prices" / f"QX{i}.csv").write_text(HEAD)
    (src / "price_sources.csv").write_text("ticker,source\n")
    with tarfile.open(path, "w:gz") as t:
        t.add(src / "prices", arcname="prices")
        t.add(src / "price_sources.csv", arcname="price_sources.csv")


def _insider_env(tmp_path, answers: list[str], asset: str | None = None):
    """A fake gh that answers each `release download` from `answers` in turn: ok (full release), missing (no
    tarball, as mid-clobber), corrupt (a cut-short tarball), down (a network error), none (no release). A download
    with `-p '*.csv.gz'` (the small files only) gets just those files. `gh api` prints `asset` (the prices.tar.gz
    id and upload time) or fails when it is None. Every call is logged with whether it saw a token."""
    good = tmp_path / "good.tar.gz"
    _tarball(good)
    bindir, state = tmp_path / "bin", tmp_path / "answers"
    bindir.mkdir(exist_ok=True)
    state.write_text("\n".join(answers) + "\n")
    (tmp_path / "asset").write_text(asset or "")
    (bindir / "gh").write_text(f"""#!/bin/bash
echo "$1 token=${{GH_TOKEN:+yes}} $*" >> {tmp_path / "calls"}
if [ "$1" = api ]; then
  [ -s {tmp_path / "asset"} ] || {{ echo "HTTP 502" >&2; exit 1; }}
  cat {tmp_path / "asset"}; echo; exit 0
fi
a=$(head -n 1 {state}); sed -i 1d {state}
small=""
while [ $# -gt 0 ]; do [ "$1" = -D ] && d=$2; [ "$1" = -p ] && small=$2; shift; done
case "$a" in
  ok) if [ -z "$small" ]; then cp {good} "$d/prices.tar.gz"; fi; echo rows > "$d/purchases.csv.gz"; echo new > "$d/recent.csv.gz";;
  missing) echo rows > "$d/purchases.csv.gz";;
  corrupt) head -c 40 {good} > "$d/prices.tar.gz";;
  down) echo "connection reset" >&2; exit 1;;
  none) echo "release not found" >&2; exit 1;;
esac
""")
    (bindir / "gh").chmod(0o755)
    # tar reports whether it was handed the token (it must not be: security scan L3).
    real_tar = shutil.which("tar")
    (bindir / "tar").write_text(f'#!/bin/bash\necho "tar token=${{GH_TOKEN:+yes}}" >> {tmp_path / "calls"}\nexec {real_tar} "$@"\n')
    (bindir / "tar").chmod(0o755)
    (bindir / "sleep").write_text("#!/bin/sh\nexit 0\n")
    (bindir / "sleep").chmod(0o755)
    env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "o/r", "GH_TOKEN": "t0ken"}
    env.pop("INSIDER_ASSET_KEY", None)
    return env


def _insiders(tmp_path, answers, asset=None, extra_env=None, args=()):
    ws = tmp_path / "ws"
    ws.mkdir(exist_ok=True)
    env = {**_insider_env(tmp_path, answers, asset), **(extra_env or {})}
    r = subprocess.run([BASH, str(ROOT / "scripts" / "get_insider_data.sh"), *args], cwd=ws, capture_output=True,
                       text=True, env=env, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    return ws / "data" / "insiders", r.stdout


@pytest.mark.parametrize("first", ["missing", "corrupt", "down"])
def test_insider_download_retries_through_the_clobber_window(tmp_path, first):
    d, out = _insiders(tmp_path, [first, "ok"])
    assert sorted(p.name for p in (d / "prices").iterdir()) == ["QX0.csv", "QX1.csv"]
    assert (d / "purchases.csv.gz").exists() and (d / "price_sources.csv").exists()
    assert "try 1 of 3" in out and "insider data ready: 2 price files" in out


def test_insider_download_keeps_the_previous_copy_when_every_try_fails(tmp_path):
    d = tmp_path / "ws" / "data" / "insiders"
    (d / "prices").mkdir(parents=True)
    (d / "prices" / "OLD.csv").write_text(HEAD)
    (d / "purchases.csv.gz").write_text("old")
    d2, out = _insiders(tmp_path, ["corrupt", "missing", "down"])
    assert [p.name for p in (d2 / "prices").iterdir()] == ["OLD.csv"]
    assert (d2 / "purchases.csv.gz").read_text() == "old"
    assert "::warning::insider data didn't download" in out


def test_insider_download_on_a_fresh_checkout_leaves_whale_waiting(tmp_path):
    d, out = _insiders(tmp_path, ["missing", "missing", "missing"])
    assert not (d / "prices").exists() and not (d / "purchases.csv.gz").exists()   # never a half set
    assert "::warning::" in out


def test_insider_download_without_a_release(tmp_path):
    d, out = _insiders(tmp_path, ["none"])
    assert "no insider-data release yet" in out and not (d / "prices").exists()


# ---- E3 (efficiency scan, Dec 24): the 83 MB tarball only when the release asset changed ----

ASSET = "123456-2026-12-24T01:55:00Z"
KEY = "123456-2026-12-24T01-55-00Z"


def _calls(tmp_path) -> list[str]:
    f = tmp_path / "calls"
    return f.read_text().splitlines() if f.exists() else []


def test_insider_asset_key_is_cache_safe_and_never_fails(tmp_path):
    _, out = _insiders(tmp_path, [], asset=ASSET, args=["--asset-key"])
    assert out.strip() == KEY
    (tmp_path / "calls").unlink()
    _, out = _insiders(tmp_path, [], asset=None, args=["--asset-key"])     # the release can't be read
    assert out.strip() == ""
    _, out = _insiders(tmp_path, [], asset="1-x;rm -rf /", args=["--asset-key"])
    assert out.strip() == ""                                                # anything odd is no key at all


def test_insider_full_download_records_the_asset_and_keeps_no_tarball(tmp_path):
    d, out = _insiders(tmp_path, ["ok"], asset=ASSET)
    assert (d / "prices.asset").read_text().strip() == KEY
    assert not (d / "prices.tar.gz").exists()                               # unpacked, never cached twice
    assert (d / "recent.csv.gz").exists() and (d / "price_sources.csv").exists()
    assert "insider data ready: 2 price files" in out


def test_insider_cache_hit_skips_the_tarball(tmp_path):
    """The cache step put back the price files of this exact asset: only the small .csv.gz files are fetched."""
    d = tmp_path / "ws" / "data" / "insiders"
    (d / "prices").mkdir(parents=True)
    (d / "prices" / "OLD.csv").write_text(HEAD)
    (d / "prices.asset").write_text(KEY + "\n")
    d2, out = _insiders(tmp_path, ["ok"], asset=ASSET, extra_env={"INSIDER_ASSET_KEY": KEY})
    assert [p.name for p in (d2 / "prices").iterdir()] == ["OLD.csv"]       # the cached files, untouched
    assert (d2 / "recent.csv.gz").read_text() == "new\n" and not (d2 / "prices.tar.gz").exists()
    downloads = [c for c in _calls(tmp_path) if c.startswith("release")]
    assert len(downloads) == 1 and "-p *.csv.gz" in downloads[0]
    assert not any(c.startswith("api") for c in _calls(tmp_path))          # the workflow's key, not a second read
    assert "no tarball download" in out


def test_insider_changed_asset_downloads_again(tmp_path):
    d = tmp_path / "ws" / "data" / "insiders"
    (d / "prices").mkdir(parents=True)
    (d / "prices" / "OLD.csv").write_text(HEAD)
    (d / "prices.asset").write_text("999-2026-12-23T01-55-00Z\n")          # an older asset's files
    d2, _ = _insiders(tmp_path, ["ok"], asset=ASSET)
    assert sorted(p.name for p in (d2 / "prices").iterdir()) == ["QX0.csv", "QX1.csv"]
    assert (d2 / "prices.asset").read_text().strip() == KEY


def test_insider_cache_hit_keeps_the_files_when_the_small_download_fails(tmp_path):
    d = tmp_path / "ws" / "data" / "insiders"
    (d / "prices").mkdir(parents=True)
    (d / "prices" / "OLD.csv").write_text(HEAD)
    (d / "purchases.csv.gz").write_text("old")
    (d / "prices.asset").write_text(KEY + "\n")
    d2, out = _insiders(tmp_path, ["down", "down", "down"], extra_env={"INSIDER_ASSET_KEY": KEY})
    assert [p.name for p in (d2 / "prices").iterdir()] == ["OLD.csv"] and (d2 / "purchases.csv.gz").read_text() == "old"
    assert "::warning::" in out


def test_insider_without_a_key_downloads_in_full_and_records_nothing(tmp_path):
    d = tmp_path / "ws" / "data" / "insiders"
    (d / "prices").mkdir(parents=True)
    (d / "prices.asset").write_text(KEY + "\n")
    d2, _ = _insiders(tmp_path, ["ok"], asset=None)                         # the release can't be read
    assert sorted(p.name for p in (d2 / "prices").iterdir()) == ["QX0.csv", "QX1.csv"]
    assert not (d2 / "prices.asset").exists()                               # no stale version left behind


def test_insider_token_goes_to_gh_only(tmp_path):
    _insiders(tmp_path, ["ok"], asset=ASSET)
    calls = _calls(tmp_path)
    assert any(c.startswith("tar ") for c in calls)
    for c in calls:
        assert ("token=yes" in c) == (not c.startswith("tar ")), c


def _whale_steps(wf: str, job: str) -> dict:
    steps = _wf(wf)["jobs"][job]["steps"]
    return {s.get("name"): (i, s) for i, s in enumerate(steps) if s.get("name")}


@pytest.mark.parametrize("wf, job", [("tick.yml", "tick"), ("ci.yml", "live-data-check")])
def test_whale_cache_is_keyed_on_the_release_asset(wf, job):
    st = _whale_steps(wf, job)
    (iv, ver), (ic, cache), (iw, whale), (ip, panel) = (st["Whale data version"], st["Whale price files cache"],
                                                        st["Whale bot data"], st["Price panel cache"])
    assert iv < ic < iw < ip
    assert ver["id"] == "whale" and "--asset-key" in ver["run"] and "GITHUB_OUTPUT" in ver["run"]
    # Only with a live script that knows the key (an older one would treat --asset-key as a full download).
    assert "grep -q INSIDER_ASSET_KEY scripts/get_insider_data.sh" in ver["run"]
    assert cache["uses"].startswith("actions/cache@") and cache["if"] == "steps.whale.outputs.key != ''"
    assert cache["with"]["key"] == "insider-prices-${{ steps.whale.outputs.key }}"
    assert set(cache["with"]["path"].split()) == {"data/insiders/prices", "data/insiders/price_sources.csv",
                                                  "data/insiders/prices.asset"}
    assert whale["env"]["INSIDER_ASSET_KEY"] == "${{ steps.whale.outputs.key }}"
    assert "data/insiders/prices.asset" in panel["with"]["key"] and "prices.tar.gz" not in panel["with"]["key"]
    assert not panel["with"]["path"].startswith("data/insiders")


# ---- retries: Kalshi on 5xx and timeouts, Alpaca once before Yahoo, pip once, all inside the budget ----

class Resp:
    def __init__(self, status=200, body=None):
        self.status_code, self._body, self.headers = status, body or {"ok": 1}, {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)


def _answers(*items):
    calls = []

    def get(url, **kw):
        calls.append(url)
        x = items[len(calls) - 1]
        if isinstance(x, Exception):
            raise x
        return x
    return get, calls


@pytest.fixture
def no_sleep(monkeypatch):
    import time
    slept = []
    monkeypatch.setattr(time, "sleep", lambda s: slept.append(s))
    return slept


@pytest.mark.parametrize("first", [Resp(503), Resp(502), Resp(429), requests.Timeout("slow"),
                                   requests.ConnectionError("reset")])
def test_kalshi_retries_server_errors_and_timeouts(monkeypatch, no_sleep, first):
    from arena import kalshi
    get, calls = _answers(first, Resp(200))
    monkeypatch.setattr(kalshi, "safe_get", get)
    assert kalshi._get("/markets") == {"ok": 1}
    assert len(calls) == 2 and 2 in no_sleep


def test_kalshi_retries_a_timeout_only_once(monkeypatch, no_sleep):
    from arena import kalshi
    get, calls = _answers(requests.Timeout("a"), requests.Timeout("b"), Resp(200))
    monkeypatch.setattr(kalshi, "safe_get", get)
    with pytest.raises(requests.Timeout):
        kalshi._get("/markets")
    assert len(calls) == 2


def test_kalshi_gives_up_after_three_server_errors(monkeypatch, no_sleep):
    from arena import kalshi
    get, calls = _answers(Resp(500), Resp(503), Resp(503))
    monkeypatch.setattr(kalshi, "safe_get", get)
    with pytest.raises(requests.HTTPError):
        kalshi._get("/markets")
    assert len(calls) == 3


def test_kalshi_does_not_retry_a_client_error(monkeypatch, no_sleep):
    from arena import kalshi
    get, calls = _answers(Resp(404), Resp(200))
    monkeypatch.setattr(kalshi, "safe_get", get)
    with pytest.raises(requests.HTTPError):
        kalshi._get("/historical/markets/QX/candlesticks")
    assert len(calls) == 1


def test_kalshi_no_retry_when_the_budget_is_low(monkeypatch, no_sleep):
    from arena import kalshi, tickctx
    get, calls = _answers(requests.Timeout("slow"), Resp(200))
    monkeypatch.setattr(kalshi, "safe_get", get)
    tickctx.start(10)
    try:
        with pytest.raises(requests.Timeout):
            kalshi._get("/markets")
    finally:
        tickctx.stop()
    assert len(calls) == 1 and not no_sleep


HDR = {"APCA-API-KEY-ID": "qx", "APCA-API-SECRET-KEY": "qx"}


@pytest.mark.parametrize("first", [Resp(503), Resp(429), requests.Timeout("slow"), requests.ConnectionError("reset")])
def test_alpaca_is_asked_again_once(monkeypatch, no_sleep, first):
    from arena import data
    get, calls = _answers(first, Resp(200, {"x": 1}))
    monkeypatch.setattr(data, "safe_get", get)
    assert data._alpaca_get("https://data.alpaca.markets/v2/stocks/snapshots", HDR, {}).json() == {"x": 1}
    assert len(calls) == 2 and no_sleep == [1]


def test_alpaca_second_failure_falls_back_to_yahoo(monkeypatch, no_sleep):
    from arena import data
    get, calls = _answers(requests.ConnectionError("a"), requests.ConnectionError("b"))
    monkeypatch.setattr(data, "safe_get", get)
    monkeypatch.setenv("ALPACA_API_KEY", "qx")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "qx")
    monkeypatch.setattr(data, "_yahoo_quotes", lambda syms: {s: 10.0 for s in syms})
    prices, src = data.live_quotes(["SPY"])
    assert prices == {"SPY": 10.0} and src == "yahoo (backup)" and len(calls) == 2


def test_alpaca_no_retry_on_a_client_error_or_low_budget(monkeypatch, no_sleep):
    from arena import data, tickctx
    get, calls = _answers(Resp(403), Resp(200))
    monkeypatch.setattr(data, "safe_get", get)
    with pytest.raises(requests.HTTPError):
        data._alpaca_get("https://data.alpaca.markets/v2/stocks/snapshots", HDR, {})
    assert len(calls) == 1
    get, calls = _answers(Resp(503), Resp(200))
    monkeypatch.setattr(data, "safe_get", get)
    tickctx.start(data.ALPACA_RETRY_RESERVE_S - 5)
    try:
        with pytest.raises(requests.HTTPError):
            data._alpaca_get("https://data.alpaca.markets/v2/stocks/snapshots", HDR, {})
    finally:
        tickctx.stop()
    assert len(calls) == 1 and not no_sleep


def test_tick_retries_its_pip_install_once():
    tick = _wf("tick.yml")["jobs"]["tick"]
    run = next(s["run"] for s in tick["steps"] if "pip install" in s.get("run", ""))
    assert run.count("pip install --require-hashes -r requirements.lock") == 2 and "sleep" in run


def test_yfinance_is_used_only_where_documented():
    """yfinance has its own HTTP stack, so it doesn't pass through safe_get's allowlist (SECURITY.md). It only
    reads Yahoo prices; keep it to the files that say so, so a new use gets a second look."""
    allowed = {"arena/data.py", "scripts/fetch_history.py", "scripts/fetch_insiders.py", "scripts/reset_rehearsal.py",
               "scripts/fetch_earnings.py"}   # L12 (Dec 28): Yahoo's public earnings calendar, a date per stock only
    found = set()
    for f in [*ROOT.glob("arena/*.py"), *ROOT.glob("scripts/*.py")]:
        if re.search(r"^\s*(import yfinance|from yfinance)", f.read_text(), re.M):
            found.add(str(f.relative_to(ROOT)))
    assert found <= allowed, found - allowed
