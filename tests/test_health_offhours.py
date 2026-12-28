"""Quieter health warnings (owner approved, Control room P-20261226-1): a missing stock price only counts as a
warning during market hours; off-hours ones are tallied as expected. Crypto still counts around the clock."""
from datetime import datetime

from arena import calendar as cal, health, store


def test_expected_offhours_rule():
    off, reg = {"session": "closed"}, {"session": "regular"}
    assert health.expected_offhours("no quote for TECL, AMD", off)
    assert health.expected_offhours("Steady (season-1) held off trading: no live price for SPY", off)
    assert not health.expected_offhours("no quote for TECL", reg)                 # market hours: still a warning
    assert not health.expected_offhours("no quote for BTC-USD", off)              # crypto trades around the clock
    assert not health.expected_offhours("no quote for SPY, ETH-USD", off)
    assert not health.expected_offhours("Crystal Ball skipped this scan", off)


def test_health_summary_tallies_offhours_separately(monkeypatch):
    now = datetime(2026, 12, 28, 18, 0, tzinfo=cal.ET)
    runs = [{"t": "2026-12-27T02:11:00-05:00", "session": "closed", "warnings": ["no quote for TECL, AMD"]},
            {"t": "2026-12-27T06:11:00-05:00", "session": "closed", "warnings": ["no quote for TECL, AMD", "no quote for BTC-USD"]},
            {"t": "2026-12-28T10:04:00-05:00", "session": "regular", "warnings": ["no quote for NVDA"]}]
    monkeypatch.setattr(store, "read_runs", lambda months: runs)
    s = health.summary(days=3, now=now)
    texts = [w["text"] for w in s["top_warnings"]]
    assert s["expected_offhours"] == 2
    assert not any("TECL" in t for t in texts)
    assert any("BTC-USD" in t for t in texts) and any("NVDA" in t for t in texts)
