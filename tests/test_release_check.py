"""Release check (after the Dec 23 outage): CI runs the candidate code on a copy of the real data branch before
`promote` moves live, and the tick and the check run the same update-and-guard script."""
import hashlib
import json
import shutil
import subprocess
from datetime import date, datetime
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"
import dry_run  # noqa: E402

import release_check  # noqa: E402

# One xdist worker runs this module, so the shared store below is built once (see conftest.py).
pytestmark = pytest.mark.xdist_group("release_check")

AT = "2026-12-23T10:30"
NIGHT = "2026-12-23T21:00"   # when most pushes land: the real-time pass sees only the off-hours path


def _et(iso: str) -> datetime:
    from arena import calendar as cal
    return datetime.fromisoformat(iso).replace(tzinfo=cal.ET)


NOW = _et(AT)


def _tree(d: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in d.rglob("*") if p.is_file() and ".git" not in p.parts):
        h.update(str(f.relative_to(d)).encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


_SECRETS = ("PRIVATE_WORDS", "RIVALS_FETCH", "ALPACA_API_KEY", "ALPACA_SECRET_KEY")


@pytest.fixture(scope="module")
def _built_store(tmp_path_factory):
    """A dress-rehearsal store (two days of ticks) committed as a git repo, like a data-branch checkout. Built once
    per module (about 4 s each, performance scan P3, Dec 24); every test gets its own copy from `store`."""
    import dry_run
    d = tmp_path_factory.mktemp("release-check") / "store"
    with pytest.MonkeyPatch.context() as mp:   # dry_run sets STORE_DIR itself: put the environment back afterwards
        for k in _SECRETS:
            mp.delenv(k, raising=False)
        dry_run.use_sample_league(mp)
        mp.setenv("STORE_DIR", str(d))
        dry_run.run(str(d), days=2)
    git = ["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "data"], check=True)
    return d


@pytest.fixture
def store(_built_store, tmp_path, monkeypatch):
    """This test's own copy of the module's store (git history included), so tests stay independent."""
    import dry_run
    for k in _SECRETS:
        monkeypatch.delenv(k, raising=False)
    dry_run.use_sample_league(monkeypatch)
    d = tmp_path / "store"
    shutil.copytree(_built_store, d, symlinks=True)
    monkeypatch.setenv("STORE_DIR", str(d))
    monkeypatch.setenv("ARENA_DRY_RUN_AT", AT)   # tick_update.sh runs the offline tick instead of arena.live
    return d


def test_passes_on_good_data_and_never_touches_the_store(store, tmp_path, capfd):
    before = _tree(store)
    keep = tmp_path / "work"
    keep.mkdir()
    assert release_check.check(str(store), keep=str(keep), now=NOW) == 0
    assert "Release check passed" in capfd.readouterr().out
    assert _tree(store) == before                      # only the copies traded
    assert _tree(keep / "store") != before
    runs = release_check._run_lines(keep / "store")
    assert runs[-1]["t"].startswith(AT)


def test_market_passes_run_the_next_mornings_decision_and_scan(store, tmp_path, capfd):
    """Passes 2 and 3, on fresh copies: the next trading day's 9:46 (every bot decides, Moonshot sees listed
    options, the League recipe trades) and 10:05 (Crystal Ball scans), offline, and they pass."""
    keep = tmp_path / "work"
    keep.mkdir()
    assert release_check.check(str(store), keep=str(keep), now=_et(NIGHT)) == 0
    out = capfd.readouterr().out
    assert "2026-12-24T09:46" in out and "2026-12-24T10:05" in out and "::error::" not in out
    for name, at in (("store-0946", "2026-12-24T09:46"), ("store-1005", "2026-12-24T10:05")):
        copy = keep / name
        row = release_check._run_lines(copy)[-1]
        assert row["t"].startswith(at) and row["session"] == "regular"   # a quiet morning may trade nothing (Dec 28)
        assert row["options"]["rehearsal/moonshot"]["listed"] > 0          # the made-up chain, not Alpaca's
        moon = json.loads((copy / "seasons" / "rehearsal" / "state" / "moonshot.json").read_text())
        assert set(moon.get("option_prices", {}).values()) <= {"market", "last quote"}   # real quotes only, never the model
        for sid in ("rehearsal", "family-practice"):
            for f in (copy / "seasons" / sid / "state").glob("*.json"):
                if f.stem != "crystal":
                    assert json.loads(f.read_text())["last_decision"] == "2026-12-24", f"{sid}/{f.stem}"
        scan = json.loads((copy / "seasons" / "rehearsal" / "state" / "crystal.json").read_text()).get("scan") or {}
        assert (scan.get("time", "").startswith(at)) == (name == "store-1005")   # the scan starts at 10
        assert (copy / "site" / "summary.json").exists()
    assert release_check._run_lines(keep / "store")[-1]["t"].startswith(AT)   # pass 1 kept its own copy


def _crash_at_the_decision(tmp_path, monkeypatch, bot="cautious"):
    """Break one bot's 9:46 decision in the update's own process (tick_update.sh starts a new Python): a
    sitecustomize on PYTHONPATH wraps arena.live.plan_for_today, as a bad commit to it would."""
    d = tmp_path / "inject"
    d.mkdir()
    (d / "sitecustomize.py").write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "from arena import live\n"
        "_real = live.plan_for_today\n"
        "def plan_for_today(t, s, cid, comp, *a, **k):\n"
        f"    if cid == {bot!r} and t.regular and t.now.time() >= live.DECISION_TIME:\n"
        "        raise KeyError('qxbroken')\n"
        "    return _real(t, s, cid, comp, *a, **k)\n"
        "live.plan_for_today = plan_for_today\n")
    monkeypatch.setenv("PYTHONPATH", str(d))


def test_a_bot_crashing_at_its_946_decision_blocks_the_release(store, tmp_path, monkeypatch, capfd):
    """The arch review's test (Dec 24, P0 item 5): a commit that breaks only the daily decision. At night the
    real-time pass never reaches it, so only the market-hours passes can catch it."""
    _crash_at_the_decision(tmp_path, monkeypatch)
    monkeypatch.setenv("ARENA_DRY_RUN_AT", NIGHT)
    assert release_check.check(str(store), now=_et(NIGHT), market=False) == 0   # the old check: passes
    capfd.readouterr()
    assert release_check.check(str(store), now=_et(NIGHT)) == 1
    out = capfd.readouterr().out
    errors = [x for x in out.splitlines() if x.startswith("::error::")]
    assert errors and all("(offline)" in x for x in errors)
    assert any("9:46 ET decision" in x and "Cautious skipped this update: KeyError" in x for x in errors)
    assert "Release check FAILED" in out


def test_same_result_at_night_and_during_the_day(store, monkeypatch, capfd):
    """The check tests the same next morning whether CI runs at 9 PM or 11 AM: the clock only picks the day."""
    def passes(now):
        monkeypatch.setenv("ARENA_DRY_RUN_AT", now)   # the real-time pass runs at the wall-clock time
        code = release_check.check(str(store), now=_et(now))
        lines = [x for x in capfd.readouterr().out.splitlines() if x.startswith("Release check")]
        return code, [x for x in lines if "offline update at" in x]
    night, day = passes(NIGHT), passes("2026-12-23T11:00")
    assert night == day and night[0] == 0
    assert [x.split(" at ")[1].split(" ")[0] for x in night[1]] == ["2026-12-24T09:46", "2026-12-24T10:05"]
    assert release_check.next_trading_day(_et("2026-12-23T09:00")) == date(2026, 12, 24)   # before today's 9:46
    assert release_check.next_trading_day(_et("2026-12-24T23:59")) == date(2026, 12, 28)   # Christmas, weekend
    assert release_check.next_trading_day(_et("2026-12-31T12:00")) == date(2027, 1, 4)     # New Year's Day


def test_market_passes_call_no_outside_service_but_keep_the_league_and_guard(store, monkeypatch):
    seen = []
    monkeypatch.setattr(release_check, "_one_pass", lambda src, copy, label, env, *a: seen.append(env) or ([], []))
    for k in ("RIVALS_FETCH", "ALPACA_API_KEY", "ALPACA_SECRET_KEY", "PRIVATE_WORDS"):
        monkeypatch.setenv(k, "x")
    assert release_check.check(str(store), now=NOW) == 0
    assert seen[0] is None                                   # pass 1: exactly the tick's environment
    for env in seen[1:]:
        assert not set(release_check.OFFLINE_DROP) & set(env)
        assert env["PRIVATE_WORDS"] == "x" and env["ARENA_ROSTER_FILE"] and env["ARENA_DRY_RUN_AT"]
    assert len(seen) == 3


def test_guard_still_blocking_stops_the_release(store, monkeypatch, capfd):
    """The Dec 23 outage, in small: text the guard can't hide in the real data. The word is never printed."""
    word = "qxzorblatqx"
    (store / "notes").mkdir()
    (store / "notes" / f"{word}.json").write_text("{}")   # a path name can never be hidden
    monkeypatch.setenv("PRIVATE_WORDS", word)
    assert release_check.check(str(store), now=NOW) == 1
    out = capfd.readouterr()
    assert "private-words guard still blocked" in out.out
    assert word not in out.out + out.err
    assert (store / "notes" / f"{word}.json").exists()   # the real store is untouched


def test_a_bot_crash_stops_the_release(store):
    f = store / "seasons" / "rehearsal" / "state" / "cautious.json"
    st = json.loads(f.read_text())
    st["lots"] = "broken"
    f.write_text(json.dumps(st))
    assert release_check.check(str(store), now=NOW) == 1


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


def test_a_fresh_account_must_trade_at_the_946_pass(store, tmp_path, capfd):
    """Backlog (Dec 29): the morning pass can be quiet on the sample data, so also prove the order path end to end:
    start Cautious from scratch (no state, no ledger) and the 9:46 pass must buy for it."""
    import shutil as sh
    (store / "seasons" / "rehearsal" / "state" / "cautious.json").unlink()
    sh.rmtree(store / "seasons" / "rehearsal" / "ledger" / "cautious", ignore_errors=True)
    git = ["git", "-C", str(store), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "fresh Cautious"], check=True)
    keep = tmp_path / "work"
    keep.mkdir()
    assert release_check.check(str(store), keep=str(keep), now=_et(NIGHT)) == 0
    copy = keep / "store-0946"
    assert release_check._run_lines(copy)[-1]["trades"] > 0
    led = copy / "seasons" / "rehearsal" / "ledger" / "cautious" / "trades.jsonl"
    rows = [json.loads(x) for x in led.read_text().splitlines() if x.strip()]
    assert rows and all(r["time"].startswith("2026-12-24T09:4") for r in rows) and {r["side"] for r in rows} == {"BUY"}
