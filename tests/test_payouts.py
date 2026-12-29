"""Fund payouts (dividends) are credited, owner approved Dec 23 (Control room P-20261223-4): a holder at the close
before the ex-date gets shares x amount in cash, in the backtest and the live tick alike, once, taxed as ordinary
income under the generic tax setting. Fixture payouts only: no network, no real payout data needed."""
import importlib.util
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from arena import backtest, config, data, insights, replay, site, step, taxes
from arena.broker import Account

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dry_run  # noqa: E402


def setup_module():
    os.environ.pop("TAX_PROFILE", None)
    config.arena.cache_clear()


def _panel(div_day: int | None = 50, amount: float = 1.0, n: int = 80):
    days = pd.bdate_range("2021-01-04", periods=n)
    spy = pd.Series(100.0, index=days)
    frame = lambda a, b: pd.DataFrame({"SPY": a, "BIL": b}, index=days)
    px = frame(spy.to_numpy(), np.full(n, 90.0))
    div = frame(np.zeros(n), np.zeros(n))
    if div_day is not None:
        div.iloc[div_day, 0] = amount
    return data.Panel(px, px, px, px, frame(np.full(n, 1e8), np.full(n, 1e8)), div=div), days


HOLD = {"type": "buy_hold", "holdings": {"SPY": 0.995}, "rebalance_band": 1.0}


def test_backtest_credits_shares_held_on_the_ex_date():
    panel, days = _panel()
    sim = backtest.Sim(panel, HOLD)
    acct, curve = sim.run(10, 79, 100_000.0, record_trades=True)
    none, curve0 = backtest.Sim(_panel(None)[0], HOLD).run(10, 79, 100_000.0, record_trades=True)
    rows = [t for t in acct.s["trades"] if t["side"] == "DIVIDEND"]
    shares = none.qty("SPY")
    assert len(rows) == 1 and rows[0]["sym"] == "SPY" and rows[0]["time"].startswith(days[50].strftime("%Y-%m-%d"))
    assert rows[0]["qty"] == pytest.approx(shares) and rows[0]["price"] == 1.0 and rows[0]["fees"] == 0.0
    assert acct.cash - none.cash == pytest.approx(shares * 1.0)
    assert curve[-1][1] - curve0[-1][1] == pytest.approx(shares)
    assert backtest.n_trades(acct.s["trades"]) == backtest.n_trades(none.s["trades"])   # a payout is not a trade
    # Taxed as ordinary income: the after-tax value goes up by the payout less ordinary-income tax on it.
    at, t = backtest.after_tax_value(acct)
    at0, t0 = backtest.after_tax_value(none)
    st0 = t0["st_gain"]
    extra_tax = taxes.estimate(st0 + round(shares, 2))["total"] - taxes.estimate(st0)["total"]
    assert t["total"] - t0["total"] == pytest.approx(extra_tax, abs=0.02) and extra_tax > 0
    assert at - at0 == pytest.approx(shares - extra_tax, abs=0.05)


def test_backtest_without_payouts_is_unchanged():
    panel, _ = _panel(None)
    hand = data.Panel(panel.open, panel.high, panel.low, panel.close, panel.volume)   # no div frame at all
    a, c = backtest.Sim(panel, HOLD).run(10, 79, 100_000.0)
    b, d = backtest.Sim(hand, HOLD).run(10, 79, 100_000.0)
    assert c == d and a.cash == b.cash


def test_switched_off_pays_nothing(monkeypatch):
    cfg = json.loads(json.dumps(config.arena()))
    cfg["payouts"]["credit"] = False
    monkeypatch.setattr(config, "arena", lambda: cfg)
    a = Account(100_000)
    a.trade("SPY", 10, 100.0, "2027-01-04T10:00:00", slip=0.0)
    assert step.payouts(a, {("SPY", "2027-01-05"): 1.0}, "2027-01-05", "2027-01-05T00:05:00") == []


