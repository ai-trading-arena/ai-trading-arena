import json
from datetime import datetime, timedelta, timezone

import pytest

from arena import predict, safety

import dry_run  # noqa: E402

NOW = datetime(2027, 1, 5, 15, 0, tzinfo=timezone.utc)


def mk(ticker, bid, ask, cat="Climate and Weather", title="Will Chicago's high be above 40F?", vol=50_000, hours=30):
    return {"ticker": ticker, "title": title, "subtitle": "", "category": cat, "yes_bid": bid, "yes_ask": ask,
            "volume_24h": vol, "close_time": "x", "close_dt": NOW + timedelta(hours=hours)}


def test_kalshi_fee_rounds_up_to_the_cent():
    assert predict.fee(100, 0.5) == 1.75
    assert predict.fee(1, 0.5) == 0.02


def test_kid_friendly_filter():
    # Owner, Dec 21: every topic is allowed, but never violence, crime or death.
    r = predict.rules()
    assert predict.kid_friendly(mk("A", .4, .45), r)
    assert predict.kid_friendly(mk("B", .4, .45, cat="Sports", title="Will the home team win?"), r)
    assert predict.kid_friendly(mk("C", .4, .45, cat="Politics", title="Will the Senate pass the budget?"), r)
    assert predict.kid_friendly(mk("E", .4, .45, title="Will it be warm in Miami? Heat warning?"), r)
    assert not predict.kid_friendly(mk("F", .4, .45, cat="World", title="Will the trade wars end?"), r)
    assert not predict.kid_friendly(mk("G", .4, .45, cat="World", title="Will anyone be arrested at the parade?"), r)
    assert not predict.kid_friendly(mk("H", .4, .45, cat="World", title="How many people killed in the storm?"), r)


def test_buy_settle_and_after_tax():
    a = predict.EventAccount(100_000)
    tr = a.buy(mk("A", .48, .50), "yes", 10_000, "2027-01-05T10:00", slip=0.01)
    assert tr["qty"] == 19607 and a.cash < 90_000
    a.settle("A:yes", True, "2027-01-06T10:00")
    assert a.cash > 109_000 and not a.s["positions"]
    at, tax = a.after_tax()
    assert tax["total"] > 0 and at < a.equity()
    b = predict.EventAccount(1_000)
    b.buy(mk("B", .48, .50), "yes", 1_000, "t")
    b.settle("B:yes", False, "t2")
    assert b.s["busted"] or b.equity() < 30


def test_bold_play_sizes_toward_goal_and_respects_liquidity():
    a = predict.EventAccount(100_000)
    markets = [mk("A", .47, .49, vol=1_000_000), mk("B", .50, .52, vol=20_000), mk("C", .10, .12),   # C: not a coin flip
               mk("D", .45, .47, cat="World", title="Will the suspect be indicted?", vol=9_000_000), mk("E", .45, .47, hours=400)]           # D blocked, E too far
    fills = predict.decide(a, markets, NOW, 500_000, "t")
    names = [f["sym"].split(":")[0] for f in fills]
    assert names[0] == "A" and "C" not in names and "D" not in names and "E" not in names
    b_fill = [f for f in fills if f["sym"].startswith("B")]
    assert not b_fill or b_fill[0]["qty"] * b_fill[0]["price"] <= 0.10 * 20_000 * 0.53 + 1   # capped by volume
    assert a.cash >= 0


def test_goal_reached_banks_goal_and_bets_only_the_extra():
    a = predict.EventAccount(100_000)
    a.s["cash"] = 900_000
    protected = predict.pretax_target(500_000, 100_000)
    r = _rules(stop_at_goal=False)                       # the bank-the-extra mode (Season 1 stops instead, below)
    fills = predict.decide(a, [mk("A", .47, .49, vol=10_000_000)], NOW, 500_000, "t", r)
    assert fills and a.cash >= protected - 1          # the goal amount was never put at risk
    b = predict.EventAccount(100_000)
    b.s["cash"] = protected + 50                         # extra too small to bet
    assert predict.decide(b, [mk("A", .47, .49, vol=10_000_000)], NOW, 500_000, "t", r) == []


