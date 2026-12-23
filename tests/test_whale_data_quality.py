"""Whale Watcher data quality (Dec 23): filer typos, missing tickers, footnoted Form 4 values, and prices for
this month's new clusters. Every company, ticker and person here is made up."""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_insiders as fi  # noqa: E402

from arena import strategies  # noqa: E402
from arena.data import Panel  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "insiders"
P = {"type": "insider", "top_n": 8, "fallback": "SPY", "min_insiders": 3, "min_usd": 1e6, "min_price": 5,
     "min_dollar_volume": 2e7, "lookback_days": 30}


def _rows(rows):
    df = pd.DataFrame(rows, columns=["filed", "ticker", "owner", "value"])
    df["filed"] = pd.to_datetime(df["filed"])
    return df


def _cluster(ticker, values, filed="2026-12-10", start=0):
    return [(filed, ticker, f"{ticker}-{start + k}", v) for k, v in enumerate(values)]


def test_implausible_purchases_flags_typos_and_non_tickers():
    df = pd.DataFrame({
        "ticker": ["QXAA", "NONE", None, "", "N/A", "qxbb", "QXCC", "QXDD", "QXEE", "QXFF", "TOOLONGXX"],
        "value": [2e6, 2e6, 2e6, 2e6, 2e6, 2e6, 1.04e11, 5e5, 9e5, 0, 2e6],
        "price": [20, 20, 20, 20, 20, 20, 20, 2.5e6, 10, 10, 20],
        "shares_out": [1e7, 1e7, 1e7, 1e7, 1e7, 1e7, 1e7, 1e7, 5e4, 1e7, 1e7],
    })
    bad = strategies.implausible_purchases(df).tolist()
    # ok, NONE, blank x2, N/A, lower case is fine, > $5B, > $1M a share, 90k shares of 50k, zero, bad symbol
    assert bad == [False, True, True, True, True, False, True, True, True, True, True]
    # files without the extra columns still work
    assert strategies.implausible_purchases(df[["ticker", "value"]]).tolist()[6] is True


def test_whale_picks_never_driven_by_typos_or_missing_tickers():
    rows = (_cluster("QXAA", [600_000, 500_000, 400_000])          # real cluster: $1.5M from 3 buyers
            + _cluster("QXBB", [200_000, 200_000, 1.04e11])          # typo: "bought" $104B, really $400k
            + _cluster("NONE", [3e6, 3e6, 3e6, 3e6])                 # private company
            + _cluster("QXCC", [150_000, 150_000, 9e8])              # one filing = 18 days of trading
            + [("2026-12-11", None, "QXX-1", 4e6), ("2026-12-11", None, "QXX-2", 4e6), ("2026-12-11", None, "QXX-3", 4e6)])
    df = _rows(rows)
    names = ["QXAA", "QXBB", "QXCC", "NONE"]
    close = pd.Series(50.0, index=names)
    adv = pd.Series({"QXAA": 3e7, "QXBB": 3e7, "QXCC": 5e7, "NONE": 1e9})
    assert strategies.whale_picks(df, close, adv, pd.Timestamp("2026-12-15"), P) == ["QXAA"]
    # the same $900M filing in a stock that trades $200M a day is plausible and counts
    adv["QXCC"] = 2e8
    assert strategies.whale_picks(df, close, adv, pd.Timestamp("2026-12-15"), P) == ["QXCC", "QXAA"]


def test_insider_purchases_drops_bad_rows_on_load(tmp_path, monkeypatch):
    from arena import data
    pd.DataFrame([("2026-12-01", "QXAA", "1", "Director", 2e6), ("2026-12-01", "NONE", "2", "Director", 2e6),
                  ("2026-12-01", "NA", "3", "Director", 2e6), ("2026-12-01", "QXBB", "4", "Officer", 1.04e11)],
                 columns=strategies.INSIDER_BASE_COLUMNS).to_csv(tmp_path / "recent.csv.gz", index=False)
    monkeypatch.setattr(data, "INSIDER_DIR", tmp_path)
    monkeypatch.setattr(strategies, "_PURCHASES", None)
    try:
        assert strategies.insider_purchases()["ticker"].tolist() == ["QXAA"]
    finally:
        strategies._PURCHASES = None


def test_form4_reads_footnoted_values_and_commas():
    text = (FIX / "form4_test_corp.txt").read_text()
    text = text.replace("<transactionPricePerShare><value>20.00</value></transactionPricePerShare>",
                        '<transactionPricePerShare>\n <value>20.00</value>\n <footnoteId id="F1"/>\n</transactionPricePerShare>')
    text = text.replace("<transactionShares><value>3000</value></transactionShares>",
                        '<transactionShares><value>3,000</value><footnoteId id="F2"/></transactionShares>')
    row = fi.parse_form4(text, "2024-01-19")
    assert row["value"] == 84_000.0 and row["price"] == 21.0   # both purchases counted, as without footnotes
    # a price that is only a footnote (no value) is skipped, not read as zero
    only_note = text.replace("<value>24.00</value>", "")
    assert fi.parse_form4(only_note, "2024-01-19")["value"] == 60_000.0


