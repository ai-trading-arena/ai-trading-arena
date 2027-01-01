"""Bot-page insights (Dec 22): the ledger math, Crystal Ball's bet stats and the market-scan record.
Fixtures use obviously artificial names only (Qxtown, Qxteam)."""
from datetime import datetime, timedelta, timezone

from arena import insights, live, predict

NOW = datetime(2027, 1, 5, 15, 0, tzinfo=timezone.utc)


def mk(ticker, bid, ask, title="Will Qxtown's high be above 40F?", vol=50_000, hours=30):
    return {"ticker": ticker, "title": title, "subtitle": "", "category": "Climate and Weather", "yes_bid": bid,
            "yes_ask": ask, "volume_24h": vol, "close_time": "x", "close_dt": NOW + timedelta(hours=hours)}


MARKETS = [mk("A", .47, .49), mk("B", .50, .52, vol=20_000), mk("C", .10, .12, title="Qxteam wins by 40?"),
           mk("D", .4, .45, title="Will the Qxtown war end?"), mk("E", None, .5), mk("F", .45, .5, hours=2),
           mk("G", .45, .5, hours=24 * 30), mk("H", .40, .55), mk("I", .45, .5, vol=10)]


def test_scan_tally_counts_every_skip_without_changing_the_candidates():
    r = predict.rules()
    tally = {}
    with_tally = predict.candidates(MARKETS, NOW, r, tally)
    assert [m["ticker"] for m in with_tally] == [m["ticker"] for m in predict.candidates(MARKETS, NOW, r)] == ["A", "B"]
    assert tally["looked"] == 9 and tally["fits"] == 2
    assert tally["skipped"] == {"lopsided": 1, "off_limits": 1, "no_quote": 1, "too_soon": 1, "too_late": 1,
                                "wide_spread": 1, "thin": 1}
    assert "off_limits" not in tally["examples"]          # never show off-limits titles, only their count
    assert tally["examples"]["lopsided"] == ["Qxteam wins by 40?"]


def test_decide_records_why_candidates_were_not_bought_and_bets_the_same():
    a, b = predict.EventAccount(100_000), predict.EventAccount(100_000)
    tally = {}
    f1 = predict.decide(a, MARKETS, NOW, 500_000, "t", tally=tally)
    f2 = predict.decide(b, MARKETS, NOW, 500_000, "t")
    assert [x["sym"] for x in f1] == [x["sym"] for x in f2] and tally["bought"] == len(f1) == 2
    tally2 = {}
    predict.decide(a, MARKETS, NOW, 500_000, "t2", tally=tally2)     # both already held now
    assert tally2["skipped"]["held"] == 2 and tally2["bought"] == 0
    r = predict.rules()
    r["strategy"] = {**r["strategy"], "max_positions": 2}
    tally3 = {}
    predict.decide(a, MARKETS + [mk("J", .47, .49)], NOW, 500_000, "t3", r, tally=tally3)
    assert tally3["skipped"]["full"] == 3


def test_scan_record_counts_scans_per_day_and_resets_next_day():
    a = predict.EventAccount(1_000)
    live._save_scan(a, {"looked": 5, "fits": 1, "bought": 1, "skipped": {"thin": 4}, "examples": {}}, "2027-01-05", "t1")
    live._save_scan(a, {"looked": 6, "fits": 0, "bought": 0, "skipped": {"thin": 6}, "examples": {}}, "2027-01-05", "t2")
    s = a.s["scan"]
    assert (s["scans"], s["bought_today"], s["looked"], s["skipped"]) == (2, 1, 6, {"thin": 6})
    live._save_scan(a, {"looked": 1, "skipped": {}}, "2027-01-06", "t3")
    assert (a.s["scan"]["scans"], a.s["scan"]["bought_today"]) == (1, 0)


