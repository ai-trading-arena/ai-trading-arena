"""League stop tracker (backlog L10): what each stop that fired did, saved or cost, from the account's own trades."""
from arena import site


def test_stop_saved_and_cost():
    trades = [
        {"time": "2027-01-04T09:45:00-05:00", "sym": "MRNA", "side": "BUY", "qty": 100, "price": 50.0, "reason": "entry"},
        {"time": "2027-01-10T10:00:00-05:00", "sym": "MRNA", "side": "SELL", "qty": 100, "price": 42.0, "reason": "trailing stop 15%"},
        {"time": "2027-01-05T09:45:00-05:00", "sym": "COST", "side": "BUY", "qty": 10, "price": 900.0, "reason": "entry"},
        {"time": "2027-01-12T10:00:00-05:00", "sym": "COST", "side": "SELL", "qty": 10, "price": 760.0, "reason": "trailing stop 15%"},
        {"time": "2027-02-01T09:45:00-05:00", "sym": "COST", "side": "BUY", "qty": 10, "price": 800.0, "reason": "rebalance"},
        {"time": "2027-01-15T10:00:00-05:00", "sym": "TSLA", "side": "COVER", "qty": 20, "price": 300.0, "reason": "short stop 10% above where it sold"},
    ]
    out = {x["sym"]: x for x in site.stop_tracker(trades, closes={"MRNA": 35.0, "TSLA": 250.0})}
    assert out["MRNA"] == {"sym": "MRNA", "day": "2027-01-10", "price": 42.0, "later": 35.0, "how": "now", "saved": 700.0, "short": False}
    assert out["COST"]["how"] == "bought back" and out["COST"]["saved"] == -400.0     # it came back higher: the stop cost
    assert out["TSLA"]["saved"] == -1000.0          # a short bought back at 300 that later fell to 250 cost the short


def test_no_stops_and_missing_price():
    assert site.stop_tracker([{"time": "t", "sym": "SPY", "side": "BUY", "qty": 1, "price": 1.0, "reason": "entry"}]) == []
    assert site.stop_tracker([{"time": "2027-01-10", "sym": "QX", "side": "SELL", "qty": 1, "price": 5.0, "reason": "stop 15% below purchase"}],
                             closes={}) == []


def test_week_moves():
    import pandas as pd
    df = pd.DataFrame({"SPY": [100, 101, 102, 103, 104, 105], "QX": [10, 10, 20, 20, 20, 20]})
    out = site.week_moves(["SPY", "QX", "NONE"], {"SPY": 110.0, "QX": 25.0, "NONE": 1.0}, closes=df)
    assert out == {"SPY": round(110 / 101 - 1, 4), "QX": 1.5}
    assert site.week_moves([], {}) == {}
