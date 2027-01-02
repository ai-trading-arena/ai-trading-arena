"""The weekly family card builds during Season 1 and names the bot and the League player of the week."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import dry_run  # noqa: E402


def test_card_week_winners(tmp_path, monkeypatch):
    import dry_run
    import family_card
    dry_run.use_sample_league(monkeypatch)
    dry_run.run(str(tmp_path), times=[datetime(2027, 1, 4, 10, 5)])
    sm = json.loads((tmp_path / "site" / "summary.json").read_text())
    off = next(s for s in sm["seasons"] if s["mode"] == "official")
    sm["weeks"] = {off["id"]: [{"week": "2027-01-04", "winner": "steady", "changes": {"steady": 0.021}}],
                   "family-league": [{"week": "2027-01-04", "winner": "p01", "changes": {"p01": 0.012}}]}
    from datetime import date, timedelta
    sm["events"] = [{"date": (date.today() + timedelta(days=2)).isoformat(), "kind": "fed", "label": "Fed rate decision"}]
    page, caption, _ = family_card.build(sm, tmp_path / "site", "example.org")
    assert "Coming up</b><p>Fed rate decision on" in page
    assert "Bot of the week: Tempo +2.1%" in page and "Player of the week: Test Pilot +1.2%" in page
    assert "null" not in page and "None" not in page


def test_halfway_card(tmp_path, monkeypatch):
    """On the Saturday closest to the season's midpoint (Feb 20 for Season 1) the card is a "Halfway there" recap."""
    import dry_run
    import family_card
    from arena import calendar as cal, site
    dry_run.use_sample_league(monkeypatch)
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


def test_card_lanes_use_the_sites_shared_scale():
    """Review L7 (Dec 23): the card draws lanes like the site's old race did: one shared
    scale, each lane as long as its goal, so a bot near a small goal is not drawn as far along as one near a big goal."""
    import family_card
    cs = [{"id": "qxbig", "goal": 250_000, "after_tax": 125_000}, {"id": "qxsmall", "goal": 110_000, "after_tax": 105_000},
          {"id": "qxbench", "after_tax": 102_000}]
    g = family_card.lanes(cs, 100_000)
    assert g["qxbig"][0] == 100.0 and g["qxsmall"][0] < 60          # the small goal gets a short lane
    big_at = g["qxbig"][0] * g["qxbig"][1] / 100
    small_at = g["qxsmall"][0] * g["qxsmall"][1] / 100
    assert round(big_at, 1) == round(25 + 75 * (25_000 / 150_000) ** 0.5, 1)
    assert round(small_at, 1) == round(25 + 75 * (5_000 / 150_000) ** 0.5, 1) and small_at < big_at
    for ln, fill, sl in g.values():
        assert 0 < ln <= 100 and 0 <= fill <= 100 and round(sl * ln / 100, 6) == 25      # start line at 25% of the longest lane
    # The no-goal benchmark's lane is as long as the race so far (the leader + 4, at least the $150K mark).
    assert abs(g["qxbench"][0] - max(family_card.lane_pos(150_000, 100_000, 250_000), big_at + 4)) < 1e-9
    # A bot that hasn't started yet still sets the scale, as on the site.
    assert family_card.lanes(cs[1:], 100_000, [250_000, 110_000])["qxsmall"] == g["qxsmall"]


def test_bot_change_logs_live_in_their_own_file_and_reach_the_work_card(tmp_path, monkeypatch):
    """Dec 29: the change logs (14 KB) left summary.json for bot_changes.json; the monthly card still counts them."""
    import dry_run
    import family_card
    dry_run.use_sample_league(monkeypatch)
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 10, 5)])
    site_dir = tmp_path / "site"
    sm = json.loads((site_dir / "summary.json").read_text())
    logs = json.loads((site_dir / "bot_changes.json").read_text())
    assert set(logs) == set(sm["bots"]) and all("changes" not in b for b in sm["bots"].values())
    assert any(logs.values())
    seen = {}
    monkeypatch.setattr(family_card, "build_work", lambda summary, url: seen.update(summary) or ("<p>x</p>", "x", "2027-01-02"))
    monkeypatch.setattr("sys.argv", ["family_card.py", "--work", "--html-only"])
    family_card.main(str(site_dir), str(tmp_path / "out"))
    assert {cid: b["changes"] for cid, b in seen["bots"].items()} == logs


def test_work_card_names_every_bot_new_bots_and_who_joins_next():
    """Jan 2: the monthly work card is a place bots appear (docs/MAP.md). Every bot in the race gets a row; the
    change line names the month's new bots and new engines by their current names; a practice month's card says
    which bots join the real race. Artificial names only."""
    import family_card
    now = datetime.now(timezone.utc)
    last_month = (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m-15")

    def bot(i, name, v, **k):
        return {"id": i, "name": name, "started": True, "after_tax": v, "return_pct": v / 100000 - 1, "goal": None, **k}
    practice = [bot("qa", "Qx Alpha", 101000), bot("qb", "Qx Beta", 99000), bot("sp", "S&P 500 (buy & hold)", 99500, benchmark=True)]
    season1 = [{**c, "started": False} for c in practice] + [{"id": "qn", "name": "Qx Newcomer", "started": False}]
    summary = {"seasons": [{"id": "rehearsal", "mode": "rehearsal", "starting_cash": 100000, "competitors": practice},
                           {"id": "season-1", "mode": "official", "name": "Season 1", "start": "2027-01-04T09:30:00-05:00",
                            "starting_cash": 100000, "competitors": season1}],
               "bots": {"qa": {"changes": [{"date": last_month, "what": "New bot: Qx Alpha trades quietly."}]},
                        "qb": {"changes": [{"date": last_month, "what": "New engine: swing trading."},
                                           {"date": last_month, "what": "Tested three things. Kept its rules."}]}}}
    page, caption, _ = family_card.build_work(summary, "example.test")
    for name in ("Qx Alpha", "Qx Beta", "S&amp;P 500"):
        assert name in page, name
    assert "3 changes" in page and "New bot: Qx Alpha." in page and "New engine for Qx Beta." in page
    assert "What's next" in page and "Qx Newcomer joining" in page


def test_card_fonts_always_fall_back_to_a_plain_family():
    """Jan 2: GitHub's machines have neither Inter nor JetBrains Mono, and a font rule naming only those fell back to
    the browser's serif default, so the published cards' titles and numbers came out in Times."""
    import re
    import family_card
    rules = re.findall(r"font(?:-family)?:[^;}]*", family_card.CSS)
    assert rules
    for r in rules:
        if "Inter" in r or "Mono" in r:
            assert re.search(r"\b(sans-serif|monospace)\b", r), r