def test_live_step_pays_once_for_shares_held_at_the_last_close():
    a = Account(100_000)
    a.trade("SPY", 10, 100.0, "2027-01-04T10:00:00", slip=0.0)
    a.trade("BTC-USD", 0.1, 50_000.0, "2027-01-04T10:00:00", slip=0.0)
    a.trade("SPY 2027-02-19 C 110", 100, 2.0, "2027-01-04T10:00:00", slip=0.0)
    # Jan 5 is the ex-date. The first update that day notes what it held (the payout isn't in the files yet) ...
    assert step.payouts(a, {}, "2027-01-05", "2027-01-05T00:05:00") == []
    a.trade("SPY", 5, 100.0, "2027-01-05T10:00:00", slip=0.0)      # bought on the ex-date: not owed
    a.trade("SPY", -12, 100.0, "2027-01-05T11:00:00", slip=0.0)    # sold on the ex-date: still owed
    cash = a.cash
    divs = {("SPY", "2027-01-05"): 0.5, ("BTC-USD", "2027-01-05"): 9.0, ("SPY 2027-02-19 C 110", "2027-01-05"): 9.0,
            ("SPY", "2027-01-08"): 0.5}                              # a future ex-date waits
    # ... and the nightly brings it the next day: paid on the 10 shares held at the Jan 4 close, once.
    paid = step.payouts(a, divs, "2027-01-06", "2027-01-06T00:05:00")
    assert [(p["sym"], p["qty"], p["price"], p["ex_date"]) for p in paid] == [("SPY", 10.0, 0.5, "2027-01-05")]
    assert a.cash - cash == pytest.approx(5.0)
    for when in ("2027-01-06T00:20:00", "2027-01-06T10:00:00", "2027-01-07T00:05:00"):
        assert step.payouts(a, divs, when[:10], when) == []
    assert a.cash - cash == pytest.approx(5.0)
    assert [r for r in a.s["realized"] if r.get("kind") == "payout"][0]["term"] == "ST"
    # Before the account was tracking, or older than its two weeks of records: never paid.
    b = Account(100_000)
    b.trade("SPY", 10, 100.0, "2027-01-04T10:00:00", slip=0.0)
    assert step.payouts(b, {("SPY", "2027-01-05"): 0.5}, "2027-01-06", "2027-01-06T00:05:00") == []


def test_missed_day_uses_the_next_update():
    """No update at all on the ex-date (an outage): nothing traded either, so the next day's start still shows
    what it held at the close before the ex-date."""
    a = Account(100_000)
    a.trade("BIL", 100, 90.0, "2027-01-04T10:00:00", slip=0.0)
    step.payouts(a, {}, "2027-01-04", "2027-01-04T16:30:00")
    paid = step.payouts(a, {("BIL", "2027-01-05"): 0.3}, "2027-01-06", "2027-01-06T00:05:00")
    assert len(paid) == 1 and paid[0]["amount"] == 30.0


def test_replay_adds_up_with_payouts():
    a = Account(100_000)
    a.trade("BIL", 1000.123, 91.37, "2027-01-04T10:00:00")
    step.payouts(a, {}, "2027-01-05", "2027-01-05T00:05:00")
    step.payouts(a, {("BIL", "2027-01-05"): 0.3123}, "2027-01-06", "2027-01-06T00:05:00")
    a.trade("BIL", -500, 91.40, "2027-01-06T10:00:00")
    st = json.loads(json.dumps(a.s))
    assert replay._stock(st, st["trades"]) == []
    dropped = [t for t in st["trades"] if t["side"] != "DIVIDEND"]
    assert any("cash" in p for p in replay._stock(st, dropped))     # a lost payout row is caught


def test_site_and_insights_treat_a_payout_as_cash_not_a_trade():
    a = Account(100_000)
    a.trade("BIL", 100, 90.0, "2027-01-04T10:00:00", slip=0.0)
    step.payouts(a, {}, "2027-01-05", "2027-01-05T00:05:00")
    row = step.payouts(a, {("BIL", "2027-01-05"): 0.4}, "2027-01-05", "2027-01-05T00:05:00")[0]
    m = site._move(row, "steady")
    assert m["side"] == "DIVIDEND" and m["amount"] == 40.0 and m["reason"] == "fund payout" and "gain" not in m
    assert insights.trade_extremes(a.s["realized"]) == {}                    # not a sale
    assert insights.trade_pace(a.s["trades"], [])["trades"] == 1
    assert insights._signed(row) == (0.0, -40.0)                             # cash in, shares unchanged
    equity = [{"t": "2027-01-04T16:00:00", "equity": 100_000.0}, {"t": "2027-01-05T10:00:00", "equity": 100_040.0}]
    a.s["last_prices"]["BIL"] = 90.0
    c = insights.contributions(a.s, a.s["trades"], equity, "2027-01-05", {"BIL": 90.0}, 100_000.0)
    assert c["rows"] == [{"sym": "BIL", "pnl": 40.0}]                         # "what moved it": the payout, from BIL
    out = insights.stock_insights("steady", {}, a.s, a.s["trades"], equity, 100_000.0)
    assert out["payouts"] == {"total": 40.0, "n": 1, "by": [{"sym": "BIL", "amount": 40.0}]}


