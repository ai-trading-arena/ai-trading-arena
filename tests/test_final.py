"""Official final results (architecture review, Dec 22): a season's final value comes from the official closes of its
last trading day, not from whichever after-hours update happened to run after the final bell. The practice runs end
Sunday Jan 3 2027 at 23:59, so their last trading day is Thursday Dec 31 (Jan 1 is a holiday)."""
import json
import shutil
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest

import dry_run  # noqa: E402

PRACTICE = ("rehearsal", "family-practice")
DAYS = ["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31"]
BUMP = 1.03   # Dec 31 closes sit 3% above the last real close, so an official final is easy to tell apart


@pytest.fixture
def history(tmp_path, monkeypatch):
    """data/history copied and extended through Dec 31 2026 (crypto through Jan 3), so the test never depends on
    tonight's real prices."""
    from arena import config
    h = tmp_path / "history"
    shutil.copytree(config.HISTORY_DIR, h)
    for f in h.glob("*.csv"):
        df = pd.read_csv(f, index_col=0)
        last = df.iloc[-1]
        crypto = f.stem.endswith("-USD")
        days = pd.date_range("2026-12-22", "2027-01-03").strftime("%Y-%m-%d").tolist() if crypto else DAYS
        rows = []
        for d in days:
            if d in df.index:
                continue
            r = last.copy()
            if d >= "2026-12-31":
                for c in ("Open", "High", "Low", "Close"):
                    r[c] = last[c] * BUMP
            rows.append(r.rename(d))
        if rows:
            df = pd.concat([df, pd.DataFrame(rows)])
            df.index.name = "Date"
            df.to_csv(f)
    monkeypatch.setattr(config, "HISTORY_DIR", h)
    # Whale Watcher's picks come from the insider data; a local copy (git-ignored, absent in CI) would pick stocks
    # the copied history has no prices for. Same isolation as test_opening_week.
    from arena import data as _data, strategies as _strategies
    monkeypatch.setattr(_data, "INSIDER_DIR", tmp_path / "no-insiders")
    monkeypatch.setattr(_strategies, "_PURCHASES", None, raising=False)
    return h


def _state(store: Path, sid: str, cid: str) -> dict:
    return json.loads((store / "seasons" / sid / "state" / f"{cid}.json").read_text())


def _snapshot(store: Path) -> dict:
    return {p: p.read_bytes() for p in sorted((store / "seasons").rglob("*.json"))}


def test_last_trading_day():
    from arena import final, season
    assert final.last_trading_day(season.load("rehearsal")["end_dt"]) == date(2026, 12, 31)
    assert final.last_trading_day(season.load("season-1")["end_dt"]) == date(2027, 4, 2)
    assert final.last_trading_day(datetime.fromisoformat("2027-04-02T12:00:00-04:00")) == date(2027, 4, 1)


def test_official_final_replaces_after_hours_one(tmp_path, history, monkeypatch):
    import dry_run
    store = tmp_path / "store"
    dry_run.use_sample_league(monkeypatch)
    # A trading day, then a late Sunday-night update after the final bell writes the provisional (live) finals.
    dry_run.run(str(store), times=[datetime(2026, 12, 30, 10, 0), datetime(2027, 1, 3, 23, 59, 30)])
    from arena import final, season
    for sid in PRACTICE:
        for cid in season.competitors(season.load(sid)):
            assert _state(store, sid, cid)["final"]["source"] == "live", (sid, cid)
    # Before the end nothing changes; Season 1 hasn't ended, so it is never touched.
    before = _snapshot(store)
    assert final.finalize("rehearsal", datetime(2027, 1, 3, 12, 0, tzinfo=final.cal.ET)) == {}
    assert _snapshot(store) == before
    res = final.finalize_all(datetime(2027, 1, 4, 20, 37, tzinfo=final.cal.ET))
    assert res["season-1"] == {}
    from arena.backtest import after_tax_value
    from arena.broker import Account
    closes = pd.read_csv(history / "SPY.csv", index_col=0)["Close"]
    for sid in PRACTICE:
        for cid in season.competitors(season.load(sid)):
            st = _state(store, sid, cid)
            f = st["final"]
            if st.get("kind") == "event":
                assert f["source"] == "live", (sid, cid)            # prediction markets settle their own way
                continue
            assert f["source"] == "official_close" and f["close_date"] == "2026-12-31", (sid, cid, f)
            assert f["t"] == "2026-12-31T16:00:00-05:00" and not f.get("unpriced"), (sid, cid, f)
            # Same after-tax arithmetic as the live tick, at the Dec 31 closes.
            assert abs(after_tax_value(Account(state=st))[0] - f["after_tax"]) < 0.01, (sid, cid)
    spy = _state(store, "rehearsal", "sp500")
    assert spy["last_prices"]["SPY"] == pytest.approx(closes["2026-12-31"])
    # Running again changes nothing.
    snap = _snapshot(store)
    final.finalize_all(datetime(2027, 1, 5, 20, 37, tzinfo=final.cal.ET))
    assert _snapshot(store) == snap
    # The dashboard's final results and awards still build from it.
    from arena import site

    class Jan5(datetime):
        @classmethod
        def now(cls, tz=None):
            t = datetime(2027, 1, 5, 10, 0, tzinfo=final.cal.ET)
            return t if tz is None else t.astimezone(tz)
    monkeypatch.setattr(site, "datetime", Jan5)
    site.build(None)
    summary = json.loads((store / "site" / "summary.json").read_text())
    practice = next(x for x in summary["seasons"] if x["id"] == "rehearsal")
    assert practice["status"] == "finished" and practice["awards"]
    by_id = {c["id"]: c for c in practice["competitors"] if c.get("started")}
    assert by_id["sp500"]["final"]["source"] == "official_close"
    assert by_id["sp500"]["after_tax"] == pytest.approx(by_id["sp500"]["final"]["after_tax"], abs=0.01)