def test_stop_at_goal_places_no_new_bets_once_the_goal_is_reached():
    # Owner, Dec 29: Season 1's goal is $200,000 and Crystal Ball stops betting there (config stop_at_goal).
    assert predict.rules()["goal"] == 200_000 and predict.rules()["strategy"]["stop_at_goal"] is True
    a = predict.EventAccount(100_000)
    a.s["cash"] = predict.pretax_target(200_000, 100_000) + 50_000      # well past the goal after tax
    tally = {}
    assert predict.decide(a, [mk("A", .47, .49, vol=10_000_000)], NOW, 200_000, "t", tally=tally) == []
    assert tally["skipped"]["covered"] == 1
    below = predict.EventAccount(100_000)                                # still short of it: bets as usual
    assert predict.decide(below, [mk("A", .47, .49, vol=10_000_000)], NOW, 200_000, "t")


def test_kalshi_reads_allowed_orders_refused():
    assert safety.check_url(predict.rules()["api_base"] + "/markets")
    with pytest.raises(safety.SafetyViolation):
        safety.check_url(predict.rules()["api_base"] + "/portfolio/orders")


def test_backtest_runs_on_daily_history(tmp_path, monkeypatch):
    import pandas as pd
    from arena import predict_backtest as pb
    rows = []
    for k in range(120):
        d = (datetime(2024, 1, 1) + timedelta(days=k)).date()
        close = f"{(d + timedelta(days=1)).isoformat()}T20:00:00Z"
        rows.append({"date": d.isoformat(), "ticker": f"W{k}", "series": "KXHIGH", "category": "Climate and Weather",
                     "title": "Will it be warm?", "close_time": close, "yes_bid": 0.47, "yes_ask": 0.49,
                     "volume": 500_000, "result": "yes" if k % 2 else "no"})
    f = tmp_path / "k.csv.gz"
    pd.DataFrame(rows).to_csv(f, index=False)
    monkeypatch.setattr(pb, "DATA", f)
    days = pb.load()
    w = pb.windows(days, 500_000)
    assert w["n"] >= 1 and all(x["trades"] > 0 for x in w["windows"])
    fr = pb.full_run(days, 500_000)
    assert "cagr" in fr and fr["final"] >= 0


def test_backtest_load_survives_an_empty_history_file(tmp_path, monkeypatch):
    import gzip
    from arena import predict_backtest as pb
    f = tmp_path / "kalshi_daily.csv.gz"
    with gzip.open(f, "wt") as g:
        g.write("\n")
    monkeypatch.setattr(pb, "DATA", f)
    assert pb.load() == {}


def test_scan_falls_back_when_sweep_fails(tmp_path, monkeypatch):
    """If the one-sweep market scan errors or finds nothing, the tick falls back to the series-by-series scan."""
    import sys
    from datetime import datetime
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import dry_run
    from arena import kalshi
    dry_run.use_sample_league(monkeypatch)
    calls = []

    def boom(*a, **k):
        calls.append("sweep")
        raise ConnectionError("down")
    orig = dry_run.run

    def run_with_broken_sweep(store, times):
        # dry_run installs its stand-ins (kept through this test), then we break the sweep before the tick runs again
        orig(store, times=times[:1], monkeypatch=monkeypatch)   # its stand-ins stay for the tick below
        monkeypatch.setattr(kalshi, "closing_soon", boom)
        from arena import calendar as cal, live
        return live.tick(times[1].replace(tzinfo=cal.ET))
    rep = run_with_broken_sweep(str(tmp_path), [datetime(2026, 12, 21, 9, 0), datetime(2026, 12, 21, 10, 5)])
    assert calls == ["sweep"] and not [w for w in rep["warnings"] if "Crystal Ball" in w]
    import json
    crystal = json.loads((tmp_path / "seasons" / "rehearsal" / "state" / "crystal.json").read_text())
    assert crystal["trades"], "fallback scan found no bets"


