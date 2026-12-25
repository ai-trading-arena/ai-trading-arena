"""Price-feed failures: Alpaca down falls back to Yahoo with a visible warning, gaps are filled, and a tick with no
prices at all trades nothing and keeps every account's value (no fake crash to $0)."""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402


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
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 10, 5)], monkeypatch=monkeypatch)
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
        trades = lambda st: [t for t in st["trades"] if t.get("side") != "DIVIDEND"]   # a fund payout is not a trade
        assert len(trades(a)) == len(trades(b)), f"{sid}/{cid} traded with no prices"
        assert a.get("last_prices") == b.get("last_prices"), f"{sid}/{cid} lost its last prices"


def test_first_trade_waits_for_prices(tmp_path, monkeypatch):
    """A price outage at the first decision of the day postpones it to the next update instead of skipping the day."""
    import dry_run
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 9, 0)], monkeypatch=monkeypatch)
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


def test_unpriced_holding_is_not_sold_or_crashing():
    """A held stock with no live price is left alone by a rebalance, and a margin call skips it instead of crashing."""
    from arena.broker import Account
    a = Account(100_000)
    a.s["lots"] = {"SPY": [{"qty": 150.0, "cost": 500.0, "date": "2026-12-01"}],
                   "GONE": [{"qty": 100.0, "cost": 50.0, "date": "2026-12-01"}]}
    a.s["cash"] = 25_000.0
    a.s["last_prices"] = {"SPY": 500.0, "GONE": 50.0}
    a.rebalance({"SPY": 0.9}, {"SPY": 500.0}, "2026-12-22T10:00:00-05:00", 0.05)
    assert a.qty("GONE") == 100.0                                   # not "exited" at yesterday's price
    a.s["cash"] = -60_000.0                                         # deep in margin: forces a margin call
    a.enforce_margin({"SPY": 400.0}, "2026-12-22T11:00:00-05:00")   # no KeyError for GONE


def test_whale_waits_when_insider_data_missing(tmp_path, monkeypatch):
    """A failed insider-data download must not liquidate Whale Watcher into its SPY fallback."""
    import dry_run
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 9, 0)], monkeypatch=monkeypatch)
    from arena import calendar as cal, live
    monkeypatch.setattr(live, "_insider_data_ok", lambda: False)
    rep = live.tick(datetime(2026, 12, 21, 10, 5, tzinfo=cal.ET))
    assert any("Whale" in w and "insider data" in w for w in rep["warnings"])
    st = json.loads((tmp_path / "seasons" / "rehearsal" / "state" / "whale.json").read_text())
    assert not st["trades"] and not st.get("last_decision")


def test_broken_roster_secret_does_not_stop_the_bots(monkeypatch, capsys):
    """A typo in the League roster file (here a trailing comma) leaves the League's players out, not every bot."""
    from arena import season
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file('{"competitors": {"p01": {"name": "X", "params": {}}},}'))
    seasons = season.all_seasons()
    fam = next(s for s in seasons if s.get("roster_file"))
    assert fam.get("roster_error") and "p01" not in fam["competitors"]
    assert any(s["id"] == "season-1" for s in seasons)
    assert "competitors" not in capsys.readouterr().err   # the secret's text is never printed