def test_dashboard_words_for_a_payout():
    ui = (ROOT / "dashboard" / "js" / "ui.js").read_text()
    assert "Fund payout: ${" in ui and "isPayout" in ui
    assert "isPayout(t)" in (ROOT / "dashboard" / "js" / "charts.js").read_text()       # no buy/sell marker
    lb = (ROOT / "dashboard" / "js" / "leaderboard.js").read_text()
    assert "fund payouts from" in lb   # the "PAYOUT" trade-table label left with the never-shown detail panel (Dec 29)


# ---------------------------------------------------------------- live tick, end to end


@pytest.fixture
def day1(tmp_path, monkeypatch):
    import dry_run
    dry_run.use_sample_league(monkeypatch)
    store = tmp_path / "store"
    dry_run.run(str(store), days=1, monkeypatch=monkeypatch)   # this test ticks on offline too
    monkeypatch.setenv("STORE_DIR", str(store))
    return store


def test_live_tick_credits_a_payout_once(day1, monkeypatch):
    from arena import calendar as cal, live
    st0 = json.loads((day1 / "seasons" / "rehearsal" / "state" / "sp500.json").read_text())
    shares = Account(state=st0).qty("SPY")
    assert shares > 0
    fixture = pd.DataFrame({"date": ["2026-12-22", "2026-12-01"], "symbol": ["SPY", "SPY"], "amount": [1.25, 9.0]})
    monkeypatch.setattr(live, "load_dividends", lambda: fixture)
    for hhmm in ((10, 0), (10, 15)):
        live.tick(datetime(2026, 12, 22, *hhmm, tzinfo=cal.ET))
    rows = [json.loads(l) for l in (day1 / "seasons" / "rehearsal" / "ledger" / "sp500" / "trades.jsonl").read_text().splitlines()]
    paid = [r for r in rows if r["side"] == "DIVIDEND"]
    assert len(paid) == 1 and paid[0]["qty"] == pytest.approx(shares) and paid[0]["amount"] == round(shares * 1.25, 2)
    assert replay.check() == {}
    page = json.loads((day1 / "site" / "rehearsal" / "sp500.json").read_text())
    assert page["insights"]["payouts"]["total"] == round(shares * 1.25, 2)
    summary = json.loads((day1 / "site" / "summary.json").read_text())
    sp = next(c for s in summary["seasons"] if s["id"] == "rehearsal" for c in s["competitors"] if c["id"] == "sp500")
    assert sp["payouts"] == round(shares * 1.25, 2) and sp["n_trades"] == len(rows) - 1


# ---------------------------------------------------------------- data: file, panel and cache


def _history(tmp_path, monkeypatch):
    h = tmp_path / "data" / "history"
    h.mkdir(parents=True)
    for s in ("SPY", "BIL"):
        shutil.copy(config.HISTORY_DIR / f"{s}.csv", h / f"{s}.csv")
    monkeypatch.setattr(config, "HISTORY_DIR", h)
    return h, ["SPY", "BIL"]


