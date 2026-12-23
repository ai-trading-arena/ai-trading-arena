"""Nightly price download: fill a stock day the full history left out (Dec 23, 2026)."""
import importlib.util
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def fh(monkeypatch):
    pytest.importorskip("yfinance")
    spec = importlib.util.spec_from_file_location("fetch_history", ROOT / "scripts" / "fetch_history.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _bars(days):
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d in days])
    return pd.DataFrame({"Open": 1.0, "High": 1.0, "Low": 1.0, "Close": [float(i + 1) for i in range(len(days))],
                         "Volume": 10}, index=idx)


def test_last_closed_day(fh):
    et = fh.cal.ET
    assert str(fh.last_closed_day(datetime(2026, 12, 23, 4, 0, tzinfo=et))) == "2026-12-22"
    assert str(fh.last_closed_day(datetime(2026, 12, 22, 16, 30, tzinfo=et))) == "2026-12-21"   # under an hour
    assert str(fh.last_closed_day(datetime(2026, 12, 26, 12, 0, tzinfo=et))) == "2026-12-24"   # Christmas, early close


def test_fill_adds_only_missing_finished_days(fh, monkeypatch):
    full = _bars(["2026-12-18", "2026-12-21"])
    short = _bars(["2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"])
    short.index = short.index.tz_localize("America/New_York")
    monkeypatch.setattr(fh.yf, "Ticker", lambda s: type("T", (), {"history": lambda self, **k: short})())
    out = fh.fill_recent("SPY", full, datetime(2026, 12, 23, 4, 0, tzinfo=fh.cal.ET))
    assert [d.strftime("%Y-%m-%d") for d in out.index] == ["2026-12-18", "2026-12-21", "2026-12-22"]   # not the 23rd


def test_fill_leaves_current_history_alone(fh, monkeypatch):
    full = _bars(["2026-12-21", "2026-12-22"])
    monkeypatch.setattr(fh.yf, "Ticker", lambda s: (_ for _ in ()).throw(AssertionError("no extra call")))
    assert fh.fill_recent("SPY", full, datetime(2026, 12, 23, 4, 0, tzinfo=fh.cal.ET)) is full


def test_fill_survives_a_failed_short_history(fh, monkeypatch):
    full = _bars(["2026-12-21"])
    def boom(s):
        raise ConnectionError("down")
    monkeypatch.setattr(fh.yf, "Ticker", boom)
    assert fh.fill_recent("SPY", full, datetime(2026, 12, 23, 4, 0, tzinfo=fh.cal.ET)) is full


class _Resp:
    def __init__(self, code, js):
        self.status_code, self._js = code, js

    def json(self):
        return self._js


def test_alpaca_fills_a_day_yahoo_is_missing(fh, monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "s")
    calls = []

    def fake_get(url, headers=None, params=None, timeout=None):
        calls.append((url, params["feed"]))
        assert "/v2/stocks/bars" in url and "/orders" not in url
        if params["feed"] == "sip":
            return _Resp(403, {})
        bar = {"t": "2026-12-22T05:00:00Z", "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 100}
        return _Resp(200, {"bars": {"SPY": [bar], "QQQ": [bar]}, "next_page_token": None})
    import arena.safety
    monkeypatch.setattr(arena.safety, "safe_get", fake_get)
    frames = {"SPY": _bars(["2026-12-18", "2026-12-21"]), "QQQ": _bars(["2026-12-21", "2026-12-22"]),
              "BTC-USD": _bars(["2026-12-21"])}
    fh.fill_from_alpaca(frames, datetime(2026, 12, 23, 4, 0, tzinfo=fh.cal.ET))
    assert frames["SPY"].index[-1].strftime("%Y-%m-%d") == "2026-12-22" and frames["SPY"]["Close"].iloc[-1] == 1.5
    assert len(frames["QQQ"]) == 2 and len(frames["BTC-USD"]) == 1      # current stock and crypto untouched
    assert [f for _, f in calls] == ["sip", "iex"]


def test_alpaca_skipped_without_keys(fh, monkeypatch):
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    monkeypatch.delenv("ALPACA_SECRET_KEY", raising=False)
    frames = {"SPY": _bars(["2026-12-21"])}
    fh.fill_from_alpaca(frames, datetime(2026, 12, 23, 4, 0, tzinfo=fh.cal.ET))
    assert len(frames["SPY"]) == 1