def _stock_state():
    return {"cash": 1000.0, "start_cash": 2000.0, "realized": [{"sym": "QXA", "gain": 50.0, "date": "2027-01-05"},
                                                               {"sym": "QXB", "gain": -20.0, "date": "2027-01-05"}],
            "lots": {"QXA": [{"qty": 10, "cost": 10.0, "date": "2027-01-04"}], "QXC": [{"qty": 5, "cost": 20.0, "date": "2027-01-05"}]},
            "last_prices": {"QXA": 12.0, "QXC": 18.0}}


def test_symbol_gains_and_trade_extremes():
    st = _stock_state()
    g = {x["sym"]: x for x in insights.symbol_gains(st)}
    assert g["QXA"]["gain"] == 70.0 and g["QXA"]["open"]       # 50 sold + 20 unrealized
    assert g["QXB"]["gain"] == -20.0 and not g["QXB"]["open"]
    assert g["QXC"]["gain"] == -10.0
    ex = insights.trade_extremes(st["realized"])
    assert ex["best"]["sym"] == "QXA" and ex["worst"]["gain"] == -20.0
    assert insights.trade_extremes([]) == {}


def test_contributions_split_the_days_change_by_holding():
    st = _stock_state()
    trades = [{"time": "2027-01-05T10:00", "sym": "QXC", "side": "BUY", "qty": 5, "price": 20.0, "fees": 0.0}]
    equity = [{"t": "2027-01-04T16:00", "equity": 1200.0}, {"t": "2027-01-05T16:00", "equity": 1210.0}]
    c = insights.contributions(st, trades, equity, "2027-01-05", {"QXA": 11.0}, 2000.0)
    rows = {r["sym"]: r["pnl"] for r in c["rows"]}
    assert rows == {"QXA": 10.0, "QXC": -10.0} and c["total"] == 10.0 and c["other"] == 10.0
    # A holding with no price history (an option) gets what is left of the total when it is the only one.
    c = insights.contributions(st, trades, equity, "2027-01-05", {}, 2000.0)
    assert {r["sym"]: r["pnl"] for r in c["rows"]}["QXA"] == 20.0 and c["other"] == 0.0


def test_hold_days_and_pace():
    trades = [{"time": "2027-01-01T10:00", "sym": "QXA", "side": "BUY", "qty": 10, "price": 1.0},
              {"time": "2027-01-04T10:00", "sym": "QXA", "side": "SELL", "qty": 10, "price": 1.0}]
    h = insights.hold_days(trades, {"QXB": [{"qty": 1, "cost": 5.0, "date": "2027-01-03"}]}, "2027-01-05")
    assert h == {"sales": 1, "sold_after_days": 3.0, "held_for_days": 2.0}
    p = insights.trade_pace(trades, [{"t": "2026-12-31T16:00"}, {"t": "2027-01-04T16:00"}, {"t": "2027-01-05T16:00"}])
    assert p == {"trades": 2, "days": 3, "trade_days": 2}


def test_pace_counts_only_trading_days_after_the_open():
    # Off-hours ticks write a point every hour: Friday night, the weekend, the Jan 1 holiday, Monday before 9:30 AM.
    eq = [{"t": t} for t in ("2026-12-31T16:00:00-05:00", "2026-12-31T23:00:00-05:00", "2027-01-01T12:00:00-05:00",
                             "2027-01-02T12:00:00-05:00", "2027-01-03T12:00:00-05:00", "2027-01-04T08:00:00-05:00")]
    assert insights.trade_pace([], eq)["days"] == 1
    # A UTC timestamp is read as its New York time (Jan 4 15:00 UTC is 10 AM ET, after the open).
    assert insights.trade_pace([], eq + [{"t": "2027-01-04T15:00:00+00:00"}])["days"] == 2


