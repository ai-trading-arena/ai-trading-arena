"""Every bot trades through a full live tick without network or errors (the dress rehearsal, on every change)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def test_dress_rehearsal_every_bot_trades(tmp_path, monkeypatch):
    import dry_run
    monkeypatch.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
    reports = dry_run.run(str(tmp_path), days=2)
    for r in reports:
        assert not [w for w in r["warnings"] if "stale" not in w], r["warnings"]
    from arena import season
    for sid in ("rehearsal", "family-practice"):
        for cid in season.competitors(season.load(sid)):
            st = json.loads((tmp_path / "seasons" / sid / "state" / f"{cid}.json").read_text())
            assert st["trades"], f"{sid}/{cid} never traded"
    crystal = json.loads((tmp_path / "seasons" / "rehearsal" / "state" / "crystal.json").read_text())
    assert [t["reason"] for t in crystal["trades"]][:2] == ["bold play", "settled: won"]
    assert not any("arrested" in t.get("title", "") for t in crystal["trades"])     # crime market skipped (owner rule)
    summary = json.loads((tmp_path / "site" / "summary.json").read_text())
    assert summary["seasons"] and summary["market"] and summary["bots"]