def test_final_without_any_update_after_the_bell(tmp_path, history, monkeypatch):
    import dry_run
    store = tmp_path / "store"
    dry_run.use_sample_league(monkeypatch)
    dry_run.run(str(store), times=[datetime(2026, 12, 30, 10, 0), datetime(2026, 12, 31, 10, 0)])
    from arena import final, season
    for sid in PRACTICE:
        for cid in season.competitors(season.load(sid)):
            assert not _state(store, sid, cid).get("final")
    final.finalize_all(datetime(2027, 1, 4, 20, 37, tzinfo=final.cal.ET))
    for sid in PRACTICE:
        for cid in season.competitors(season.load(sid)):
            st = _state(store, sid, cid)
            want = "last_update" if st.get("kind") == "event" else "official_close"
            assert st["final"]["source"] == want, (sid, cid, st["final"])
    snap = _snapshot(store)
    final.finalize_all(datetime(2027, 1, 4, 21, 0, tzinfo=final.cal.ET))
    assert _snapshot(store) == snap


def test_waits_for_the_closes(tmp_path, monkeypatch):
    """If data/history doesn't have the last trading day yet, nothing is written and a later night tries again."""
    from arena import final, store as st
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    st.save_state("rehearsal", "sp500", {"schema": 1, "cash": 100000.0, "lots": {}, "realized": [], "trades": [], "last_prices": {}})
    monkeypatch.setattr(final, "_closes", lambda day: None)
    before = _snapshot(tmp_path)
    assert "_waiting" in final.finalize("rehearsal", datetime(2027, 1, 4, 20, 37, tzinfo=final.cal.ET))
    assert _snapshot(tmp_path) == before


def test_crypto_day():
    """Crypto trades every day: the practice runs (ending Sunday Jan 3 at 23:59 ET) value it at Jan 3's close; a
    season ending at Friday's bell keeps that Friday (its crypto bar closes after the end)."""
    from arena import final, season
    assert final.crypto_day(season.load("rehearsal")["end_dt"]) == date(2027, 1, 3)
    assert final.crypto_day(season.load("season-1")["end_dt"]) == date(2027, 4, 2)


def _crypto_account(store: Path, history: Path) -> None:
    from arena import store as st
    from arena.broker import Account
    a = Account(100000.0)
    when = "2026-12-30T10:00:00-05:00"
    for sym, usd in (("BTC-USD", 40000.0), ("SPY", 40000.0)):
        px = float(pd.read_csv(history / f"{sym}.csv", index_col=0)["Close"].iloc[-1])
        a.trade(sym, usd / px, px, when, "entry")
    st.save_state("rehearsal", "crypto_fan", a.to_dict())


def test_crypto_valued_at_its_own_last_close(tmp_path, history, monkeypatch):
    from arena import final
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    f = history / "BTC-USD.csv"
    df = pd.read_csv(f, index_col=0)
    df.loc["2027-01-03", "Close"] = df.loc["2026-12-31", "Close"] * 1.5   # Sunday's close, easy to tell apart
    df.to_csv(f)
    _crypto_account(tmp_path, history)
    res = final.finalize("rehearsal", datetime(2027, 1, 4, 20, 37, tzinfo=final.cal.ET))
    assert "crypto_fan" in res
    s = _state(tmp_path, "rehearsal", "crypto_fan")
    assert s["last_prices"]["BTC-USD"] == pytest.approx(df.loc["2027-01-03", "Close"])
    spy = pd.read_csv(history / "SPY.csv", index_col=0)["Close"]
    assert s["last_prices"]["SPY"] == pytest.approx(spy["2026-12-31"])          # stocks: the last trading day
    p = s["final"]
    assert p["source"] == "official_close" and p["close_date"] == "2026-12-31" and p["crypto_close_date"] == "2027-01-03"
    from arena.backtest import after_tax_value
    from arena.broker import Account
    assert abs(after_tax_value(Account(state=s))[0] - p["after_tax"]) < 0.01


