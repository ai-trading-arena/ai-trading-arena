"""The weekly family card builds during Season 1 and names the bot and the League player of the week."""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def test_card_week_winners(tmp_path, monkeypatch):
    import dry_run
    import family_card
    monkeypatch.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
    dry_run.run(str(tmp_path), times=[datetime(2027, 1, 4, 10, 5)])
    sm = json.loads((tmp_path / "site" / "summary.json").read_text())
    off = next(s for s in sm["seasons"] if s["mode"] == "official")
    sm["weeks"] = {off["id"]: [{"week": "2027-01-04", "winner": "steady", "changes": {"steady": 0.021}}],
                   "family-league": [{"week": "2027-01-04", "winner": "p01", "changes": {"p01": 0.012}}]}
    from datetime import date, timedelta
    sm["events"] = [{"date": (date.today() + timedelta(days=2)).isoformat(), "kind": "fed", "label": "Fed rate decision"}]
    page, caption, _ = family_card.build(sm, tmp_path / "site", "example.org")
    assert "Coming up</b><p>Fed rate decision on" in page
    assert "Bot of the week: Steady +2.1%" in page and "Player of the week: Test Pilot +1.2%" in page
    assert "null" not in page and "None" not in page