def test_hold_days_weights_an_expired_option_by_dollars_paid():
    trades = [{"time": "2027-01-04T10:00", "sym": "QXA", "side": "BUY", "qty": 1000, "price": 90.0},
              {"time": "2027-01-06T10:00", "sym": "QXA", "side": "SELL", "qty": 1000, "price": 91.0},
              {"time": "2027-01-04T10:00", "sym": "QXA 2027-02-03 C 100", "side": "BUY", "qty": 1_000_000, "price": 0.005},
              {"time": "2027-02-03T16:00", "sym": "QXA 2027-02-03 C 100", "side": "EXPIRE", "qty": 1_000_000, "price": 0.0}]
    h = insights.hold_days(trades, {}, "2027-02-04")
    assert h["sold_after_days"] == round((90_000 * 2 + 5_000 * 30) / 95_000, 1) == 3.5


def test_moonshot_days_to_expiry_use_the_new_york_date(monkeypatch):
    from datetime import date
    monkeypatch.setattr(insights, "_today_et", lambda: date(2027, 1, 5))
    monkeypatch.setattr(insights, "_momentum_lines", lambda p, label: [])
    sym = "QXA 2027-01-14 C 110"
    st = {"cash": 0.0, "lots": {sym: [{"qty": 100, "cost": 1.0}]}, "last_prices": {"QXA": 100.0, sym: 1.0}}
    lines = insights._moonshot({}, st, {sym: 100})
    assert "in 9 days" in lines[0]


def test_what_moved_it_today_is_the_last_trading_day_not_a_weekend_tick(monkeypatch):
    st = {"cash": 0.0, "lots": {"SPY": [{"qty": 100, "cost": 500.0, "date": "2027-01-04"}]},
          "last_prices": {"SPY": 509.7}, "realized": []}
    eq = [{"t": "2027-01-07T16:00:00-05:00", "equity": 50_000.0},       # Thursday close
          {"t": "2027-01-08T08:00:00-05:00", "equity": 50_000.0},       # Friday before the open
          {"t": "2027-01-08T16:00:00-05:00", "equity": 51_000.0},       # Friday close (+$1,000)
          {"t": "2027-01-08T19:45:00-05:00", "equity": 50_970.0},       # Friday evening, after-hours mark
          {"t": "2027-01-09T11:00:00-05:00", "equity": 50_970.0}]       # Saturday
    trades = [{"time": "2027-01-04T10:00:00-05:00", "sym": "SPY", "side": "BUY", "qty": 100, "price": 500.0}]
    monkeypatch.setattr(insights, "_prev_close",
                        lambda syms, before: {"SPY": 500.0} if before == "2027-01-08" else {"SPY": 495.0})
    x = insights.stock_insights("sp500", {}, st, trades, eq, 50_000.0)
    assert x["today"]["since"] == "2027-01-08" and x["today"]["total"] == 970.0
    assert x["today"]["rows"] == [{"sym": "SPY", "pnl": 970.0}] and x["today"]["other"] == 0.0
    assert x["pace"]["days"] == 2         # Thursday and Friday; the Saturday tick is not a trading day


def test_topics_from_ticker_or_words():
    assert insights.topic("KXNFLSPREAD-Q1", "Qxteam wins by over 3.5 points?") == "Sports"
    assert insights.topic("KXHIGHQX-1", "") == "Weather"
    assert insights.topic("QXODD-1", "Will Qxtown get snow?") == "Weather"
    assert insights.topic("QXODD-2", "Will the Qxcorp gadget ship?") == "Other"


