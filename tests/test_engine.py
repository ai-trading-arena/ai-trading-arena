import json
import os

from arena import config, taxes
from arena.broker import Account


def setup_module():
    os.environ.pop("TAX_PROFILE", None)
    config.arena.cache_clear()


def test_bracket_math():
    b = [[100, 0.1], [None, 0.2]]
    assert taxes.bracket_tax(50, b) == 5
    assert abs(taxes.bracket_tax(150, b) - 20) < 1e-9


def test_buy_sell_costs_and_gain():
    a = Account(100000)
    a.trade("SPY", 100, 500.0, "2027-01-04T10:00:00")
    assert a.cash < 100000 - 50000            # paid slippage
    a.trade("SPY", -100, 510.0, "2027-01-05T10:00:00")
    st, lt = a.realized_by_year(2027)
    assert 0 < st < 1000                     # gain minus slippage and fees
    assert a.s["costs"]["sec_fee"] > 0 and a.s["costs"]["finra_taf"] > 0


def test_wash_sale_defers_loss():
    a = Account(100000)
    a.trade("QQQ", 10, 400.0, "2027-01-04T10:00:00", slip=0.0)
    a.trade("QQQ", -10, 380.0, "2027-01-05T10:00:00", slip=0.0)
    a.trade("QQQ", 10, 385.0, "2027-01-10T10:00:00", slip=0.0)
    st, _ = a.realized_by_year(2027)
    assert abs(st) < 1.0                     # loss disallowed...
    assert a.s["lots"]["QQQ"][0]["cost"] > 395  # ...and added to the new basis


def test_leveraged_etf_margin_limits():
    a = Account(100000)
    a.rebalance({"TQQQ": 3.0}, {"TQQQ": 50.0}, "2027-01-04T10:00:00", band=0.0)
    # FINRA 4210: 3x ETF needs 75% margin, so at most ~1.33x equity can be held.
    assert a.market_value({"TQQQ": 50.0})["TQQQ"] <= 100000 / 0.75 + 1


def test_crypto_is_cash_only():
    a = Account(10000)
    a.rebalance({"BTC-USD": 2.0}, {"BTC-USD": 50000.0}, "2027-01-04T10:00:00", band=0.0)
    assert a.cash >= -1


def test_margin_call_forces_sales():
    a = Account(100000)
    a.rebalance({"SPY": 1.9}, {"SPY": 500.0}, "2027-01-04T10:00:00", band=0.0)
    fills = a.enforce_margin({"SPY": 300.0}, "2027-01-05T10:00:00")
    assert fills and all(f["reason"] == "margin call" for f in fills)


def test_parallel_backtest_windows_match_serial(monkeypatch):
    import json
    from arena import config
    from arena.backtest import Sim, windows
    from arena.data import load_panel
    sim = Sim(load_panel(), config.strategies()["steady"])
    monkeypatch.setenv("ARENA_WORKERS", "1")
    a = windows(sim, 125000, 1e5, step=40)
    monkeypatch.setenv("ARENA_WORKERS", "4")
    b = windows(sim, 125000, 1e5, step=10)
    monkeypatch.setenv("ARENA_WORKERS", "1")
    c = windows(sim, 125000, 1e5, step=10)
    assert a["n"] > 0 and json.dumps(b, sort_keys=True) == json.dumps(c, sort_keys=True)


def test_goal_odds_use_the_bots_official_season():
    from datetime import datetime
    from arena import calendar as cal
    from arena.odds import odds_season
    for when in (datetime(2026, 12, 21, 12, 0), datetime(2027, 1, 10, 12, 0)):     # during the practice runs, mid-season
        assert odds_season(when.replace(tzinfo=cal.ET))["id"] == "season-1"


def test_state_schema_version():
    """Saved accounts carry a format version; old unversioned ones load and are tagged; newer ones are refused."""
    import pytest
    from arena.broker import SCHEMA, Account
    assert Account(1000).to_dict()["schema"] == SCHEMA
    old = Account(1000).to_dict()
    old.pop("schema")
    assert Account(state=old).to_dict()["schema"] == SCHEMA
    with pytest.raises(ValueError):
        Account(state={**old, "schema": SCHEMA + 1})


def test_stress_estimate():
    """An all-S&P 500 account moves with the market; cash doesn't; an option can't lose more than it's worth."""
    from arena import site
    from arena.broker import Account
    a = Account(100_000)
    a.s["lots"]["SPY"] = [{"qty": 100.0, "cost": 500.0, "date": "2026-12-01"}]
    a.s["cash"] = 50_000.0
    a.s["last_prices"]["SPY"] = 500.0
    r = site.stress(a)
    assert abs(r["dollars"] + 5000) < 1 and abs(r["pct"] + 0.05) < 0.001
    a.s["lots"]["SPY 2027-12-17 C 900"] = [{"qty": 1000.0, "cost": 1.0, "date": "2026-12-01"}]
    a.s["last_prices"]["SPY 2027-12-17 C 900"] = 0.5
    assert site.stress(a)["dollars"] >= -5000 - 500 - 1


def test_streak(tmp_path, monkeypatch):
    """Current run of up or down days, ignoring flat days."""
    import json
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    from arena import site, store
    vals = [100000, 101000, 100000, 99000, 99000, 98000]
    store.append("s", "b", "equity", [{"t": f"2027-01-0{i + 4}T15:00:00-05:00", "after_tax": v} for i, v in enumerate(vals)])
    assert site._streak("s", "b") == {"dir": "down", "days": 3}
    # A small real down day (0.2%) breaks an up streak; a flat day (under 0.01%) is skipped.
    vals = [100000, 101000, 100800, 101500, 101504, 102200]
    store.append("s", "c", "equity", [{"t": f"2027-01-0{i + 4}T15:00:00-05:00", "after_tax": v} for i, v in enumerate(vals)])
    assert site._streak("s", "c") == {"dir": "up", "days": 2}


