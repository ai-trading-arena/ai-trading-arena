"""Backtest option fills cross the documented half-spread (owner, Dec 29): max(option_half_spread_pct,
option_min_half_spread per share) of the model price; live fills with a quote still use the real bid and ask."""
import pytest

from arena import config
from arena.broker import Account

OPT = "SPY 2027-06-18 C 600"
WHEN = "2027-01-05T15:00:00-05:00"


def _fees():
    f = config.arena()["fees"]
    return f["option_half_spread_pct"], f["option_min_half_spread"]


def test_buy_and_sell_cross_the_documented_half_spread():
    pct, floor = _fees()
    a = Account(100000)
    buy = a.trade(OPT, 100, 20.0, WHEN)
    assert buy["price"] == pytest.approx(20.0 * (1 + max(pct, floor / 20.0)))
    sell = a.trade(OPT, -100, 20.0, WHEN, forced=True)
    assert sell["price"] == pytest.approx(20.0 * (1 - max(pct, floor / 20.0)))


def test_cheap_option_pays_the_per_share_floor():
    pct, floor = _fees()
    a = Account(100000)
    f = a.trade(OPT, 1000, 0.50, WHEN)
    assert f["price"] == pytest.approx(0.50 + max(floor, 0.50 * pct))


def test_live_quote_still_wins():
    a = Account(100000)
    a.quotes_now = {OPT: (19.0, 21.5)}
    assert a.trade(OPT, 100, 20.0, WHEN)["price"] == pytest.approx(21.5)


def test_stock_slippage_unchanged():
    a = Account(100000)
    f = config.arena()["fees"]
    fill = a.trade("SPY", 10, 600.0, WHEN)["price"]
    assert fill == pytest.approx(600.0 * (1 + f["slippage_bps"]["etf"] / 1e4))


def test_option_weight_is_what_it_pays_including_the_spread():
    a = Account(100000)
    px = {"SPY": 600.0, OPT: 20.0}
    a.rebalance({OPT: 0.10}, px, WHEN, 0.01, options_cash_only=True)
    c = a.s["costs"]
    fees = sum(c.get(k, 0.0) for k in ("commission", "finra_taf", "sec_fee"))
    paid = 100000 - a.s["cash"] - fees          # premium plus the half-spread; fees are counted separately
    assert 9900 < paid <= 10000 + 1e-6