def test_crystal_insights_wins_losses_longshots_movers_and_record():
    def buy(k, px, t="2027-01-05T10:00"):
        return {"time": t, "side": "buy", "sym": k, "qty": 100, "price": px, "fees": 1.0, "reason": "bold play", "title": "Qxteam " + k}

    def settle(k, won, g):
        return {"time": "2027-01-06T10:00", "side": "settle", "sym": k, "qty": 100, "price": 1.0 if won else 0.0,
                "gain": g, "reason": "settled: won" if won else "settled: lost", "title": "Qxteam " + k}
    trades = [buy("KXNBAGAME-A:yes", .40), buy("KXNBAGAME-B:no", .50), buy("KXNBAGAME-C:yes", .45),
              buy("KXHIGHQX-D:no", .48), settle("KXNBAGAME-A:yes", True, 59.0), settle("KXNBAGAME-B:no", False, -51.0),
              settle("KXNBAGAME-C:yes", True, 54.0)]
    st = {"positions": {"KXHIGHQX-D:no": {"qty": 100, "cost": 49.0, "title": "Qxtown high?", "side": "no", "close_time": "2027-01-07T00:00:00Z"}},
          "last_prices": {"KXHIGHQX-D:no": 0.30}}
    x = insights.crystal_insights(st, trades, predict.rules(), 500_000)
    assert x["record"] == {"n": 3, "won": 2, "avg_odds": 0.45, "net": 62.0}
    assert [b["gain"] for b in x["wins"]] == [59.0, 54.0] and x["losses"][0]["side"] == "no"
    assert x["longshots"][0]["odds"] == 0.40
    assert x["movers"][0]["now"] == 0.30 and x["movers"][0]["change"] == -18.0
    assert {t["topic"]: t["bets"] for t in x["topics"]} == {"Sports": 3, "Weather": 1}
    tl = x["timeline"]
    assert [b["status"] for b in tl] == ["won", "lost", "won", "open"] and tl[-1]["close"].startswith("2027-01-07")
    assert all("\u2014" not in s for s in x["rules"]) and len(x["rules"]) == 9   # 9th: the stop at the goal (owner, Dec 29)


def test_game_shares_add_up_bets_on_one_game_over_account_value():
    # Two markets on one game (same date-plus-teams segment) count as one game; a weather bracket is its own event.
    st = {"cash": 600.0,
          "positions": {"KXQXSPREAD-27JAN05QXAQXB-QXA10:yes": {"qty": 400, "cost": 200.0, "title": "Qxteam A wins by over 9.5?"},
                        "KXQXTOTAL-27JAN05QXAQXB-44:no": {"qty": 200, "cost": 100.0, "title": "Over 44 points?"},
                        "KXHIGHQXA-27JAN05-B40.5:no": {"qty": 200, "cost": 100.0, "title": "Qxtown high above 40?"}},
          "last_prices": {"KXQXSPREAD-27JAN05QXAQXB-QXA10:yes": 0.5, "KXQXTOTAL-27JAN05QXAQXB-44:no": 0.5,
                          "KXHIGHQXA-27JAN05-B40.5:no": 0.5}}
    sh = insights.game_shares(st)         # account value: 600 cash + 400 in bets = 1,000
    assert sh["KXQXSPREAD-27JAN05QXAQXB-QXA10:yes"] == sh["KXQXTOTAL-27JAN05QXAQXB-44:no"] == {"share": 0.3, "bets": 2, "is_game": True}
    assert sh["KXHIGHQXA-27JAN05-B40.5:no"] == {"share": 0.1, "bets": 1, "is_game": False}
    # the stake is what it paid, the account value is whatever it is worth at the latest update
    assert insights.game_shares(st, 2000.0)["KXHIGHQXA-27JAN05-B40.5:no"]["share"] == 0.05
    assert insights.game_shares({"positions": {}}) == {} and insights.game_shares(st, 0) == {}


def test_big_game_note_only_above_a_quarter_of_its_money():
    def st(cost):
        return {"cash": 1000.0 - cost, "positions": {"KXQXGAME-27JAN05QXAQXB-QXA:yes": {"qty": 1, "cost": cost, "title": "Qxteam A wins?"}},
                "last_prices": {"KXQXGAME-27JAN05QXAQXB-QXA:yes": cost}}
    assert insights.BIG_GAME_SHARE == 0.25
    assert insights.big_game(st(250.0), insights.game_shares(st(250.0))) is None          # exactly a quarter: no note
    big = insights.big_game(st(380.0), insights.game_shares(st(380.0)))
    assert big == {"share": 0.38, "bets": 1, "is_game": True, "q": "Qxteam A wins?"}
    x = insights.crystal_insights(st(380.0), [], predict.rules(), 500_000)
    assert x["big_game"]["share"] == 0.38
    assert "big_game" not in insights.crystal_insights(st(100.0), [], predict.rules(), 500_000)


