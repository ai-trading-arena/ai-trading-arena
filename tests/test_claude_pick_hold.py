"""A stale Claude's Pick holds what the bot has instead of dumping everything into SPY (review, Dec 22)."""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402


def _state(tmp_path):
    return json.loads((tmp_path / "seasons" / "rehearsal" / "state" / "claude.json").read_text())


def test_stale_pick_holds_and_first_day_starts_in_spy(tmp_path, monkeypatch):
    import dry_run
    from arena import claude_pick
    dry_run.use_sample_league(monkeypatch)
    good = claude_pick.load()
    stale = {**good, "as_of": (date(2026, 12, 21) - timedelta(days=30)).isoformat()}
    monkeypatch.setattr(claude_pick, "load", lambda: stale)

    first = dry_run.run(str(tmp_path), days=1)[0]
    st = _state(tmp_path)
    assert set(_positions(st)) == {"SPY"}                    # held nothing: falls back to SPY on day one
    assert not [w for w in first["warnings"] if "Claude's Pick" in w]
    n = len(st["trades"])

    monkeypatch.setattr(claude_pick, "load", lambda: good)      # a fresh pick moves it off SPY
    dry_run.run(str(tmp_path), times=[_day(1)])
    st = _state(tmp_path)
    held = _positions(st)
    assert len(st["trades"]) > n and set(held) != {"SPY"}
    n = len(st["trades"])

    monkeypatch.setattr(claude_pick, "load", lambda: stale)     # then the nightly session misses: hold, don't sell
    r = dry_run.run(str(tmp_path), times=[_day(2)])[0]
    st = _state(tmp_path)
    assert "Magnum Opus held: no fresh pick" in r["warnings"]
    assert len(st["trades"]) == n and _positions(st) == held


def _positions(st):
    from arena.broker import Account
    return {k: round(v, 6) for k, v in Account(state=st).positions().items()}


def _day(k):
    from datetime import datetime
    return datetime(2026, 12, 21, 10, 0) + timedelta(days=k)


def test_real_money_rules_reject_crypto_leverage_and_big_stocks():
    from arena import claude_pick, config
    p = dict(config.strategies()["claude"], real_money=True)
    uni = config.universe()
    crypto = next(s for s, v in uni.items() if v["class"] == "crypto")
    lev = next(s for s, v in uni.items() if v["class"] == "lev_etf")
    stock = next(s for s, v in uni.items() if v["class"] == "stock")
    ok = {"as_of": "2027-01-04", "reasoning": "x", "targets": {"SPY": 0.4, stock: 0.25, "BIL": 0.35}}
    assert claude_pick.problems(ok, p) == []
    for bad in ({crypto: 0.1}, {lev: 0.1}, {stock: 0.3}):
        assert claude_pick.problems({**ok, "targets": {"SPY": 0.4, **bad}}, p), bad
    assert claude_pick.problems({**ok, "targets": {"SPY": 0.4, crypto: 0.1}}, dict(p, real_money=False)) == []
    assert config.strategies()["claude"].get("real_money") is True   # entered in the Real-Money Cup (owner, Dec 28)