def test_intraday_low_stop_fills_at_stop_level_research_only():
    """backtest --intraday-stops: a day low through the stop sells at the stop level; off by default."""
    from arena.broker import Account
    a = Account(100_000)
    a.trade("SPY", 100, 500.0, "2027-01-04T09:30:00")
    a.mark({"SPY": 500.0}, "2027-01-04T16:00:00")
    assert not a.check_stops({"SPY": 495.0}, 0.10, "2027-01-05T09:30:00")                       # open: no stop
    assert not a.check_stops({"SPY": 495.0}, 0.10, "2027-01-05T12:00:00", lows={"SPY": 455.0})  # low above 450
    fills = a.check_stops({"SPY": 495.0}, 0.10, "2027-01-05T12:00:00", lows={"SPY": 440.0})
    assert len(fills) == 1 and a.qty("SPY") == 0
    t = a.s["trades"][-1]
    assert t["ref"] == 450.0 and t["price"] < 450.0 and "intraday low" in t["reason"]


def test_rebalance_order_never_depends_on_set_order():
    """Equal changes (equal-weight picks) tie; the symbol breaks the tie, so a run's trades come out in the same
    order whatever PYTHONHASHSEED is (repeatable backtests and live updates, Dec 22). Here the buying power runs
    out partway through, so the order also decides which buy gets cut."""
    import subprocess
    import sys
    code = ("from arena.broker import Account\n"
            "a = Account(100000.0)\n"
            "px = {s: 100.0 for s in ('XLK', 'XLE', 'XLF', 'XLV', 'XLI', 'XLU')}\n"
            "a.rebalance({s: 0.3 for s in px}, px, '2027-01-04T10:00:00', band=0.0)\n"
            "import json\n"
            "print(json.dumps([[t['sym'], t['qty']] for t in a.s['trades']]))\n")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    outs = {subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=True,
                           env={**os.environ, "PYTHONHASHSEED": str(seed)}).stdout for seed in (1, 2, 3, 4)}
    assert len(outs) == 1, outs
    syms = [s for s, _ in json.loads(outs.pop())]
    assert syms == sorted(syms)


def test_goal_odds_check_stops_at_the_day_low():
    """Published goal odds replay bots with a stop using the day low (the live tick checks every 15 minutes), so on
    a fund that dips hard during the day and recovers by the close, a bot with a stop gets odds no higher than with
    the open-only check; a bot without a stop is replayed as before (research/11-intraday-stops.md, Dec 22)."""
    import numpy as np
    import pandas as pd
    from arena import odds
    from arena.data import Panel
    days = pd.bdate_range("2020-01-02", periods=300)
    spy = 100 * 1.003 ** np.arange(300)                         # steady climb, open = close
    low = spy * np.where(np.arange(300) % 7 == 3, 0.85, 0.995)   # a 15% dip inside every 7th day
    frame = lambda a, b: pd.DataFrame({"SPY": a, "BIL": b}, index=days)
    bil = np.full(300, 90.0)
    panel = Panel(frame(spy, bil), frame(spy, bil), frame(low, bil), frame(spy, bil), frame(np.full(300, 1e8), np.full(300, 1e8)))
    p = {"type": "buy_hold", "holdings": {"SPY": 0.995}, "trailing_stop": 0.10, "rebalance_band": 1.0}
    with_stop = odds.goal_odds(panel, p, None, 1.04, 20, step=3)
    assert with_stop["intraday_stops"] and with_stop["n"] > 0
    open_only = odds.goal_odds(panel, p, None, 1.04, 20, step=3, intraday=False)
    assert with_stop["p"] <= open_only["p"] and with_stop["p"] < open_only["p"]   # no higher; here strictly lower
    no_stop = odds.goal_odds(panel, {**p, "trailing_stop": 1.0}, None, 1.04, 20, step=3)
    assert not no_stop["intraday_stops"] and no_stop["p"] == open_only["p"]


def test_turn_of_month_days_and_tilt():
    """Research 06 knob (off by default): last trading day of a month and the first three of the next."""
    import pandas as pd
    from arena.strategies import _turn_of_month, _tom_tilt
    dates = pd.bdate_range("2026-01-26", "2026-02-10")
    flags = dict(zip([d.strftime("%m-%d") for d in dates], _turn_of_month(dates, {})))
    assert flags["01-30"] and flags["02-02"] and flags["02-04"]
    assert not flags["01-29"] and not flags["02-05"]
    out = _tom_tilt({"SPY": 0.5, "TLT": 0.4, "BIL": 0.09}, {"tom_scale": 1.5, "max_gross": 1.95, "max_weight": 0.6})
    assert out["SPY"] == 0.6 and abs(out["TLT"] - 0.6) < 1e-9 and "BIL" not in out


def test_crypto_sleeve_knob_is_off_by_default():
    """Research 07: Moonshot's crypto sleeve only exists when `crypto_sleeve` is set."""
    from arena import config
    assert "crypto_sleeve" not in config.strategies()["moonshot"]


def test_trend_band_holds_through_small_dips():
    """Research 15 knob (off by default): above the line plus the band to enter, below minus the band to leave."""
    import pandas as pd
    from arena.strategies import _banded_above
    idx = pd.bdate_range("2026-01-05", periods=6)
    c = pd.DataFrame({"X": [100, 103, 99, 101, 97, 103]}, index=idx, dtype=float)
    sma = pd.DataFrame({"X": [100.0] * 6}, index=idx)
    assert _banded_above(c, sma, 0.02)["X"].tolist() == [False, True, True, True, False, True]