def test_panel_carries_payouts_and_cache_rebuilds_when_they_change(tmp_path, monkeypatch):
    h, syms = _history(tmp_path, monkeypatch)
    p0 = data.load_panel(syms)
    assert float(p0.div.to_numpy().sum()) == 0.0                              # no file: no payouts
    day = p0.dates[-5]
    sat = day + pd.Timedelta(days=(5 - day.weekday()) % 7 or 7)              # an ex-date off the calendar
    (h / "actions").mkdir()
    (h / "actions" / "dividends.csv").write_text(f"date,symbol,amount\n{day:%Y-%m-%d},BIL,0.31\n{sat:%Y-%m-%d},SPY,1.5\n"
                                                 "2016-01-04,QQQ,2.0\n")
    p1 = data.load_panel(syms)                                                # served fresh, not from the old cache
    assert p1.div.at[day, "BIL"] == 0.31
    nxt = p1.dates[p1.dates.searchsorted(sat)] if p1.dates.searchsorted(sat) < len(p1.dates) else None
    if nxt is not None:
        assert p1.div.at[nxt, "SPY"] == 1.5                                   # next trading day
    pd.testing.assert_frame_equal(p1.div, data.load_panel(syms, cache=False).div)
    pd.testing.assert_frame_equal(p1.div, data.load_panel(syms).div)          # and back from the cache
    (h / "actions" / "dividends.csv").write_text(f"date,symbol,amount\n{day:%Y-%m-%d},BIL,0.29\n")
    assert data.load_panel(syms).div.at[day, "BIL"] == 0.29


def test_unreadable_payouts_file_still_loads_prices(tmp_path, monkeypatch):
    h, syms = _history(tmp_path, monkeypatch)
    (h / "actions").mkdir()
    (h / "actions" / "dividends.csv").write_text("not,a\npayouts file\n")
    p = data.load_panel(syms, cache=False)
    assert len(p.dates) and float(p.div.to_numpy().sum()) == 0.0