# ------------------------------------------------------------------ one game is one bet (research 13)
def test_event_key_groups_one_game_across_series_and_keeps_dates_apart():
    k = predict.event_key
    assert k("KXQXSPREAD-27JAN05QXAQXB-QXA10") == k("KXQXGAME-27JAN05QXAQXB-QXA") == k("KXQXTOTAL-27JAN05QXAQXB-44:no")
    assert k("KXQXSPREAD-27JAN05QXAQXB-QXA10") != k("KXQXSPREAD-27JAN06QXAQXB-QXA10")       # a rematch is a new game
    assert k("KXQXSPREAD-27JAN05QXAQXB-QXA10") != k("KXQXSPREAD-27JAN05QXCQXD-QXC10")
    # date-only events stay inside their series: one city's temperature brackets are one event, two cities are two
    assert k("KXHIGHQXA-27JAN05-B40.5") == k("KXHIGHQXA-27JAN05-B42.5") == "KXHIGHQXA-27JAN05"
    assert k("KXHIGHQXA-27JAN05-B40.5") != k("KXHIGHQXB-27JAN05-B40.5")
    assert k("KXQXPROPS-27JAN05QXAQXB-QXPLAYER2-25") == "27JAN05QXAQXB"
    assert k("QXA") == "QXA"


def test_never_two_bets_on_one_game_and_a_cap_per_game():
    game = [mk("KXQXSPREAD-27JAN05QXAQXB-QXA11", .45, .47, title="Qxteam A wins by over 10.5?", vol=900_000),
            mk("KXQXSPREAD-27JAN05QXAQXB-QXA10", .55, .57, title="Qxteam A wins by over 9.5?", vol=800_000),
            mk("KXQXGAME-27JAN05QXAQXB-QXA", .48, .50, title="Qxteam A wins", vol=700_000)]
    other = [mk("KXQXGAME-27JAN05QXCQXD-QXC", .48, .50, title="Qxteam C wins", vol=600_000)]
    r = predict.rules()
    share = r["strategy"]["max_share_per_event"]
    a, tally = predict.EventAccount(100_000), {}
    fills = predict.decide(a, game + other, NOW, 500_000, "t", r, tally)
    games = [predict.event_key(f["sym"]) for f in fills]
    assert games == ["27JAN05QXAQXB", "27JAN05QXCQXD"]          # the most liquid market of each game, nothing else
    assert tally["skipped"]["same_game"] == 2
    assert all(f["qty"] * f["price"] <= share * 100_000 + 0.01 for f in fills)     # stake before the fee
    tally2 = {}
    assert predict.decide(a, game, NOW, 500_000, "t2", r, tally2) == []   # still one game: no second bet next look
    assert tally2["skipped"] == {"held": 1, "same_game": 2}


def test_max_open_share_knob_is_off_by_default():
    """Research 19: the total-exposure cap exists only when set in prediction_markets.json."""
    import json
    from pathlib import Path
    st = json.loads((Path(__file__).resolve().parents[1] / "config" / "prediction_markets.json").read_text())["strategy"]
    assert "max_open_share" not in st


# -- Crystal Ball experiment knobs (Dec 29, scripts/crystal_experiments.py): all off by default.

def _rules(**knobs):
    import copy
    r = copy.deepcopy(predict.rules())
    r["strategy"].update(knobs)
    return r


def _fills(r, markets, cash=100_000):
    a = predict.EventAccount(cash)
    return a, predict.decide(a, markets, NOW, 500_000, "t", r)


def _spent(fills):
    return [f["qty"] * f["price"] + f["fees"] for f in fills]