def test_a_house_bot_on_a_recipe_reads_its_recipe_back_and_its_drift():
    """Distortion (Jan 1) trades a recipe under its own name: its Insights box says the recipe and how far prices moved
    the mix; League players' recipe lines (only borrowing, shorts, options) stay as they were."""
    p = {"type": "recipe", "holdings": {"BTC-USD": 0.35, "GLD": 0.30, "SOXL": 0.35}, "rebalance": "weekly"}
    lot = lambda q: [{"qty": q, "price": 1.0, "time": "2027-01-04T09:46:00-05:00"}]
    st = {"cash": 0.0, "lots": {"BTC-USD": lot(1.0), "GLD": lot(10.0), "SOXL": lot(100.0)},
          "last_prices": {"BTC-USD": 40_000.0, "GLD": 3_000.0, "SOXL": 300.0}}
    lines = insights.decides("distortion", p, st, [])
    assert lines[0] == "Its recipe: 35% BTC-USD, 35% SOXL, 30% GLD. Every week it trades back to those percentages."
    assert lines[1].startswith("Right now the mix is 40% BTC-USD, 30% GLD, 30% SOXL: prices moved it")
    st["last_prices"] = {"BTC-USD": 35_000.0, "GLD": 3_000.0, "SOXL": 350.0}
    assert insights.decides("distortion", p, st, [])[1] == "Right now it sits on its recipe."
    assert insights.decides("recipe", p, st, []) == []   # a League player: no change
    assert insights.decides("distortion", {}, st, []) == []


def test_a_house_bot_on_a_recipe_shows_its_mix_before_its_first_trade():
    """Before its first tick (Jan 1 to 3) Distortion's page lists the mix it will buy; other bots get no plan."""
    from arena import site
    assert site._house_plan({"strategy": "distortion", "owner": "claude"}) == {"BTC-USD": 0.35, "SOXL": 0.35, "GLD": 0.30}
    assert site._house_plan({"strategy": "steady", "owner": "claude"}) is None
    assert site._house_plan({"strategy": "distortion", "owner": "family"}) is None


def test_a_league_player_shows_its_planned_mix_before_its_first_trade():
    """Jan 1: Tech Check joined after practice's last trading day; its card lists what it will buy. A recipe staged
    for the season's first day is the one shown."""
    from arena import site
    comp = {"owner": "family", "strategy": "recipe", "params": {"type": "recipe", "holdings": {"QQQ": 0.6, "SPY": 0.4}},
            "next": {"effective": "2027-01-04", "params": {"type": "recipe", "holdings": {"GLD": 0.3, "TLT": 0.7}}}}
    assert site._house_plan(comp, {"start": "2027-01-04T09:30:00-05:00"}) == {"TLT": 0.7, "GLD": 0.3}
    assert site._house_plan(comp, {"start": "2026-12-21T09:30:00-05:00"}) == {"QQQ": 0.6, "SPY": 0.4}


def test_a_league_player_with_an_account_but_no_trades_is_not_started(tmp_path, monkeypatch):
    """Jan 1: Tech Check's practice account existed with no trades and ranked 3rd at 0.00%; it isn't in the race yet."""
    from arena import site, store
    monkeypatch.setattr(store, "load_state", lambda sid, cid: {"cash": 100000.0, "start_cash": 100000.0, "lots": {}, "trades": []})
    season = {"id": "family-practice", "mode": "rehearsal", "starting_cash": 100000, "start": "2026-12-21T09:30:00-05:00"}
    comp = {"name": "Qx Player", "owner": "family", "strategy": "recipe", "params": {"type": "recipe", "holdings": {"QQQ": 1.0}}}
    summary, detail = site._competitor(season, "p42", comp)
    assert summary["started"] is False and summary["plan"] == {"QQQ": 1.0} and detail == {}
