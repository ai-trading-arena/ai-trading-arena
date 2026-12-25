"""Every tick writes one line to the run log, and the weekly health summary reads it."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402


def test_run_log_and_health_summary(tmp_path, monkeypatch):
    import dry_run
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 10, 5), datetime(2026, 12, 21, 10, 20), datetime(2026, 12, 22, 10, 5)])
    from arena import calendar as cal, health, store
    runs = store.read_runs(["2026-12"])
    assert len(runs) == 3 and runs[0]["trades"] > 0 and runs[0]["source"] == "dry-run"
    h = health.summary(days=7, now=datetime(2026, 12, 23, 9, 0, tzinfo=cal.ET))
    # The log began Dec 21 at 10:05 (part of that day): only Dec 22 counts, and days before the log aren't "missed".
    assert h["market_ticks"] == 1 and h["trades"] >= runs[0]["trades"]
    assert h["missed_days"] == [] and h["log_started"].startswith("2026-12-21T10:05")
    assert h["verdict"].startswith("Needs a look")             # 1 of the day's expected updates


def test_ledger_replay_matches_and_catches_drift(tmp_path, monkeypatch):
    """Every account rebuilt from its trades ledger matches its state file; a tampered state is caught."""
    import json
    import dry_run
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    dry_run.run(str(tmp_path), days=2)
    from arena import replay
    assert replay.check() == {}
    f = tmp_path / "seasons" / "rehearsal" / "state" / "steady.json"
    st = json.loads(f.read_text())
    st["cash"] += 500
    f.write_text(json.dumps(st))
    assert list(replay.check()) == ["rehearsal/steady"]


def test_bot_of_the_week(tmp_path, monkeypatch):
    """Finished weeks get a winner (never the S&P 500 yardstick); the current week is left out."""
    import json
    from datetime import date
    import dry_run
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 10, 5), datetime(2026, 12, 24, 12, 0), datetime(2026, 12, 28, 10, 5)])
    from arena import site
    built = json.loads((tmp_path / "site" / "summary.json").read_text())["seasons"]
    w = site._weeks([s for s in built if s["id"] == "rehearsal"], today=date(2026, 12, 29))["rehearsal"]
    assert [r["week"] for r in w] == ["2026-12-21"] and w[0]["winner"] != "sp500" and "sp500" in w[0]["changes"]


def test_early_close_days_expect_fewer_ticks(monkeypatch):
    """Dec 24 closes at 1 PM, so 14 ticks is a full day there, not a thin one, and coverage counts 14, not 26."""
    from datetime import date, time, timedelta
    from arena import calendar as cal, health, replay, store
    assert health.expected_ticks(date(2026, 12, 23)) == 26 and health.expected_ticks(date(2026, 12, 24)) == 14

    def day(d, close):
        t, out = datetime.combine(d, time(9, 30), tzinfo=cal.ET), []
        while t.time() < close:
            out.append({"t": t.isoformat(), "session": "regular"})
            t += timedelta(minutes=15)
        return out
    runs = day(date(2026, 12, 23), time(16, 0)) + day(date(2026, 12, 24), time(13, 0))
    monkeypatch.setattr(store, "read_runs", lambda months: runs)
    monkeypatch.setattr(replay, "check", lambda: {})
    h = health.summary(days=2, now=datetime(2026, 12, 24, 20, 0, tzinfo=cal.ET))
    assert h["expected_market_ticks"] == 40 and h["market_ticks"] == 40 and h["coverage"] == 1.0
    assert h["thin_days"] == [] and h["verdict"].startswith("Healthy")


def test_replay_allows_price_rounding_on_cheap_options():
    """A $0.16 option bought by the 394,545 shares: 4-decimal ledger prices can be ~$12 off, which is rounding,
    not drift; a real gap of $50 is still caught (season walk, Dec 22)."""
    from arena import replay
    q, fill = 394544.87215, 0.161670
    st = {"start_cash": 100000.0, "cash": 100000.0 - q * fill - 2682.91,
          "lots": {"TECL 2027-05-07 C 116": [{"qty": q}]}, "costs": {}}
    trades = [{"sym": "TECL 2027-05-07 C 116", "side": "BUY", "qty": round(q, 6), "price": round(fill, 4), "fees": 2682.91}]
    assert replay._stock(st, trades) == []
    st["cash"] -= 50.0
    assert replay._stock(st, trades) and replay._stock(st, trades)[0].startswith("cash")


def test_precise_ledger_rows_catch_a_two_dollar_drift():
    """Rows written since Dec 22 keep 10 decimals and a "dp" tag: a millions-of-shares $0.0012 option trade
    rebuilds cash to the cent, so a $2 gap is caught (old 4-decimal rows would have hidden it)."""
    from arena import broker, replay
    sym = "TECL 2027-05-07 C 116"
    acct = broker.Account(100000.0)
    for i in range(40):
        acct.trade(sym, 2_000_000 + 1234.567 * i, 0.00123456 + 1e-7 * i, f"2026-12-{(i % 9) + 10}T10:00:00",
                   "entry", slip=0.0137)
    acct.trade(sym, -acct.qty(sym), 0.0021987, "2026-12-21T10:00:00", "exit", forced=True, slip=0.0137)
    trades = acct.s["trades"]
    assert all(t["dp"] == broker.LEDGER_DP for t in trades)
    st = dict(acct.s)
    assert replay._stock(st, trades) == []
    st["cash"] = acct.s["cash"] + 2.0
    assert replay._stock(st, trades) and replay._stock(st, trades)[0].startswith("cash")
    # The same trades rounded the old way (no "dp") drift dollars, which only the old allowance forgives.
    old = [{k: v for k, v in t.items() if k != "dp"} | {"price": round(t["price"], 4), "fees": round(t["fees"], 2)}
           for t in trades]
    assert replay._stock(dict(acct.s), old) == []


def test_repeated_warnings_count_days_and_keep_player_ids(monkeypatch):
    """A warning repeated every tick for a day counts as one day, so it can't crowd out others; League ids stay."""
    from arena import calendar as cal, health, replay, store
    runs = [{"t": f"2026-12-21T{10 + k // 4:02d}:{(k % 4) * 15:02d}:00-05:00", "session": "regular",
             "warnings": ["Claude's Pick held: no fresh pick", "p01 held off trading: no live price for QQQ"]}
            for k in range(20)]
    runs += [{"t": f"2026-12-{d}T10:00:00-05:00", "session": "regular", "warnings": [f"no quote for TECL 2027-05-{d} C 116"]}
             for d in (22, 23)]
    runs += [{"t": "2026-12-22T11:00:00-05:00", "session": "regular", "warnings": ["p02 held off trading: no live price for QQQ"]}]
    monkeypatch.setattr(store, "read_runs", lambda months: runs)
    monkeypatch.setattr(replay, "check", lambda: {})
    top = health.summary(days=3, now=datetime(2026, 12, 23, 20, 0, tzinfo=cal.ET))["top_warnings"]
    assert top[0] == {"text": "no quote for TECL # C #", "count": 2, "days": 2}
    texts = {t["text"]: t for t in top}
    assert texts["Claude's Pick held: no fresh pick"] == {"text": "Claude's Pick held: no fresh pick", "count": 20, "days": 1}
    assert texts["p01 held off trading: no live price for QQQ"]["count"] == 20      # ids are not merged into p#
    assert texts["p02 held off trading: no live price for QQQ"]["count"] == 1
    assert health.warning_key("p01 waited: 3 days, $12.50") == "p01 waited: # days, $#"


