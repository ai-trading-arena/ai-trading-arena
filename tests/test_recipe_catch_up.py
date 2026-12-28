"""A League recipe's holding with no live price at the 9:45 decision is bought at a later market-hours update once it
has one (Dec 28: Do Better's LVMH and Goody Two Shoes' Vestas waited in cash for the next monthly rebalance)."""
from datetime import datetime
from types import SimpleNamespace

from arena import calendar as cal, live
from arena.broker import Account

PX = {"SPY": 500.0, "QQQ": 400.0, "VWDRY": 7.0, "LVMUY": 140.0}


def _tick(h, m, regular=True):
    now = datetime(2027, 1, 4, h, m, tzinfo=cal.ET)
    return SimpleNamespace(regular=regular, now=now, ts=now.isoformat(), today=now.date().isoformat())


def _decided(missing=("VWDRY",)):
    a = Account(100000)
    tgt = {"SPY": 0.5, "QQQ": 0.4, "VWDRY": 0.1}
    a.rebalance({k: w for k, w in tgt.items() if k not in missing}, PX, "2027-01-04T09:45:00-05:00", band=0.0)
    a.s["last_targets"], a.s["last_decision"] = tgt, "2027-01-04"
    return a


def test_missing_holding_is_bought_once_it_has_a_price():
    a = _decided()
    spy, cash = a.long_qty("SPY"), a.cash
    assert live.catch_up(_tick(10, 30), a, {"type": "recipe"}, PX, {}) == 1
    assert a.long_qty("VWDRY") * 7.0 > 9000 and a.long_qty("SPY") == spy     # bought; nothing else traded
    assert 0 <= a.cash < cash and a.borrowed(PX) == 0
    assert live.catch_up(_tick(10, 45), a, {"type": "recipe"}, PX, {}) == 0   # done: nothing more to buy


def test_no_catch_up_without_a_price_before_the_decision_or_for_bots():
    a = _decided()
    assert live.catch_up(_tick(10, 30), a, {"type": "recipe"}, {k: v for k, v in PX.items() if k != "VWDRY"}, {}) == 0
    assert live.catch_up(_tick(9, 40), a, {"type": "recipe"}, PX, {}) == 0
    assert live.catch_up(_tick(20, 0, regular=False), a, {"type": "recipe"}, PX, {}) == 0
    assert live.catch_up(_tick(10, 30), a, {"type": "momentum"}, PX, {}) == 0


def test_a_stopped_or_parked_holding_is_not_bought_back():
    for key in ("stopped", "parked"):
        a = _decided()
        a.s[key] = {"VWDRY": "2027-01-04"}
        assert live.catch_up(_tick(10, 30), a, {"type": "recipe"}, PX, {}) == 0 and a.long_qty("VWDRY") == 0
