import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest

from arena import predict, safety

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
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
    fills = predict.decide(a, [mk("A", .47, .49, vol=10_000_000)], NOW, 500_000, "t")
    assert fills and a.cash >= protected - 1          # the goal amount was never put at risk
    b = predict.EventAccount(100_000)
    b.s["cash"] = protected + 50                         # extra too small to bet
    assert predict.decide(b, [mk("A", .47, .49, vol=10_000_000)], NOW, 500_000, "t") == []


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