@pytest.fixture
def fh():
    pytest.importorskip("yfinance")
    spec = importlib.util.spec_from_file_location("fetch_history", ROOT / "scripts" / "fetch_history.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_nightly_payouts_merge_never_wipes(fh, tmp_path):
    idx = pd.DatetimeIndex(["2026-11-02", "2026-12-01", "2026-12-21"])
    df = pd.DataFrame({"Close": [91.0, 91.0, 91.0], "Dividends": [0.30, 0.0, 0.32]}, index=idx)
    ser = fh.payouts_in(df)
    assert list(ser.index.strftime("%Y-%m-%d")) == ["2026-11-02", "2026-12-21"]
    assert fh.payouts_in(df.drop(columns="Dividends")) is None
    path = tmp_path / "actions" / "dividends.csv"
    fh.save_payouts({"BIL": ser, "SPY": None}, path)
    first = pd.read_csv(path)
    assert len(first) == 2
    fh.save_payouts({"BIL": None, "SPY": None}, path)                         # every fetch failed: file untouched
    pd.testing.assert_frame_equal(pd.read_csv(path), first)
    old = pd.DataFrame({"date": ["2026-11-02", "2026-10-01"], "symbol": ["BIL", "SPY"], "amount": [0.25, 1.8]})
    old.to_csv(path, index=False)
    fh.save_payouts({"BIL": ser, "SPY": pd.Series(dtype=float)}, path)        # SPY came back empty: keeps its row
    out = pd.read_csv(path)
    assert out.to_dict("records") == [{"date": "2026-10-01", "symbol": "SPY", "amount": 1.8},
                                      {"date": "2026-11-02", "symbol": "BIL", "amount": 0.3},   # corrected amount
                                      {"date": "2026-12-21", "symbol": "BIL", "amount": 0.32}]


def test_implausible_payout_is_dropped_as_a_data_error(fh, capsys):
    idx = pd.DatetimeIndex(["2026-11-02", "2026-12-01"])
    df = pd.DataFrame({"Close": [91.0, 91.0], "Dividends": [0.30, 45.0]}, index=idx)   # $45 on a $91 fund: a typo
    ser = fh.payouts_in(df)
    assert list(ser.index.strftime("%Y-%m-%d")) == ["2026-11-02"]
    assert "data error" in capsys.readouterr().out


# ---- Exact tax on payouts (owner approved Dec 24, Control room P-20261223-7): payouts are ordinary income on their
# own; trading losses offset them only up to the yearly loss limit.
def _tax_cfg(**over):
    t = json.loads(json.dumps(config.arena()["tax"]))
    t.update(over)
    return t


def test_payout_with_no_trading_losses_taxes_as_before():
    # Old way: the payout was added to the short-term bucket. With gains (or nothing) beside it, same bill.
    for st, lt in ((0.0, 0.0), (5_000.0, 0.0), (12_000.0, 3_000.0), (40_000.0, -2_000.0)):
        new = taxes.estimate(st, lt, ordinary=800.0)
        old = taxes.estimate(st + 800.0, lt)
        assert new["total"] == pytest.approx(old["total"], abs=0.02), (st, lt)
    assert taxes.estimate(0.0, 0.0, ordinary=800.0)["total"] > 0


def test_no_payouts_is_exactly_the_old_estimate():
    for st, lt in ((0.0, 0.0), (5_000.0, 1_000.0), (-2_000.0, 0.0), (-50_000.0, 4_000.0), (300_000.0, 0.0)):
        a, b = taxes.estimate(st, lt), taxes.estimate(st, lt, ordinary=0.0)
        assert {k: v for k, v in a.items() if k != "ordinary"} == {k: v for k, v in b.items() if k != "ordinary"}


def test_payout_plus_short_term_loss_still_owes_tax_on_the_payout():
    limit = config.arena()["tax"]["capital_loss_limit"]
    pay = 10_000.0
    # A $20,000 trading loss: the old shortcut netted it all against the payout (a tax saving). Now only the yearly
    # loss limit offsets the payout; the rest carries forward.
    t = taxes.estimate(-20_000.0, 0.0, ordinary=pay)
    assert t["total"] == pytest.approx(taxes.estimate(0.0, 0.0, ordinary=pay - limit)["total"], abs=0.02)
    assert t["total"] > 0 > taxes.estimate(-20_000.0 + pay, 0.0)["total"]
    assert t["carryforward"] == pytest.approx(20_000.0 - limit)
    # A loss under the limit offsets the payout dollar for dollar, as before.
    assert taxes.estimate(-1_000.0, 0.0, ordinary=pay)["total"] == pytest.approx(
        taxes.estimate(pay - 1_000.0, 0.0)["total"], abs=0.02)


def test_payouts_are_investment_income_for_niit_and_state():
    t = _tax_cfg(base_magi=260_000, state="X", state_rates={"X": 0.05}, state_rate=0.05)
    # Over the NIIT threshold: the whole payout pays 3.8%, a trading loss can't reduce it.
    a = taxes.estimate(0.0, 0.0, t, ordinary=1_000.0)
    b = taxes.estimate(-20_000.0, 0.0, t, ordinary=1_000.0)
    assert a["niit"] == pytest.approx(38.0, abs=0.01) and b["niit"] == pytest.approx(38.0, abs=0.01)
    assert a["state"] == pytest.approx(50.0) and b["state"] == pytest.approx((1_000.0 - 3_000.0) * 0.05)
    # With gains too, NIIT and state tax the gains plus the payout.
    c = taxes.estimate(5_000.0, 0.0, t, ordinary=1_000.0)
    assert c["niit"] == pytest.approx(0.038 * 6_000, abs=0.01) and c["state"] == pytest.approx(300.0)


def test_after_tax_value_and_april_bill_keep_payouts_out_of_loss_netting():
    a = Account(100_000)
    a.trade("SPY", 100, 500.0, "2027-01-04T10:00:00", slip=0.0)
    a.trade("SPY", -100, 400.0, "2027-01-05T10:00:00", slip=0.0)   # about a $10,000 short-term loss
    a.payout("BIL", 1_000.0, 5.0, "2027-01-06", "2027-01-06T00:05:00")   # $5,000 payout
    st, lt = a.realized_by_year(2027)
    assert st < -9_000 and a.payouts_by_year(2027) == pytest.approx(5_000.0) and a.payouts_by_year(2026) == 0.0
    limit = config.arena()["tax"]["capital_loss_limit"]
    want = taxes.estimate(0.0, 0.0, ordinary=5_000.0 - limit)["total"]
    assert a.tax_estimate(2027, liquidate=False)["total"] == pytest.approx(want, abs=0.02) and want > 0
    at, t = backtest.after_tax_value(a)
    assert t["total"] == pytest.approx(want, abs=0.02) and t["ordinary"] == pytest.approx(5_000.0)
    assert at == pytest.approx(a.equity() - want, abs=0.02)
