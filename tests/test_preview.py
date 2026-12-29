"""Season 1 preview (P-20261225-2): each bot's goal, its chance from past markets, a typical and a bad season and one
sentence on its personality, built from the nightly's backtest files (arena/site.py, site/preview.json), shown on the
#preview screen and, the weekend before the opening bell, in a box on the family card. Hermetic: fixture files only."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from arena import config, site

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

S1 = {"id": "season-1", "name": "Season 1", "start": "2027-01-04T09:30:00-05:00", "starting_cash": 100_000, "competitors": {
    "moonshot": {"name": "Moonshot", "goal": 1_000_000, "strategy": "moonshot"},
    "aggressive": {"name": "Aggressive", "goal": 250_000, "strategy": "aggressive"},
    "steady": {"name": "Steady", "goal": 125_000, "strategy": "steady"},
    "cautious": {"name": "Cautious", "goal": 110_000, "strategy": "cautious"},
    "whale": {"name": "Whale Watcher", "goal": None, "strategy": "whale"},
    "crystal": {"name": "Crystal Ball", "goal": 500_000, "strategy": "crystal"},
    "claude": {"name": "Claude's Pick", "goal": None, "strategy": "claude"},
    "research": {"name": "In Research", "goal": 200_000, "strategy": "x", "pending": "research"},
    "sp500": {"name": "S&P 500 (buy & hold)", "goal": None, "strategy": "sp500", "benchmark": True}}}


def _win(n, at, start="2015-01-0{}"):
    return [{"start": start.format(i % 9 + 1) + f"-{i}", "after_tax": at(i)} for i in range(n)]


def _stats(n, hit, median, p10, profit=0.6, wins=None):
    return {"n": n, "hit_goal": hit, "profit": profit, "median": median, "p10": p10, "p90": median * 1.1,
            "windows": wins or _win(n, lambda i: median)}


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    (tmp_path / "backtest").mkdir()
    return tmp_path / "backtest"


def write_files(bt, odds=True, odds_season="season-1"):
    ports = {
        "moonshot": {"name": "Moonshot", "goal": 1_000_000, "windows_all": _stats(200, 0.03, 29_000, -500)},
        "aggressive": {"name": "Aggressive", "goal": 250_000, "windows_all": _stats(200, 0.0, 105_800, 86_000)},
        "steady": {"name": "Steady", "goal": 125_000, "windows_all": _stats(200, 0.09, 103_300, 86_300)},
        "cautious": {"name": "Cautious", "goal": 110_000, "windows_all": _stats(200, 0.12, 102_500, 91_900)},
        # Whale ends ahead of the S&P 500 in 50 of its 200 stretches.
        "whale": {"name": "Whale Watcher", "goal": None, "windows_all": _stats(200, None, 100_800, 90_300,
                                                                                 wins=_win(200, lambda i: 105_000 if i < 50 else 100_000))},
        "crystal": {"name": "Crystal Ball", "goal": 500_000, "windows_all": _stats(6, 0.0, 125_600, 121_300,
                                                                                    wins=[{"start": "2026-08-15", "after_tax": 125_000}] * 6)},
        "sp500": {"name": "S&P 500 (buy & hold)", "goal": None, "windows_all": _stats(200, None, 103_100, 95_400, profit=0.75,
                                                                                         wins=_win(200, lambda i: 103_000))},
    }
    (bt / "results.json").write_text(json.dumps({"generated": "2026-12-25T02:10:29Z", "window_days": 63, "data_end": "2026-12-24",
                                                 "portfolios": ports}))
    if odds:
        (bt / "odds.json").write_text(json.dumps({"generated": "2026-12-25T02:11:45Z", "season": odds_season, "bots": {
            "moonshot": {"p": 0.0367, "need": 9.0, "value": 100000, "n": 599},
            "steady": {"p": 0.0785, "need": 0.25, "value": 100000, "n": 599},
            "cautious": {"p": 0.1235, "need": 0.1, "value": 100000, "n": 599},
            "aggressive": {"p": 0.0, "need": 1.5, "value": 100000, "n": 599}}}))


def test_preview_from_the_nightly_files(data):
    write_files(data)
    pv = site.preview(S1)
    by = {b["id"]: b for b in pv["bots"]}
    assert "research" not in by                                    # bots still in research aren't in the preview
    assert [b["id"] for b in pv["bots"]] == ["cautious", "steady", "moonshot", "aggressive", "crystal", "whale", "claude", "sp500"]
    # Goal odds from the start come from odds.json (stops checked against the day's low, as live).
    assert by["cautious"]["p"] == 0.1235 and by["cautious"]["source"] == "odds"
    assert by["cautious"]["chance_text"] == "Reached its goal in 74 of 599 past 3-month stretches, about 1 in 8."
    assert "about 1 in 27" in by["moonshot"]["chance_text"]
    assert by["aggressive"]["chance_text"].startswith("Never reached its goal in past markets")
    # Crystal Ball has no goal odds: its own short backtest, said plainly.
    assert by["crystal"]["source"] == "backtest" and by["crystal"]["short_test"]
    assert "short test" in by["crystal"]["chance_text"] and "rough guess" in by["crystal"]["note"] and "August 2026" in by["crystal"]["note"]
    assert by["whale"]["chance_text"] == ("Beat the S&P 500 in 50 of 200 past 3-month stretches, about 1 in 4. "
                                         "Its typical season trails the S&P 500's.")
    assert "no backtest" in by["claude"]["chance_text"] and "typical_text" not in by["claude"]
    assert by["sp500"]["name"] == "S&P 500" and "Made money in 150 of 200" in by["sp500"]["chance_text"]
    # A typical and a bad season in dollars, never below zero.
    assert by["cautious"]["typical_text"] == "Typical season: ends near $102,500 (up $2,500)."
    assert by["moonshot"]["bad_text"] == "Bad season (1 in 10 did worse): $0 (down $100,000)."
    assert by["steady"]["goal_text"] == "Goal: $125,000 by the last day, from $100,000."
    assert by["moonshot"]["personality"].startswith("Puts a big slice") and by["claude"]["personality"].count(".") >= 2
    assert pv["note"] == "Past markets aren't a promise; this is a game with pretend money."
    assert pv["card"] == {"likely": ["cautious", "steady", "moonshot"], "long_shot": "crystal"}
    assert pv["stretches"] == 200 and pv["data_end"] == "2026-12-24"
    text = json.dumps(pv, ensure_ascii=False)
    assert "\u2014" not in text and "guarantee" not in text.lower()


def test_old_odds_fall_back_to_the_backtest(data):
    """odds.json for another season (or once the season is under way, from today's value) isn't the chance from the start."""
    write_files(data, odds_season="season-0")
    by = {b["id"]: b for b in site.preview(S1)["bots"]}
    assert by["cautious"]["p"] == 0.12 and by["cautious"]["source"] == "backtest"
    assert "24 of 200" in by["cautious"]["chance_text"]


def test_missing_files_still_give_goals_and_personalities(data):
    pv = site.preview(S1)
    assert len(pv["bots"]) == 8 and pv["generated"] is None and pv["stretches"] == 0
    for b in pv["bots"]:
        assert b["personality"] and b["goal_text"] and "median" not in b
        assert b["chance_text"] in ("The nightly backtest isn't ready yet.",
                                    "Past markets can't say: Claude picks by judgment every night, so there is no backtest.")
    assert pv["card"] == {"likely": [], "long_shot": None}


def test_unreadable_files_never_break_the_build(data):
    (data / "results.json").write_text("{not json")
    (data / "odds.json").write_text(json.dumps({"bots": "nope"}))
    assert all("median" not in b for b in site.preview(S1)["bots"])
    (data / "results.json").write_text(json.dumps({"portfolios": {"steady": {"windows_all": {"n": 5, "median": "x"}}}}))
    by = {b["id"]: b for b in site.preview(S1)["bots"]}
    assert "typical_text" not in by["steady"]


def test_family_card_box_on_the_weekend_before_the_opening_bell(data, tmp_path):
    import family_card
    write_files(data)
    site_dir = tmp_path / "site"
    site_dir.mkdir()
    (site_dir / "preview.json").write_text(json.dumps(site.preview(S1)))
    box, short = family_card.preview_box(site_dir, {})
    assert "Cautious about 1 in 8" in box and "Long shot" in box and "Crystal Ball ($500,000), never in its short test" in box
    assert "aren&#x27;t a promise" in box and short["moonshot"].startswith("Puts a big slice")
    off = {"id": "season-1", "mode": "official", "name": "Season 1", "start": "2027-01-04T09:30:00-05:00",
           "end": "2027-04-02T16:00:00-04:00", "competitors": [{"id": k, "name": v["name"], "goal": v["goal"]}
                                                                 for k, v in S1["competitors"].items() if not v.get("pending")]}
    sm = {"seasons": [off], "personalities": json.loads((ROOT / "config" / "personalities.json").read_text())}
    jan2 = family_card.build(sm, site_dir, "x", now=datetime(2027, 1, 2, 14, 41, tzinfo=timezone.utc))[0]
    dec26 = family_card.build(sm, site_dir, "x", now=datetime(2026, 12, 26, 14, 41, tzinfo=timezone.utc))[0]
    # Every bot is one line (cup badge, goal, tagline) since Dec 28, so the long bios never show on the card.
    assert "Season 1 preview" in jan2 and "banks it once there" not in jan2 and "Swings for the fences" in jan2
    assert "Season 1 preview" not in dec26 and "banks it once there" not in dec26 and "Swings for the fences" in dec26
    (site_dir / "preview.json").unlink()   # no preview file: the card is as before
    assert family_card.preview_box(site_dir, {}) == ("", {})
    assert "Season 1 preview" not in family_card.build(sm, site_dir, "x", now=datetime(2027, 1, 2, 14, 41, tzinfo=timezone.utc))[0]