def test_experiment_knobs_default_to_todays_behavior():
    st = predict.rules()["strategy"]
    assert st["sizing"] == "bold" and st["side"] == "cheaper"
    assert not {"stake_frac", "bank_above", "max_open_share"} & set(st)
    mk_all = [mk("A", .40, .42), mk("B", .55, .57, vol=40_000), mk("C", .75, .77), mk("D", .20, .22)]
    bare = _rules()
    del bare["strategy"]["sizing"], bare["strategy"]["side"]
    _, f1 = _fills(predict.rules(), mk_all)
    _, f2 = _fills(bare, mk_all)
    assert [(f["sym"], f["qty"]) for f in f1] == [(f["sym"], f["qty"]) for f in f2]
    assert {f["sym"] for f in f1} == {"A:yes", "B:no"}        # the cheaper side of the near coin flips only


def test_fixed_sizing_stakes_a_share_of_the_account():
    r = _rules(sizing="fixed", stake_frac=0.035)
    _, fills = _fills(r, [mk("A", .48, .50, vol=900_000), mk("B", .40, .42, vol=800_000)])
    # the stake is before the fee, as for bold play
    assert len(fills) == 2 and all(3_450 <= f["qty"] * f["price"] <= 3_500 for f in fills)
    # still capped by the market's volume (10% of 20,000 contracts at about 50 cents = $1,000)
    _, thin = _fills(r, [mk("A", .48, .50, vol=20_000)])
    assert thin[0]["qty"] * thin[0]["price"] <= 1_000
    # and by min_stake
    _, none = _fills(_rules(sizing="fixed", stake_frac=0.0005), [mk("A", .48, .50)])
    assert none == []


def test_in_band_side_buys_the_favorite():
    r = _rules(side="in_band", price_low=0.65, price_high=0.85, sizing="fixed", stake_frac=0.02)
    yes_fav, no_fav, flip, longshot = mk("Y", .74, .76), mk("N", .24, .26), mk("F", .49, .51), mk("L", .05, .07)
    assert predict.pick_side({**yes_fav, "mid": .75}, r["strategy"]) == "yes"
    assert predict.pick_side({**no_fav, "mid": .25}, r["strategy"]) == "no"
    tally = {}
    a = predict.EventAccount(100_000)
    fills = predict.decide(a, [yes_fav, no_fav, flip, longshot], NOW, 500_000, "t", r, tally)
    assert {f["sym"] for f in fills} == {"Y:yes", "N:no"}
    assert tally["skipped"]["lopsided"] == 2
    assert all(0.75 <= f["price"] <= 0.78 for f in fills)       # paid the favorite's price (ask plus slippage)
    # the cheaper rule keeps reading the band on YES's price: a NO favorite is still lopsided for a 65-85 band
    assert predict.skip_reason(no_fav, NOW, _rules(price_low=0.65, price_high=0.85)) == "lopsided"
    # a band spanning 50 cents: both sides fit, the cheaper one is bought, as today
    assert predict.pick_side({**flip, "mid": .5}, _rules(side="in_band")["strategy"]) == "yes"
    assert predict.pick_side({**mk("X", .54, .56), "mid": .55}, _rules(side="in_band")["strategy"]) == "no"


def test_max_open_share_caps_all_open_bets_together():
    ms = [mk(f"M{i}", .48, .50, vol=900_000) for i in range(8)]
    a, fills = _fills(_rules(sizing="fixed", stake_frac=0.05, max_open_share=0.12), ms)
    assert sum(p["cost"] for p in a.s["positions"].values()) <= 12_000 + sum(f["fees"] for f in fills)
    assert len(fills) == 3                                     # 5% + 5% + the 2% left
    _, uncapped = _fills(_rules(sizing="fixed", stake_frac=0.05), ms)
    assert len(uncapped) == 8


def test_bank_above_stops_new_bets_while_ahead():
    r = _rules(bank_above=105_000)
    a = predict.EventAccount(110_000)
    a.s["start_cash"] = 100_000
    tally = {}
    assert predict.decide(a, [mk("A", .48, .50)], NOW, 500_000, "t", r, tally) == []
    assert tally["skipped"]["covered"] == 1
    _, fills = _fills(r, [mk("A", .48, .50)])                  # below the line (starting at $100,000): bets as usual
    assert fills