def test_form4_no_ticker_and_typo_rows_are_left_out():
    text = (FIX / "form4_test_corp.txt").read_text()
    assert fi.parse_form4(text.replace(">TSTC<", ">NONE<"), "2024-01-19") is None
    assert fi.parse_form4(text.replace(">TSTC<", "><"), "2024-01-19") is None
    big = fi.parse_form4(text.replace("<value>3000</value>", "<value>3000000000</value>"), "2024-01-19")
    out = fi.drop_implausible(pd.DataFrame([big], columns=fi.COLUMNS), "test")
    assert out.empty and fi.DROPPED["test"] == 1


def test_refetched_filing_replaces_its_old_copy():
    old = pd.DataFrame([("2026-12-01", "QXAA", "0000000001", "Director", 60_000.0),
                        ("2026-12-01", "QXBB", "0000000002", "Officer", 10_000.0)], columns=fi.BASE_COLUMNS)
    new = pd.DataFrame([("2026-12-01", "QXAA", "0000000001", "Director", 84_000.0)], columns=fi.BASE_COLUMNS)
    out = fi.merge_recent(old, new)
    assert sorted(zip(out["ticker"], out["value"])) == [("QXAA", 84_000.0), ("QXBB", 10_000.0)]
    assert list(out.columns) == fi.COLUMNS


def test_rebuild_fetches_prices_for_daily_feed_clusters(tmp_path, monkeypatch):
    (tmp_path / "data" / "insiders").mkdir(parents=True)
    pd.DataFrame(_cluster("QXNEW", [700_000, 600_000]) + _cluster("QXBIG", [1e11, 1e3]),
                 columns=["filed", "ticker", "owner", "value"]).to_csv(tmp_path / "data/insiders/recent.csv.gz", index=False)
    monkeypatch.setattr(fi, "ROOT", tmp_path)
    quarterly = pd.DataFrame(_cluster("QXOLD", [800_000, 900_000], filed="2025-03-03"), columns=["filed", "ticker", "owner", "value"])
    assert fi.price_tickers(quarterly.reindex(columns=fi.COLUMNS)) == ["QXNEW", "QXOLD"]   # not the typo


def _panel(idx, tickers):
    close = pd.DataFrame({t: np.full(len(idx), 50.0) for t in tickers}, index=idx)
    vol = pd.DataFrame({t: np.full(len(idx), 1e6) for t in tickers}, index=idx)
    return Panel(open=close, high=close, low=close, close=close, volume=vol)


def test_live_tick_decides_new_month_on_its_first_day(monkeypatch):
    # History through Dec 31; the tick runs on Jan 4, the first trading day of January.
    panel = _panel(pd.bdate_range("2026-11-02", "2026-12-31"), ["QXDEC", "QXJAN", "SPY"])
    df = _rows(_cluster("QXDEC", [600_000, 600_000, 600_000], filed="2026-11-20")
               + _cluster("QXJAN", [600_000, 600_000, 600_000], filed="2026-12-22"))
    monkeypatch.setattr(strategies, "_PURCHASES", df)
    p = dict(P, min_dollar_volume=1e6)
    old_way = strategies._insider_latest(panel, p)                      # December's picks (decided Dec 1)
    assert set(old_way) == {"QXDEC", "SPY"}
    assert strategies._insider_latest(panel, p, date(2026, 12, 31)) == old_way   # same month: unchanged
    jan = strategies._insider_latest(panel, p, date(2027, 1, 4))
    assert set(jan) == {"QXJAN", "SPY"}                                 # January's picks on day one
    from arena import live
    assert live._strategy_targets(panel, p, date(2027, 1, 4)) == jan
    assert live._strategy_targets(panel, p) == old_way


def test_one_day_price_gap_does_not_drop_a_pick():
    import pandas as pd
    from arena import strategies
    idx = pd.date_range("2026-12-15", periods=6, freq="B")
    close = pd.DataFrame({"QXA": [10, 10, 10, 10, 10, None], "QXB": [20] * 6}, index=idx, dtype=float)
    row = strategies._recent_rows(close).iloc[-1]
    assert row["QXA"] == 10 and row["QXB"] == 20
    far = pd.DataFrame({"QXA": [10] + [None] * 7}, index=pd.date_range("2026-12-01", periods=8, freq="B"), dtype=float)
    assert pd.isna(strategies._recent_rows(far).iloc[-1]["QXA"])        # more than 5 days stale: not a price
