from arena import config, season
from arena.broker import Account
from arena.strategies import apply_exits, band_for, check_recipe, describe_recipe

R = {"type": "recipe", "holdings": {"AAPL": 0.5, "SPY": 0.3}, "rebalance": "monthly", "trailing_stop": 0.15}


def test_valid_recipe_and_readback():
    assert check_recipe(R, config.universe()) == []
    text = describe_recipe(R)
    assert "50% AAPL" in text and "20% cash" in text and "15%" in text
    assert "\u2014" not in text  # no em dashes in user-facing text


def test_recipe_rejects_bad_input():
    bad = {"type": "recipe", "holdings": {"NOPE": 0.7, "SPY": 0.5}, "rebalance": "hourly", "trailing_stop": 0}
    errs = check_recipe(bad, config.universe())
    assert len(errs) == 4


def test_rebalance_schedule():
    assert band_for(R, "2027-02-01", "2027-01-29") == 0.01   # new month
    assert band_for(R, "2027-02-02", "2027-02-01") == 1.0    # same month: hold
    assert band_for({**R, "rebalance": "never"}, "2027-02-01", "2027-01-29") == 1.0
    assert band_for({"rebalance_band": 0.07}, "2027-02-02", "2027-02-01") == 0.07  # bots unchanged


def test_stopped_holding_stays_out():
    a = Account(100000)
    a.s["stopped"]["AAPL"] = "2027-01-10"
    t = apply_exits(dict(R["holdings"]), a.s, R)
    assert "AAPL" not in t and "SPY" in t
    a.s["stopped"].clear()                      # cooldown over: still out
    assert "AAPL" not in apply_exits(dict(R["holdings"]), a.s, R)


def test_family_league_matches_season_1():
    fam, s1 = season.load("family-league"), season.load("season-1")
    assert (fam["start"], fam["end"], fam["starting_cash"]) == (s1["start"], s1["end"], s1["starting_cash"])
    assert any(c.get("benchmark") for c in fam["competitors"].values())
    bot_ids = set(s1["competitors"])
    for cid, c in fam["competitors"].items():
        if c.get("benchmark"):
            continue
        assert cid not in bot_ids and c.get("color_slot") is None  # family share the highlight scheme
        assert check_recipe(config.strategies()[c["strategy"]], config.universe()) == []