def test_crypto_falls_back_to_last_trading_day(tmp_path, history, monkeypatch):
    """No crypto close for the last calendar day in data/history: the last trading day's close, as before."""
    from arena import final
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    f = history / "BTC-USD.csv"
    df = pd.read_csv(f, index_col=0)
    df.drop(index=[d for d in ("2027-01-01", "2027-01-02", "2027-01-03") if d in df.index]).to_csv(f)
    _crypto_account(tmp_path, history)
    final.finalize("rehearsal", datetime(2027, 1, 4, 20, 37, tzinfo=final.cal.ET))
    s = _state(tmp_path, "rehearsal", "crypto_fan")
    assert s["last_prices"]["BTC-USD"] == pytest.approx(df.loc["2026-12-31", "Close"])
    assert "crypto_close_date" not in s["final"] and s["final"]["close_date"] == "2026-12-31"


def test_crypto_close_date_marked_per_symbol(tmp_path, history, monkeypatch):
    """One coin has the last calendar day's close and one doesn't: each records the day that priced it."""
    from arena import final, store as st
    from arena.broker import Account
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    f = history / "BTC-USD.csv"
    df = pd.read_csv(f, index_col=0)
    df.loc["2027-01-03", "Close"] = df.loc["2026-12-31", "Close"] * 1.5
    df.to_csv(f)
    g = history / "ETH-USD.csv"
    eth = pd.read_csv(g, index_col=0)
    eth.drop(index=[d for d in ("2027-01-01", "2027-01-02", "2027-01-03") if d in eth.index]).to_csv(g)
    a = Account(100000.0)
    for sym in ("BTC-USD", "ETH-USD"):
        px = float(pd.read_csv(history / f"{sym}.csv", index_col=0)["Close"].iloc[-1])
        a.trade(sym, 30000.0 / px, px, "2026-12-30T10:00:00-05:00", "entry")
    st.save_state("rehearsal", "crypto_fan", a.to_dict())
    final.finalize("rehearsal", datetime(2027, 1, 4, 20, 37, tzinfo=final.cal.ET))
    p = _state(tmp_path, "rehearsal", "crypto_fan")["final"]
    assert p["crypto_close_dates"] == {"BTC-USD": "2027-01-03", "ETH-USD": "2026-12-31"}


# ---- Season 1 rules with the rival arenas (v5): options at the real bid, crypto at the closing update's quote ----

def test_options_valued_at_the_real_bid_else_intrinsic():
    from arena import final
    from arena.broker import Account
    a = Account(100_000)
    call, put, spread_leg = "QQQ 2027-04-16 C 610", "SPY 2027-04-16 P 700", "SMH 2027-04-16 C 480"
    a.s["lots"] = {call: [{"qty": 100.0, "cost": 80.0, "date": "2027-01-04"}], put: [{"qty": 50.0, "cost": 9.0, "date": "2027-01-04"}]}
    a.s["shorts"] = {spread_leg: [{"qty": 100.0, "price": 20.0, "date": "2027-01-04"}]}
    a.s["option_last_real"] = {call: {"mid": 74.0, "bid": 73.5, "ask": 74.5, "day": "2027-04-02"},
                               put: {"mid": 5.0, "bid": 4.8, "ask": 5.2, "day": "2027-03-31"},       # no quote on the last day
                               spread_leg: {"mid": 11.0, "bid": 10.5, "ask": 11.5, "day": "2027-04-02"}}
    px, how = final.option_marks(a, [call, put, spread_leg], {"QQQ": 680.0, "SPY": 690.0, "SMH": 470.0}, date(2027, 4, 2))
    assert px == {call: 73.5, put: 10.0, spread_leg: 11.5}                      # bid; intrinsic 700 - 690; a sold leg's ask
    assert how == {call: "bid", put: "intrinsic", spread_leg: "ask"}


def test_crypto_quote_only_from_an_update_right_after_the_end():
    from arena import final
    end = final.cal.ET.localize(datetime(2027, 4, 2, 16, 0)) if hasattr(final.cal.ET, "localize") else datetime(2027, 4, 2, 16, 0, tzinfo=final.cal.ET)
    st = {"close_quotes": {"t": "2027-04-02T16:04:10-04:00", "px": {"BTC-USD": 51000.5, "ETH-USD": -1}}}
    assert final.close_quotes(st, end) == ({"BTC-USD": 51000.5}, "2027-04-02T16:04:10-04:00")
    late = {"close_quotes": {"t": "2027-04-02T17:11:00-04:00", "px": {"BTC-USD": 50000.0}}}
    assert final.close_quotes(late, end) == ({}, None)                        # an hour late: the daily close instead
    assert final.close_quotes({}, end) == ({}, None) and final.close_quotes({"close_quotes": {"t": "x", "px": {}}}, end) == ({}, None)
