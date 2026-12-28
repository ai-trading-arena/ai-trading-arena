"""A fully invested account that isn't asked to borrow never borrows (bug seen Dec 26-28: League recipes at 100%
showed "Borrowing $35 on margin", because each buy is sized on equity and then pays the spread and fees)."""
from arena.broker import Account

T = "2027-01-04T10:00:00"
PRICES = {"SPY": 500.0, "QQQ": 400.0, "GLD": 200.0, "AAPL": 190.0, "NVDA": 130.0}


def test_hundred_percent_recipe_keeps_cash_at_or_above_zero():
    a = Account(100000)
    a.rebalance({"SPY": 0.25, "QQQ": 0.25, "GLD": 0.2, "AAPL": 0.15, "NVDA": 0.15}, PRICES, T, band=0.0)
    assert a.cash >= 0 and a.borrowed(PRICES) == 0
    assert a.cash < 1000                                   # still about fully invested


def test_asking_for_more_than_100_percent_still_borrows():
    a = Account(100000)
    a.rebalance({"SPY": 0.8, "QQQ": 0.5}, PRICES, T, band=0.0)
    assert a.borrowed(PRICES) > 20000                      # leverage on purpose is unchanged
