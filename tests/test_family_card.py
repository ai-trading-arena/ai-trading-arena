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


def test_halfway_card(tmp_path, monkeypatch):
    """On the Saturday closest to the season's midpoint (Feb 20 for Season 1) the card is a "Halfway there" recap."""
    import dry_run
    import family_card
    from arena import calendar as cal, site
    monkeypatch.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
    dry_run.run(str(tmp_path), times=[datetime(2027, 1, 4, 10, 5), datetime(2027, 1, 5, 10, 5)])

    class Feb20(datetime):
        @classmethod
        def now(cls, tz=None):
            t = datetime(2027, 2, 20, 9, 0, tzinfo=cal.ET)
            return t if tz is None else t.astimezone(tz)
    monkeypatch.setattr(site, "datetime", Feb20)
    site.build(None)
    sm = json.loads((tmp_path / "site" / "summary.json").read_text())
    off = next(s for s in sm["seasons"] if s["mode"] == "official")
    assert off["status"] == "live" and off["award_race"]
    assert str(family_card.halfway_saturday(off)) == "2027-02-20"
    sat = datetime(2027, 2, 20, 15, 0, tzinfo=family_card.timezone.utc)
    page, caption, _ = family_card.build(sm, tmp_path / "site", "example.org", now=sat)
    assert "Halfway there" in page and caption.startswith("Halfway there")
    for part in ("Biggest mover since Jan 4", "Distance to each goal", "Award race: leading right now", "The League", "Test Pilot"):
        assert part in page, part
    assert "null" not in page and "None" not in page and "NaN" not in page
    # The weeks either side get the usual weekly card.
    page, _, _ = family_card.build(sm, tmp_path / "site", "example.org", now=datetime(2027, 2, 13, 15, 0, tzinfo=family_card.timezone.utc))
    assert "Halfway there" not in page and "Week 6 in the Arena" in page
    if __import__("os").environ.get("CHROMIUM_PATH"):   # local look at the picture
        out = tmp_path / "card"
        out.mkdir()
        (out / "latest.html").write_text(family_card.build(sm, tmp_path / "site", "example.org", now=sat)[0])
        family_card.render(out / "latest.html", out / "latest.png")
        __import__("shutil").copy(out / "latest.png", Path(__import__("os").environ.get("CARD_OUT", str(out))) / "halfway.png")