def test_crystal_rules_text_follows_the_knobs():
    from arena import insights
    today = insights.crystal_rules(predict.rules(), 500_000)
    assert any("Only near coin flips" in x for x in today) and any("cheaper side" in x for x in today)
    assert any("lands near its $500,000 goal" in x for x in today)
    assert not any("open bets together" in x or "no new bets" in x for x in today)
    assert any("Once it reaches $500,000 after tax, it stops placing new bets" in x for x in today)
    alt = insights.crystal_rules(_rules(side="in_band", price_low=0.65, price_high=0.85, sizing="fixed",
                                        stake_frac=0.035, max_open_share=0.35, bank_above=105_000), 500_000)
    text = " ".join(alt)
    assert "between 65% and 85%" in text and "in that range" in text and "3.5% of its account" in text
    assert "35% of its account" in text and "$105,000" in text and "—" not in text


def test_crystal_experiments_script_runs(tmp_path):
    import sys
    from pathlib import Path
    import pandas as pd
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import crystal_experiments as ce
    rows = []
    for k in range(60):
        d = (datetime(2026, 5, 1) + timedelta(days=k)).date()
        close = f"{(d + timedelta(days=1)).isoformat()}T20:00:00Z"
        for j, (bid, ask) in enumerate(((0.47, 0.49), (0.77, 0.79))):
            rows.append({"date": d.isoformat(), "ticker": f"W{k}-{j}", "series": "KXQ", "category": "Climate and Weather",
                         "title": "Will it be warm?", "close_time": close, "yes_bid": bid, "yes_ask": ask,
                         "volume": 500_000, "result": "yes" if (k + j) % 3 else "no"})
    f = tmp_path / "k.csv.gz"
    pd.DataFrame(rows).to_csv(f, index=False)
    out = tmp_path / "out"
    assert ce.main(["--data", str(f), "--out", str(out), "--quick", "--window-days", "14", "--step", "7",
                    "--workers", "1"]) == 0
    res = json.loads((out / "results.json").read_text())
    assert res["rows"][0]["setting"] == "baseline (today)" and len(res["rows"]) == 1 + len(ce.QUICK)
    base = res["rows"][0]
    assert base["before"]["windows"] and base["after"]["windows"]           # history crosses 2026-06-01
    assert base["all"]["windows"] == base["before"]["windows"] + base["after"]["windows"]
    assert all(r["all"]["bets_per_day"] > 0 for r in res["rows"])
    assert (out / "results.csv").read_text().startswith("setting,part,windows")
    assert len(ce.grid(False)) == 1 + 3 * 6 * 3 * 3
    assert len(ce.grid(False, ["fav 65-85 in_band"])) == 1 + 6 * 3 * 3
    # P(goal) is always against the bot's own goal, whatever a bold-play experiment aims at
    assert ce.summarize([{"after_tax": 130_000, "bets": 1, "days": 1, "stakes": [1.0]}], 100_000)["p_goal"] == 0
    # the bold-play goals are experiment inputs; the rules' own goal is untouched
    r, g = ce.setting(predict.rules(), "fav 65-85 in_band", "bold 125K", 0.5, 110_000)
    assert g == 125_000 and r["goal"] == predict.rules()["goal"] and r["strategy"]["sizing"] == "bold"
    assert r["strategy"]["max_open_share"] == 0.5 and r["strategy"]["bank_above"] == 110_000
    assert ce.setting(predict.rules(), "coin 35-65 cheaper", "fixed 2%", None, None)[1] is None
    # with the season bootstrap: in-sample and out-of-sample seasons, each a full 91 days
    out2 = tmp_path / "out2"
    assert ce.main(["--data", str(f), "--out", str(out2), "--quick", "--window-days", "14", "--step", "7",
                    "--workers", "1", "--split", "2026-05-29", "--seasons", "3"]) == 0
    base = json.loads((out2 / "results.json").read_text())["rows"][0]
    assert base["seasons_before"]["windows"] == 3 and base["seasons_after"]["windows"] == 3
    assert base["seasons_before"]["bets_per_day"] > 0


