"""Release check (after the Dec 23 outage): CI runs the candidate code on a copy of the real data branch before
`promote` moves live, and the tick and the check run the same update-and-guard script."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"
sys.path.insert(0, str(ROOT / "scripts"))

import release_check  # noqa: E402

AT = "2026-12-23T10:30"


def _tree(d: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in d.rglob("*") if p.is_file() and ".git" not in p.parts):
        h.update(str(f.relative_to(d)).encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


@pytest.fixture
def store(tmp_path, monkeypatch):
    """A dress-rehearsal store (two days of ticks) committed as a git repo, like a data-branch checkout."""
    import dry_run
    for k in ("PRIVATE_WORDS", "RIVALS_FETCH", "ALPACA_API_KEY", "ALPACA_SECRET_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
    d = tmp_path / "store"
    monkeypatch.setenv("STORE_DIR", str(d))   # dry_run sets it too; monkeypatch puts it back afterwards
    dry_run.run(str(d), days=2)
    git = ["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "data"], check=True)
    monkeypatch.setenv("ARENA_DRY_RUN_AT", AT)   # tick_update.sh runs the offline tick instead of arena.live
    return d


def test_passes_on_good_data_and_never_touches_the_store(store, tmp_path, capfd):
    before = _tree(store)
    keep = tmp_path / "work"
    keep.mkdir()
    assert release_check.check(str(store), keep=str(keep)) == 0
    assert "Release check passed" in capfd.readouterr().out
    assert _tree(store) == before                      # only the copy traded
    assert _tree(keep / "store") != before
    runs = release_check._run_lines(keep / "store")
    assert runs[-1]["t"].startswith(AT)


def test_guard_still_blocking_stops_the_release(store, monkeypatch, capfd):
    """The Dec 23 outage, in small: text the guard can't hide in the real data. The word is never printed."""
    word = "qxzorblatqx"
    (store / "notes").mkdir()
    (store / "notes" / f"{word}.json").write_text("{}")   # a path name can never be hidden
    monkeypatch.setenv("PRIVATE_WORDS", word)
    assert release_check.check(str(store)) == 1
    out = capfd.readouterr()
    assert "private-words guard still blocked" in out.out
    assert word not in out.out + out.err
    assert (store / "notes" / f"{word}.json").exists()   # the real store is untouched


def test_a_bot_crash_stops_the_release(store):
    f = store / "seasons" / "rehearsal" / "state" / "cautious.json"
    st = json.loads(f.read_text())
    st["lots"] = "broken"
    f.write_text(json.dumps(st))
    assert release_check.check(str(store)) == 1


def test_classify_outside_failures_only_warn():
    block, warn = release_check.classify([
        "Cautious skipped this update: ConnectionError: HTTPSConnectionPool(...)",
        "Moonshot skipped this update: ReadTimeout",
        "no quote for BTC-USD",
        "Alpaca prices failed, so this update used Yahoo's (about 15 minutes behind) as a backup",
    ])
    assert block == [] and len(warn) == 4


def test_classify_code_errors_block_unless_the_last_real_tick_had_them():
    w = ["Cautious skipped this update: KeyError: 'lots'", "the website kept its last version this update: "
         "the site build failed (TypeError)"]
    block, _ = release_check.classify(w)
    assert block == w
    block, warn = release_check.classify(w[:1], before=["Cautious skipped this update: KeyError: 'x'"])
    assert block == [] and "didn't cause it" in warn[0]
    block, _ = release_check.classify(w[:1], before=["Moonshot skipped this update: KeyError"])
    assert block == w[:1]                               # another bot's old error doesn't excuse this one


def test_only_new_book_mismatches_block():
    before = {"rehearsal/a": ["cash: state 1.00, ledger 2.00"]}
    assert release_check.new_mismatches(before, dict(before)) == {}
    after = {**before, "rehearsal/b": ["SPY: state holds 1, ledger adds up to 0"]}
    assert list(release_check.new_mismatches(before, after)) == ["rehearsal/b"]


def test_private_season_details_stay_out_of_the_log():
    lines = release_check._describe({"league/p01": ["QQQ: state holds 3", "cash: state 5"],
                                     "rehearsal/a": ["cash: state 1"]}, public={"rehearsal"})
    assert lines == ["league/p01: 2 problem(s)", "rehearsal/a: cash: state 1"]


def _jobs(wf):
    return yaml.safe_load((WF / wf).read_text())["jobs"]


def test_promote_needs_the_live_data_check():
    jobs = _jobs("ci.yml")
    needs = jobs["promote"]["needs"]
    assert "live-data-check" in needs and "test" in needs


def test_live_data_check_is_read_only_and_main_only():
    job = _jobs("ci.yml")["live-data-check"]
    assert job["permissions"] == {"contents": "read"}
    assert job["if"] == "github.event_name == 'push' && github.ref == 'refs/heads/main'"
    text = json.dumps(job)
    assert "git push" not in text and "git commit" not in text and "upload" not in text
    for s in job["steps"]:
        if s.get("uses", "").startswith("actions/checkout@"):
            assert s["with"]["persist-credentials"] is False
    run = [s for s in job["steps"] if "release_check.py" in s.get("run", "")]
    assert run and run[0]["run"].strip() == "python scripts/release_check.py store"
    assert "ARENA_DRY_RUN_AT" not in (WF / "ci.yml").read_text() + (WF / "tick.yml").read_text()


def test_check_gets_the_secrets_the_tick_gets():
    """Same env shape: whatever the tick's update-and-guard step is given, the check is given too."""
    tick = next(s for s in _jobs("tick.yml")["tick"]["steps"] if s.get("name") == "Tick and private-words guard")
    check = next(s for s in _jobs("ci.yml")["live-data-check"]["steps"] if "release_check.py" in s.get("run", ""))
    assert "scripts/tick_update.sh store" in tick["run"]
    assert {k: v for k, v in tick["env"].items() if k != "STORE_DIR"} == check["env"]


def test_check_sets_up_like_the_tick():
    names = lambda job: [s.get("name") or s.get("uses", "").split("@")[0] for s in job["steps"]]
    tick, check = names(_jobs("tick.yml")["tick"]), names(_jobs("ci.yml")["live-data-check"])
    for step in ("Whale bot data", "Price panel cache", "actions/setup-python"):
        assert step in tick and step in check
    assert "overlay_content.sh" in json.dumps(_jobs("ci.yml")["live-data-check"])
