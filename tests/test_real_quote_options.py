"""Season 1 option rules (owner accepted Dec 28): real listed quotes only in live trading, fills at the ask and bid."""
from datetime import date

from arena import options as opt
from arena.broker import Account

C = "NUGT 2027-01-29 C 150"
TODAY = date(2027, 1, 6)


def test_marks_from_real_quotes_last_quote_then_intrinsic():
    last = {}
    m, tr, lab = opt.real_quote_marks({C}, {C: (2.0, 2.4)}, last, {"NUGT": 140.0}, TODAY)
    assert m[C] == 2.2 and tr == {C: 2.2} and lab[C] == "market" and last[C]["day"] == "2027-01-06"
    # No quote the next trading day: last real quote, not tradable.
    m, tr, lab = opt.real_quote_marks({C}, {}, last, {"NUGT": 140.0}, date(2027, 1, 7))
    assert m[C] == 2.2 and tr == {} and lab[C] == "last quote"
    # Three trading days later (Fri Jan 8 counted, then Mon Jan 11): intrinsic value.
    m, tr, lab = opt.real_quote_marks({C}, {}, last, {"NUGT": 155.0}, date(2027, 1, 11))
    assert lab[C] == "intrinsic" and m[C] == 5.0


def test_wide_spread_is_no_quote_and_never_the_model():
    m, tr, lab = opt.real_quote_marks({C}, {C: (1.0, 2.0)}, {}, {"NUGT": 140.0}, TODAY)   # spread 67% of the mid
    assert tr == {} and lab[C] == "intrinsic" and m[C] == 0.0
    assert opt.market_prices({C: (1.0, 1.4)}, [C]) == {C: 1.2}                            # 33%: under the 50% limit


def test_fills_at_the_ask_and_the_bid():
    a = Account(100000)
    a.quotes_now = {C: (2.0, 2.4)}
    buy = a.trade(C, 100, 2.2, "2027-01-06T10:00:00-05:00", "entry")
    assert buy["price"] == 2.4 and buy["ref"] == 2.2
    sell = a.trade(C, -100, 2.2, "2027-01-07T10:00:00-05:00", "exit")
    assert sell["price"] == 2.0
