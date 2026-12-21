"""Price-feed failures: Alpaca down falls back to Yahoo with a visible warning, gaps are filled, and a tick with no
prices at all trades nothing and keeps every account's value (no fake crash to $0)."""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def _keys(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "dummy")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "dummy")


def test_alpaca_down_uses_yahoo_backup(monkeypatch):
    from arena import data
    _keys(monkeypatch)

    def boom(*a):
        raise ConnectionError("down")
    monkeypatch.setattr(data, "_alpaca_quotes", boom)
    monkeypatch.setattr(data, "_yahoo_quotes", lambda syms: {s: 100.0 for s in syms})
    prices, src = data.live_quotes(["SPY", "QQQ"])
    assert prices == {"SPY": 100.0, "QQQ": 100.0} and src == "yahoo (backup)"


def test_alpaca_gaps_filled_from_yahoo(monkeypatch):
    from arena import data
    _keys(monkeypatch)
    monkeypatch.setattr(data, "_alpaca_quotes", lambda syms, hdr: {"SPY": 500.0})
    monkeypatch.setattr(data, "_yahoo_quotes", lambda syms: {s: 1.0 for s in syms})
    prices, src = data.live_quotes(["SPY", "BTC-USD"])
    assert prices == {"SPY": 500.0, "BTC-USD": 1.0} and src == "alpaca+yahoo"


def test_both_feeds_down_returns_empty(monkeypatch):
    from arena import data
    _keys(monkeypatch)

    def boom(*a):
        raise TimeoutError("down")
    monkeypatch.setattr(data, "_alpaca_quotes", boom)
    monkeypatch.setattr(data, "_yahoo_quotes", boom)
    assert data.live_quotes(["SPY"]) == ({}, "yahoo (backup)")


def test_tick_without_prices_trades_nothing(tmp_path, monkeypatch):
    import dry_run
    monkeypatch.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 10, 5)])
    from arena import calendar as cal, live, season
    state = lambda sid, cid: json.loads((tmp_path / "seasons" / sid / "state" / f"{cid}.json").read_text())
    before = {(sid, cid): state(sid, cid) for sid in ("rehearsal", "family-practice")
              for cid in season.competitors(season.load(sid))}
    monkeypatch.setattr(live, "live_quotes", lambda syms: ({}, "yahoo (backup)"))
    rep = live.tick(datetime(2026, 12, 22, 11, 0, tzinfo=cal.ET))
    assert any("backup" in w for w in rep["warnings"]) and any("no prices" in w for w in rep["warnings"])
    for (sid, cid), b in before.items():
        a = state(sid, cid)
        if a.get("kind") == "event":
            continue
        assert len(a["trades"]) == len(b["trades"]), f"{sid}/{cid} traded with no prices"
        assert a.get("last_prices") == b.get("last_prices"), f"{sid}/{cid} lost its last prices"


def test_first_trade_waits_for_prices(tmp_path, monkeypatch):
    """A price outage at the first decision of the day postpones it to the next update instead of skipping the day."""
    import dry_run
    monkeypatch.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 9, 0)])
    from arena import calendar as cal, live
    good = live.live_quotes
    state = lambda cid: json.loads((tmp_path / "seasons" / "rehearsal" / "state" / f"{cid}.json").read_text())
    monkeypatch.setattr(live, "live_quotes", lambda syms: ({}, "yahoo (backup)"))
    rep = live.tick(datetime(2026, 12, 21, 10, 5, tzinfo=cal.ET))
    assert any("waited" in w for w in rep["warnings"])
    assert not state("steady")["trades"] and not state("steady").get("last_decision")
    monkeypatch.setattr(live, "live_quotes", good)
    live.tick(datetime(2026, 12, 21, 10, 20, tzinfo=cal.ET))
    assert state("steady")["trades"]


def test_small_unquoted_holding_does_not_freeze_the_bot():
    """A holding that lost its quote for good (bought out, halted) only stops trading if it is a big part of the book."""
    from arena import live
    from arena.broker import Account
    a = Account(100_000)
    a.s["lots"] = {"SPY": [{"qty": 180.0, "cost": 500.0, "date": "2026-12-01"}],
                   "GONE": [{"qty": 100.0, "cost": 50.0, "date": "2026-12-01"}]}
    a.s["last_prices"] = {"SPY": 500.0, "GONE": 50.0}
    assert live._blind(a, {"SPY": 501.0}) == []            # GONE is about 5% of the book
    assert live._blind(a, {}) == ["GONE", "SPY"]            # nothing priced: sit out
    a.s["lots"]["GONE"][0]["qty"] = 1000.0
    assert live._blind(a, {"SPY": 501.0}) == ["GONE"]       # GONE is about 36%: sit out
