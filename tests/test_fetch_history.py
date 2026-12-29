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
        bar = {"t": "2026-12-22T05:00:00Z", "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 100}
        return _Resp(200, {"bars": {"SPY": [bar], "QQQ": [bar]}, "next_page_token": None})
    import arena.safety
    monkeypatch.setattr(arena.safety, "safe_get", fake_get)
    frames = {"SPY": _bars(["2026-12-18", "2026-12-21"]), "QQQ": _bars(["2026-12-21", "2026-12-22"]),
              "BTC-USD": _bars(["2026-12-21"])}
    fh.fill_from_alpaca(frames, datetime(2026, 12, 23, 4, 0, tzinfo=fh.cal.ET))
    assert frames["SPY"].index[-1].strftime("%Y-%m-%d") == "2026-12-22" and frames["SPY"]["Close"].iloc[-1] == 1.5
    assert len(frames["QQQ"]) == 2 and len(frames["BTC-USD"]) == 1      # current stock and crypto untouched
    assert [f for _, f in calls] == ["sip"]


def test_alpaca_never_falls_back_to_iex_volume(fh, monkeypatch):
    """IEX volume is a sliver of the market's; a refused SIP request leaves Yahoo's prices alone."""
    _keys(monkeypatch)
    feeds = []

    def fake_get(url, headers=None, params=None, timeout=None):
        feeds.append(params["feed"])
        return _Resp(403, {})
    _stub(monkeypatch, fake_get)
    frames = {"SPY": _bars(["2026-12-18", "2026-12-21"])}
    fh.fill_from_alpaca(frames, datetime(2026, 12, 23, 4, 0, tzinfo=fh.cal.ET))
    assert len(frames["SPY"]) == 2 and feeds == ["sip"]


def test_alpaca_skipped_without_keys(fh, monkeypatch):
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    monkeypatch.delenv("ALPACA_SECRET_KEY", raising=False)
    frames = {"SPY": _bars(["2026-12-21"])}
    fh.fill_from_alpaca(frames, datetime(2026, 12, 23, 4, 0, tzinfo=fh.cal.ET))
    assert len(frames["SPY"]) == 1


# --- Alpaca first for the latest days (owner approved Dec 24, P-20261224-3) ---

NIGHT = (2026, 12, 23, 20, 40)    # the nightly's time on Dec 23 (New York): Dec 23 is the last finished day
DAYS = ["2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17",
        "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"]


def _keys(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "s")


def _stub(monkeypatch, fake_get):
    import arena.safety
    monkeypatch.setattr(arena.safety, "safe_get", fake_get)


def _abar(day, close, vol=500):
    # Alpaca stamps a daily bar at midnight New York time (05:00 UTC in winter)
    return {"t": f"{day}T05:00:00Z", "o": close, "h": close, "l": close, "c": close, "v": vol}


def _alpaca(monkeypatch, bars_by_sym, calls=None):
    def fake_get(url, headers=None, params=None, timeout=None):
        assert url == "https://data.alpaca.markets/v2/stocks/bars"
        assert params["feed"] == "sip" and params["adjustment"] == "split" and params["timeframe"] == "1Day"
        if calls is not None:
            calls.append(params)
        want = set(params["symbols"].split(","))
        return _Resp(200, {"bars": {k: v for k, v in bars_by_sym.items() if k in want}, "next_page_token": None})
    _stub(monkeypatch, fake_get)


def _now(fh, *t):
    return datetime(*(t or NIGHT), tzinfo=fh.cal.ET)


def test_recent_window_counts_trading_days(fh):
    start, end = fh.recent_window(10, _now(fh))
    assert (str(start), str(end)) == ("2026-12-10", "2026-12-23")
    start, end = fh.recent_window(2, _now(fh, 2026, 12, 26, 12, 0))     # Christmas skipped, half day counted
    assert (str(start), str(end)) == ("2026-12-23", "2026-12-24")


def test_alpaca_replaces_recent_yahoo_days_and_leaves_older_history(fh, monkeypatch):
    _keys(monkeypatch)
    calls = []
    _alpaca(monkeypatch, {"SPY": [_abar(d, 100.0 + i) for i, d in enumerate(DAYS[1:])]}, calls)
    yahoo = _bars(DAYS[:-1])                         # Yahoo is a day short (no Dec 23)
    old = yahoo.loc[:"2026-12-09"].copy()
    frames = {"SPY": yahoo, "BTC-USD": _bars(DAYS), "^VIX": _bars(DAYS)}
    out = fh.use_alpaca_recent(frames, _now(fh))
    spy = frames["SPY"]
    assert [d.strftime("%Y-%m-%d") for d in spy.index] == DAYS                    # Dec 23 added from Alpaca
    assert list(spy.loc["2026-12-10":, "Close"]) == [100.0 + i for i in range(10)]   # Alpaca's closes used
    assert list(spy.loc["2026-12-10":, "Volume"]) == [500] * 10                   # SIP volume, whole numbers
    pd.testing.assert_frame_equal(spy.loc[:"2026-12-09"], old)                     # history before untouched
    assert frames["BTC-USD"].equals(_bars(DAYS)) and frames["^VIX"].equals(_bars(DAYS))   # stay on Yahoo
    assert calls[0]["symbols"] == "SPY"                                           # no crypto or index asked
    assert out["alpaca"] == 1 and out["yahoo"] == 2 and str(out["start"]) == "2026-12-10"


def test_yahoo_backs_up_a_symbol_or_day_alpaca_lacks(fh, monkeypatch):
    _keys(monkeypatch)
    _alpaca(monkeypatch, {"SPY": [_abar(d, 50.0) for d in DAYS[1:] if d != "2026-12-15"]})   # no QQQ, no Dec 15
    frames = {"SPY": _bars(DAYS), "QQQ": _bars(DAYS)}
    fh.use_alpaca_recent(frames, _now(fh))
    assert frames["QQQ"].equals(_bars(DAYS))
    spy = frames["SPY"]
    assert len(spy) == len(DAYS) and spy.at[pd.Timestamp("2026-12-15"), "Close"] == 5.0    # Yahoo's day kept
    assert spy.at[pd.Timestamp("2026-12-16"), "Close"] == 50.0


@pytest.mark.parametrize("failure", ["http500", "raise", "nokeys"])
def test_yahoo_kept_whole_when_alpaca_fails(fh, monkeypatch, capsys, failure):
    if failure == "nokeys":
        monkeypatch.delenv("ALPACA_API_KEY", raising=False)
        monkeypatch.delenv("ALPACA_SECRET_KEY", raising=False)
    else:
        _keys(monkeypatch)

    def fake_get(url, headers=None, params=None, timeout=None):
        if failure == "raise":
            raise ConnectionError("down")
        return _Resp(500, {})
    _stub(monkeypatch, fake_get)
    frames = {"SPY": _bars(DAYS)}
    out = fh.use_alpaca_recent(frames, _now(fh))
    assert frames["SPY"].equals(_bars(DAYS)) and out["alpaca"] == 0 and out["yahoo"] == 1
    assert "prices: Alpaca 0 symbols for the last 10 days, Yahoo 1; 0 close differences" in capsys.readouterr().out


def test_close_difference_over_half_a_percent_warns(fh, monkeypatch, capsys):
    _keys(monkeypatch)
    yahoo = _bars(DAYS)
    yc = {d: float(yahoo.at[pd.Timestamp(d), "Close"]) for d in DAYS}
    bars = [_abar(d, yc[d] * (1.006 if d == "2026-12-22" else 1.004)) for d in DAYS[1:]]   # 0.6% off once, 0.4% else
    _alpaca(monkeypatch, {"SPY": bars})
    out = fh.use_alpaca_recent({"SPY": yahoo}, _now(fh))
    text = capsys.readouterr().out
    warn = [ln for ln in text.splitlines() if ln.startswith("::warning::")]
    assert out["diffs"] == 1 and len(warn) == 1
    assert "SPY 2026-12-22 Alpaca 10.06 Yahoo 10.00" in warn[0]
    assert "prices: Alpaca 1 symbols for the last 10 days, Yahoo 0; 1 close differences over 0.5%" in text


def test_no_partial_day_from_either_source(fh, monkeypatch):
    """A dispatch at noon on the Dec 24 half day (close 1 PM): neither Yahoo's nor Alpaca's unfinished Dec 24 bar
    is written; after 2 PM it is a finished day."""
    _keys(monkeypatch)
    calls = []
    days = DAYS + ["2026-12-24"]
    _alpaca(monkeypatch, {"SPY": [_abar(d, 70.0) for d in days[2:]]}, calls)
    noon = _now(fh, 2026, 12, 24, 12, 0)
    yahoo = fh.drop_partial("SPY", _bars(days), noon)
    assert yahoo.index[-1].strftime("%Y-%m-%d") == "2026-12-23"
    frames = {"SPY": yahoo}
    fh.use_alpaca_recent(frames, noon)
    assert frames["SPY"].index[-1].strftime("%Y-%m-%d") == "2026-12-23"
    assert calls[0]["end"] < "2026-12-24T12:00"                          # never asks for the last 15 minutes
    later = _now(fh, 2026, 12, 24, 14, 5)
    assert fh.drop_partial("SPY", _bars(days), later).index[-1].strftime("%Y-%m-%d") == "2026-12-24"
    assert fh.drop_partial("BTC-USD", _bars(days), noon).index[-1].strftime("%Y-%m-%d") == "2026-12-24"  # crypto as before


def test_main_uses_alpaca_recent_and_yahoo_payouts(fh, monkeypatch, tmp_path):
    _keys(monkeypatch)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "universe.json").write_text('{"symbols": {"SPY": {}, "BTC-USD": {}}, "reference": ["^VIX"]}')
    monkeypatch.setattr(fh, "ROOT", tmp_path)
    monkeypatch.setattr(fh, "OUT", tmp_path / "history")

    def download(s, **k):
        assert k.get("actions") is True and k.get("auto_adjust") is False
        df = _bars(DAYS)
        df["Dividends"] = 0.0
        if s == "SPY":
            df.loc[pd.Timestamp("2026-12-18"), "Dividends"] = 1.5
        return df
    monkeypatch.setattr(fh.yf, "download", download)
    monkeypatch.setattr(fh.yf, "Ticker", lambda s: (_ for _ in ()).throw(AssertionError("histories are current")))
    _alpaca(monkeypatch, {"SPY": [_abar(d, 42.0) for d in DAYS[1:]]})
    saved = {}
    monkeypatch.setattr(fh, "save_payouts", lambda new: saved.update(new))
    fh.main(now=_now(fh))
    spy = pd.read_csv(tmp_path / "history" / "SPY.csv", index_col=0, parse_dates=True)
    assert list(spy.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert spy.at[pd.Timestamp("2026-12-23"), "Close"] == 42.0 and spy.at[pd.Timestamp("2026-12-09"), "Close"] == 1.0
    assert (tmp_path / "history" / "_VIX.csv").exists() and (tmp_path / "history" / "BTC-USD.csv").exists()
    assert set(saved) == {"SPY"} and list(saved["SPY"].index.strftime("%Y-%m-%d")) == ["2026-12-18"]   # Yahoo's


def test_yahoo_fully_down_keeps_saved_history_and_alpaca_adds_the_day(fh, monkeypatch, tmp_path):
    """Backlog (Dec 29): a Yahoo outage must leave the nightly green: saved files stay, Alpaca adds what it has."""
    import json as _json
    root, out = tmp_path / "root", tmp_path / "history"
    (root / "config").mkdir(parents=True)
    out.mkdir()
    syms = ["SPY", "QQQ", "XLV", "XLU", "GLD"]
    (root / "config" / "universe.json").write_text(_json.dumps({"symbols": syms}))
    for s in syms:
        _bars(["2026-12-23", "2026-12-24"]).rename_axis("Date").to_csv(out / f"{s}.csv")
    monkeypatch.setattr(fh, "ROOT", root)
    monkeypatch.setattr(fh, "OUT", out)
    monkeypatch.setattr(fh.yf, "download", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(fh, "save_payouts", lambda p: None)

    def alpaca(frames, now=None, n=None):
        frames["SPY"] = pd.concat([frames["SPY"], _bars(["2026-12-28"])])
        return frames
    monkeypatch.setattr(fh, "use_alpaca_recent", alpaca)
    monkeypatch.setattr(fh, "fill_recent", lambda s, df, now=None: df)
    monkeypatch.setattr(fh, "fill_from_alpaca", lambda frames, now=None: None)
    fh.main(now=datetime(2026, 12, 29, 4, 0, tzinfo=fh.cal.ET))      # no SystemExit: the nightly stays green
    spy = pd.read_csv(out / "SPY.csv", index_col=0)
    assert list(spy.index)[-1] == "2026-12-28" and len(pd.read_csv(out / "QQQ.csv")) == 2
