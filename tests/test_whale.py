import numpy as np
import pandas as pd

from arena import strategies
from arena.data import Panel


def _panel(days, tickers):
    idx = pd.bdate_range("2024-01-02", periods=days)
    close = pd.DataFrame({t: np.full(days, 50.0) for t in tickers}, index=idx)
    vol = pd.DataFrame({t: np.full(days, 1e6) for t in tickers}, index=idx)
    return Panel(open=close, high=close, low=close, close=close, volume=vol)


def test_whale_picks_clusters_by_filing_date_and_refreshes_monthly(monkeypatch):
    panel = _panel(40, ["AAA", "BBB", "SPY"])   # Jan 2 to Feb 26
    df = pd.DataFrame([
        ("2024-01-05", "AAA", "1", 700_000), ("2024-01-10", "AAA", "2", 400_000),   # cluster: 2 insiders, $1.1M
        ("2024-01-08", "BBB", "3", 5_000_000),                                     # one insider only: no cluster
        ("2024-02-20", "BBB", "4", 900_000), ("2024-02-21", "BBB", "5", 900_000),   # filed after Feb's refresh
    ], columns=["filed", "ticker", "owner", "value"])
    df["filed"] = pd.to_datetime(df["filed"])
    monkeypatch.setattr(strategies, "_PURCHASES", df)
    p = {"type": "insider", "top_n": 4, "fallback": "SPY", "min_dollar_volume": 1e6}
    t = strategies.insider_targets(panel, p)
    jan, feb = t[0], t[25]                       # Jan 2 (nothing filed yet), first trading day of Feb
    assert jan == {"SPY": 0.99}
    assert set(feb) == {"AAA", "SPY"} and abs(feb["AAA"] - 0.25) < 1e-9
    assert t[26] == feb                          # held all month, no daily churn
    assert "BBB" not in t[-1]                    # Feb 20-21 cluster waits for the March refresh