def _ce_history():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import crystal_experiments as ce
    days = {}
    for k in range(21):
        d = (datetime(2026, 11, 2) + timedelta(days=k)).date()
        close = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(days=2, hours=20)
        days[d.isoformat()] = [
            {"ticker": f"KXQGAME-26NOV{d.day:02d}QXAQXB-QXA", "title": "Qxa vs Qxb", "subtitle": "", "category": "Sports",
             "yes_bid": 0.47, "yes_ask": 0.49, "volume_24h": 500_000, "close_time": close.isoformat(), "close_dt": close,
             "result": "yes" if k % 3 else "no"},
            {"ticker": f"KXQSPREAD-26NOV{d.day:02d}QXAQXB-QXA3", "title": "Qxa wins by 3", "subtitle": "",
             "category": "Sports", "yes_bid": 0.50, "yes_ask": 0.52, "volume_24h": 400_000, "close_time": close.isoformat(),
             "close_dt": close, "result": "no"},
            {"ticker": f"KXQLOP-{k}", "title": "Lopsided", "subtitle": "", "category": "Sports", "yes_bid": 0.95,
             "yes_ask": 0.97, "volume_24h": 400_000, "close_time": close.isoformat(), "close_dt": close, "result": "yes"}]
    return ce, days


def test_crystal_experiments_prefilter_changes_nothing():
    from arena import predict_backtest as pb
    ce, days = _ce_history()
    r = predict.rules()
    f = ce.prefilter(days, r)
    assert all("KXQLOP" not in m["ticker"] for ms in f.values() for m in ms)     # never a candidate: dropped
    a = pb.windows(days, 500_000, step=3, r=r, window_days=7, detail=True)["windows"]
    b = pb.windows(f, 500_000, step=3, r=r, window_days=7, detail=True)["windows"]
    assert a == b and a


def test_crystal_experiments_season_bootstrap():
    import random
    ce, days = _ce_history()
    assert ce.weeks(days) == ["2026-11-02", "2026-11-09", "2026-11-16"]
    # a copy keeps the game grouping (one bet per game) but never shares a name with another copy
    t1, t2 = ce._rename("KXQGAME-26NOV02QXAQXB-QXA", 0), ce._rename("KXQSPREAD-26NOV02QXAQXB-QXA3", 0)
    assert predict.event_key(t1) == predict.event_key(t2) != predict.event_key(ce._rename("KXQGAME-26NOV02QXAQXB-QXA", 1))
    assert predict.event_key(ce._rename("KXRAIN-26NOV02", 3)) != predict.event_key("KXRAIN-26NOV02")
    sd = ce.season(days, ["2026-11-09"], random.Random(1), start="2030-01-07", length=10)
    assert len(sd) == 10 and min(sd) == "2030-01-07"
    m0, src = sd["2030-01-07"][0], days["2026-11-09"][0]
    # moved in time with its day: still closes two days and 20 hours after the day it is quoted
    assert (m0["close_dt"] - datetime(2030, 1, 7, tzinfo=timezone.utc)) == (src["close_dt"] - datetime(2026, 11, 9, tzinfo=timezone.utc))
    assert m0["ticker"] != src["ticker"] and days["2026-11-09"][0]["ticker"] == src["ticker"]   # history not changed
    rows = ce.seasons(ce.prefilter(days, predict.rules()), ["2026-11-02", "2026-11-09"], 2, 7, predict.rules(), 500_000, 100_000)
    assert len(rows) == 2 and all(r["days"] == ce.SEASON_DAYS and r["bets"] > 0 for r in rows)
