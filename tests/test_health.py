"""Every tick writes one line to the run log, and the weekly health summary reads it."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def test_run_log_and_health_summary(tmp_path, monkeypatch):
    import dry_run
    monkeypatch.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 10, 5), datetime(2026, 12, 21, 10, 20), datetime(2026, 12, 22, 10, 5)])
    from arena import calendar as cal, health, store
    runs = store.read_runs(["2026-12"])
    assert len(runs) == 3 and runs[0]["trades"] > 0 and runs[0]["source"] == "dry-run"
    h = health.summary(days=7, now=datetime(2026, 12, 23, 9, 0, tzinfo=cal.ET))
    assert h["market_ticks"] == 3 and h["trades"] >= runs[0]["trades"]
    assert "2026-12-18" in h["missed_days"] and h["verdict"].startswith("Needs a look")


def test_ledger_replay_matches_and_catches_drift(tmp_path, monkeypatch):
    """Every account rebuilt from its trades ledger matches its state file; a tampered state is caught."""
    import json
    import dry_run
    monkeypatch.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
    dry_run.run(str(tmp_path), days=2)
    from arena import replay
    assert replay.check() == {}
    f = tmp_path / "seasons" / "rehearsal" / "state" / "steady.json"
    st = json.loads(f.read_text())
    st["cash"] += 500
    f.write_text(json.dumps(st))
    assert list(replay.check()) == ["rehearsal/steady"]
