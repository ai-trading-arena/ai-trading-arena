"""Whale data: Alpaca fills prices for cluster stocks Yahoo can't price (scripts/fetch_insiders.py, owner approved
Dec 23, P-20261223-5). Hermetic: Yahoo and Alpaca are stubbed; tickers are made up (QX...)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_insiders as fi  # noqa: E402

from arena import strategies  # noqa: E402
from arena.data import Panel  # noqa: E402

DAYS = pd.bdate_range("2024-01-02", periods=40)


class _Resp:
    def __init__(self, status, js=None, headers=None):
        self.status_code, self._js, self.headers = status, js or {}, headers or {}

    def json(self):
        return self._js


def _bars(n=40, px=10.0, vol=3_000_000):
    return [{"t": f"{d.strftime('%Y-%m-%d')}T05:00:00Z", "o": px, "h": px * 1.1, "l": px * 0.9, "c": px + 0.01 * i,
             "v": vol} for i, d in enumerate(DAYS[:n])]


def _yahoo(have):
    """Stub for fi.prices: writes a Yahoo-style file for each ticker in `have`."""
    def fake(tickers, dest):
        dest.mkdir(parents=True, exist_ok=True)
        got = []
        for t in tickers:
            if t in have:
                d = pd.DataFrame({"Open": 20.0, "High": 21.0, "Low": 19.0, "Close": 20.5, "Volume": 2_000_000},
                                 index=pd.DatetimeIndex(DAYS, name="Date"))
                d.round(4).to_csv(dest / f"{t}.csv")
                got.append(t)
        return got
    return fake


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "dummy-key")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "dummy-secret")
    monkeypatch.setattr(fi, "ALPACA_MIN_GAP_S", 0)


def _fake_alpaca(monkeypatch, handler):
    calls = []

    def fake(url, session=None, headers=None, params=None, timeout=None):
        assert url == "https://data.alpaca.markets/v2/stocks/bars" and session is None   # never the SEC session
        assert headers["APCA-API-KEY-ID"] == "dummy-key"
        calls.append(dict(params))
        return handler(params)
    monkeypatch.setattr(fi, "safe_get", fake)
    return calls


def test_alpaca_fills_a_symbol_yahoo_misses(tmp_path, keys, monkeypatch):
    monkeypatch.setattr(fi, "prices", _yahoo({"QXBIG"}))
    calls = _fake_alpaca(monkeypatch, lambda p: _Resp(200, {"bars": {"QXGONE": _bars(), "QX.B": _bars(px=30)},
                                                             "next_page_token": None}))
    src, status = fi.build_prices(["QXBIG", "QXGONE", "QX-B", "QXNONE"], tmp_path,
                                  {"QXGONE": "2019-05-01", "QX-B": "2019-05-01", "QXNONE": "2020-02-03"})
    assert src == {"QXBIG": "yahoo", "QXGONE": "alpaca", "QX-B": "alpaca", "QXNONE": "none"}
    assert sorted(p.name for p in tmp_path.glob("*.csv")) == ["QX-B.csv", "QXBIG.csv", "QXGONE.csv"]
    # one request per "as of" date, symbols batched, Yahoo's symbol never asked again; dot for share classes
    assert [(c["symbols"], c["asof"]) for c in calls] == [("QX.B,QXGONE", "2019-05-01"), ("QXNONE", "2020-02-03")]
    c = calls[0]
    assert (c["feed"], c["adjustment"], c["timeframe"]) == ("sip", "split", "1Day") and "page_token" not in c
    # same layout as the Yahoo files, so the panel reads both alike
    a, y = pd.read_csv(tmp_path / "QXGONE.csv"), pd.read_csv(tmp_path / "QXBIG.csv")
    assert list(a.columns) == list(y.columns) == ["Date", "Open", "High", "Low", "Close", "Volume"]
    assert a["Date"].iloc[0] == "2024-01-02" and a["Volume"].dtype == np.int64
    assert "sip" in status and fi.source_counts(src) == "Yahoo 1, Alpaca 2, none 1"


def test_pagination_collects_every_page(tmp_path, keys, monkeypatch):
    pages = {None: ({"QXPAGE": _bars()[:25]}, "tok1"), "tok1": ({"QXPAGE": _bars()[25:]}, None)}

    def handler(p):
        bars, nxt = pages[p.get("page_token")]
        return _Resp(200, {"bars": bars, "next_page_token": nxt})
    calls = _fake_alpaca(monkeypatch, handler)
    got, _ = fi.alpaca_prices(["QXPAGE"], tmp_path, {"QXPAGE": "2024-03-01"})
    assert got == ["QXPAGE"] and [c.get("page_token") for c in calls] == [None, "tok1"]
    assert len(pd.read_csv(tmp_path / "QXPAGE.csv")) == 40


def test_missing_keys_means_yahoo_only(tmp_path, monkeypatch):
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    monkeypatch.delenv("ALPACA_SECRET_KEY", raising=False)
    monkeypatch.setattr(fi, "prices", _yahoo({"QXBIG"}))
    monkeypatch.setattr(fi, "safe_get", lambda *a, **k: pytest.fail("no keys: Alpaca must not be called"))
    src, status = fi.build_prices(["QXBIG", "QXGONE"], tmp_path)
    assert src == {"QXBIG": "yahoo", "QXGONE": "none"} and "no ALPACA_API_KEY" in status


@pytest.mark.parametrize("failure", ["403", "500", "raise", "badjson"])
def test_alpaca_errors_fall_back_cleanly(tmp_path, keys, monkeypatch, failure):
    def handler(p):
        if failure == "raise":
            raise ConnectionError("down")
        if failure == "badjson":
            return _Resp(200, {"bars": {"QXGONE": [{"t": "not a time"}]}, "next_page_token": None})
        return _Resp(int(failure), {})
    calls = _fake_alpaca(monkeypatch, handler)
    monkeypatch.setattr(fi, "prices", _yahoo({"QXBIG"}))
    src, status = fi.build_prices(["QXBIG"] + [f"QXG{i}" for i in range(3)], tmp_path,
                                  {f"QXG{i}": f"2020-0{i + 1}-01" for i in range(3)})
    assert src["QXBIG"] == "yahoo" and all(v == "none" for k, v in src.items() if k != "QXBIG")
    assert sorted(p.name for p in tmp_path.glob("*.csv")) == ["QXBIG.csv"]
    if failure == "403":   # SIP refused: stop at once, and never fall back to IEX (its volume fails the $20M filter)
        assert len(calls) == 1 and "HTTP 403" in status and all(c["feed"] == "sip" for c in calls)


def test_bad_symbol_in_a_batch_is_retried_alone(tmp_path, keys, monkeypatch):
    def handler(p):
        if "QXBAD" in p["symbols"].split(","):
            return _Resp(400, {"message": "invalid symbol"})
        return _Resp(200, {"bars": {s: _bars() for s in p["symbols"].split(",")}, "next_page_token": None})
    _fake_alpaca(monkeypatch, handler)
    got, _ = fi.alpaca_prices(["QXBAD", "QXOK"], tmp_path, {"QXBAD": "2021-01-04", "QXOK": "2021-01-04"})
    assert got == ["QXOK"]


def test_rate_limit_waits_and_time_budget_stops(tmp_path, keys, monkeypatch):
    t = [0.0]
    slept = []
    monkeypatch.setattr(fi, "ALPACA_MIN_GAP_S", 0.4)
    seq = iter([_Resp(429, headers={"Retry-After": "7"})] + [_Resp(200, {"bars": {}, "next_page_token": None})] * 50)
    _fake_alpaca(monkeypatch, lambda p: next(seq))

    def sleep(s):
        slept.append(round(s, 2))
        t[0] += s
    syms = [f"QXR{i}" for i in range(6)]
    got, status = fi.alpaca_prices(syms, tmp_path, {s: f"2022-01-0{i + 3}" for i, s in enumerate(syms)},
                                   clock=lambda: t[0], sleep=sleep, budget_s=8.5)
    assert slept[0] == 7 and 0.4 in slept           # honoured Retry-After, then kept the gap between requests
    assert "time budget" in status and got == []


def test_implausible_bars_are_dropped():
    idx = pd.DatetimeIndex(DAYS[:6], name="Date")
    d = pd.DataFrame({"Open": [10, 0, 10, 10, 10, 2e6], "High": [11, 11, 9, 11, 11, 2e6],
                      "Low": [9, 9, 10, 9, 9, 2e6], "Close": [10, 10, 9.5, 12, 10, 2e6],
                      "Volume": [100, 100, 100, 100, -5, 100]}, index=idx)
    assert list(fi.plausible_bars(d).index) == [idx[0]]   # zero open, high<low, close above high, negative volume, too dear


def test_short_history_is_not_written(tmp_path, keys, monkeypatch):
    _fake_alpaca(monkeypatch, lambda p: _Resp(200, {"bars": {"QXTHIN": _bars(n=15)}, "next_page_token": None}))
    assert fi.alpaca_prices(["QXTHIN"], tmp_path, {})[0] == []   # same 20-day minimum as Yahoo


def test_summary_counts_and_sources_file(tmp_path, keys, monkeypatch):
    out = tmp_path / "out"
    monkeypatch.setattr(fi, "OUT", out)
    monkeypatch.setattr(fi, "ROOT", tmp_path)
    monkeypatch.setattr(fi, "session", lambda: None)
    cl = [("2024-02-01", "QXBIG", "0000000001", "Director", 700_000.0), ("2024-02-02", "QXBIG", "0000000002", "Officer", 600_000.0),
          ("2024-02-01", "QXGONE", "0000000003", "Director", 700_000.0), ("2024-02-05", "QXGONE", "0000000004", "Officer", 600_000.0),
          ("2024-02-01", "QXNONE", "0000000005", "Director", 700_000.0), ("2024-02-05", "QXNONE", "0000000006", "Officer", 600_000.0)]
    p = pd.DataFrame(cl, columns=fi.BASE_COLUMNS).reindex(columns=fi.COLUMNS)
    p["title"], p["issuer_cik"] = "", ""
    monkeypatch.setattr(fi, "quarter", lambda s, y, q: p if (y, q) == (2024, 1) else None)
    monkeypatch.setattr(fi, "companyfacts", lambda s, ciks: (None, "skipped"))
    monkeypatch.setattr(fi, "prices", _yahoo({"QXBIG"}))
    calls = _fake_alpaca(monkeypatch, lambda q: _Resp(200, {"bars": {"QXGONE": _bars()}, "next_page_token": None}))
    fi.main()
    text = (out / "SUMMARY.md").read_text()
    assert "Price history fetched: 2 stocks" in text and "prices: Yahoo 1, Alpaca 1, none 1" in text
    assert [c["asof"] for c in calls] == ["2024-02-05"]   # the symbol's last filing date
    import tarfile
    with tarfile.open(out / "prices.tar.gz") as tar:
        names = set(tar.getnames())
    assert {"prices/QXBIG.csv", "prices/QXGONE.csv", "price_sources.csv"} <= names
    assert pd.read_csv(out / "price_sources.csv").values.tolist() == [["QXBIG", "yahoo"], ["QXGONE", "alpaca"]]


def _panel_from(dest: Path) -> Panel:
    frames = {f.stem: pd.read_csv(f, index_col=0, parse_dates=True) for f in sorted(dest.glob("*.csv"))}
    f = {k: pd.DataFrame({s: d[k.capitalize()] for s, d in frames.items()}) for k in ("open", "high", "low", "close", "volume")}
    return Panel(**f)


def test_picks_unchanged_when_alpaca_adds_nothing(tmp_path, keys, monkeypatch):
    """Alpaca knows none of the stocks Yahoo missed: the price files, and so the bot's picks, are exactly
    what the Yahoo-only build gives."""
    syms = ["QXBIG", "QXMID", "QXGONE", "SPY"]
    yahoo = _yahoo({"QXBIG", "QXMID", "SPY"})
    monkeypatch.setattr(fi, "prices", yahoo)
    base = tmp_path / "yahoo_only"
    yahoo(syms, base)
    _fake_alpaca(monkeypatch, lambda p: _Resp(200, {"bars": {}, "next_page_token": None}))
    new = tmp_path / "with_alpaca"
    src, _ = fi.build_prices(syms, new, {"QXGONE": "2024-01-10"})
    assert src["QXGONE"] == "none"
    assert {f.name: f.read_bytes() for f in base.glob("*")} == {f.name: f.read_bytes() for f in new.glob("*")}
    df = pd.DataFrame([("2024-01-10", t, f"{i:010d}", "Director", 900_000.0) for t in ("QXBIG", "QXMID", "QXGONE")
                       for i in range(3)], columns=fi.BASE_COLUMNS)
    df["filed"] = pd.to_datetime(df["filed"]) + pd.to_timedelta(df.index % 3, unit="D")
    p = {"top_n": 8, "min_insiders": 3, "min_usd": 1e6, "min_dollar_volume": 2e7}
    a, b = _panel_from(base), _panel_from(new)
    for i in range(10, 40):
        day = a.dates[i]
        assert strategies.whale_picks(df, a.close.iloc[i], a.adv().iloc[i], day, p) == \
            strategies.whale_picks(df, b.close.iloc[i], b.adv().iloc[i], day, p)
    assert strategies.whale_picks(df, a.close.iloc[20], a.adv().iloc[20], a.dates[20], p) == ["QXBIG", "QXMID"]


def test_one_company_cuts_a_reused_ticker():
    """Backlog Dec 23: two companies on one ticker, years apart. Keep the stretch with the filing date."""
    old = pd.DataFrame({"Close": 0.1}, index=pd.bdate_range("2023-06-01", "2023-10-31"))
    new = pd.DataFrame({"Close": 25.0}, index=pd.bdate_range("2026-11-02", "2026-12-22"))
    both = pd.concat([old, new])
    assert fi.one_company(both, "2023-09-15")["Close"].eq(0.1).all()          # filed during the first company
    assert fi.one_company(both, "2026-12-01")["Close"].eq(25.0).all()         # filed during the second
    assert fi.one_company(both, "2024-05-01")["Close"].eq(0.1).all()          # in the gap: the stretch before it
    assert len(fi.one_company(both, None)) == len(both)                        # no filing date: unchanged
    assert len(fi.one_company(old, "2023-09-15")) == len(old)                  # no gap: unchanged