def test_days_before_the_run_log_began_are_not_missed(monkeypatch):
    """The run log began Dec 21 at 4:29 PM ET: Dec 21 was never recorded, so it isn't reported as 'no updates'."""
    from arena import calendar as cal, health, replay, store
    runs = [{"t": "2026-12-21T16:29:00-05:00", "session": "after"}]
    runs += [{"t": f"2026-12-22T{9 + k // 4:02d}:{(k % 4) * 15:02d}:00-05:00", "session": "regular"} for k in range(4, 30)]
    monkeypatch.setattr(store, "read_runs", lambda months: runs)
    monkeypatch.setattr(replay, "check", lambda: {})
    out = health.summary(days=3, now=datetime(2026, 12, 22, 20, 0, tzinfo=cal.ET))
    assert out["missed_days"] == [] and out["log_started"].startswith("2026-12-21T16:29")
    assert "no updates at all" not in out["verdict"]


def test_today_before_close_counts_neither_ran_nor_expected(monkeypatch):
    """At 2 PM ET today's updates count toward neither side, so a thin yesterday still shows as thin."""
    from arena import calendar as cal, health, replay, store
    runs = [{"t": "2026-12-14T09:00:00-05:00", "session": "regular"}]          # the log predates the window
    runs += [{"t": f"2026-12-22T{9 + k // 4:02d}:{(k % 4) * 15:02d}:00-05:00", "session": "regular"} for k in range(4, 14)]
    runs += [{"t": f"2026-12-23T{9 + k // 4:02d}:{(k % 4) * 15:02d}:00-05:00", "session": "regular"} for k in range(4, 24)]
    monkeypatch.setattr(store, "read_runs", lambda months: runs)
    monkeypatch.setattr(replay, "check", lambda: {})
    out = health.summary(days=2, now=datetime(2026, 12, 23, 14, 0, tzinfo=cal.ET))
    assert out["market_ticks"] == 10 and out["market_ticks"] < out["expected_market_ticks"]
    assert out["verdict"].startswith("Needs a look")
