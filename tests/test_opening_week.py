"""Season 1's opening week rehearsed with a fake clock and today's code (Dec 23 dress rehearsal), so anything that
would break between the practice run's last day and the first "Week 1" family card shows up before Jan 4.

The same machinery as tests/test_season_walk.py (real ticks, a throwaway store, quotes from a growing temp copy of
data/history, sample Kalshi markets with made-up names, no network), with the moments of that week:

  Thu Dec 31 (practice's last market day), Sat Jan 2 (entries close: the League roster grows to three players;
  the "Meet the bots" card and the "December in review" work card), the grace-window tick after the practice end,
  Mon Jan 4 (before the bell, the 9:45 decision, Crystal Ball from 10:00, after the close, then the nightly official
  finals), Tue Jan 5 (yesterday's bets settle mid-morning, in market hours), Wed Jan 6 (a stale Claude's Pick: it
  holds), Fri Jan 8 (the 25%-a-week check) and Sat Jan 9 (the first "Week 1" card names the bot of the week).
After each stage: the site JSON has no NaN, replay and health are clean, and the private-words guard (made-up words)
passes in --redact mode.
"""
import json
import math
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dry_run  # noqa: E402
from test_season_walk import History  # noqa: E402

UTC = timezone.utc
RECIPE = {"type": "recipe", "holdings": {"QQQ": 0.4, "SPY": 0.4, "BTC-USD": 0.2}, "rebalance": "monthly",
          "trailing_stop": 0.15, "stop_basis": "purchase", "park_in": "SPY"}
PRACTICE_ROSTER = {"competitors": {"p01": {"name": "Test Pilot", "goal": None, "params": RECIPE}}}
# Entries close Jan 2: two more players, one whose nickname holds a word from the (made-up) private list and one
# with a recipe change waiting for Feb 1 that must not apply early.
ROSTER = {"competitors": {
    **PRACTICE_ROSTER["competitors"],
    "p02": {"name": "Qxrider B", "goal": None, "params": {"type": "recipe", "holdings": {"AAPL": 0.5, "DIS": 0.25},
                                                             "rebalance": "never", "trailing_stop": 0.10}},
    "p03": {"name": "Captain Qxzorbin", "goal": None,
            "params": {"type": "recipe", "holdings": {"GLD": 0.5, "ETH-USD": 0.3, "TLT": 0.2}, "rebalance": "weekly", "trailing_stop": 1.0},
            "next": {"effective": "2027-02-01", "params": {"type": "recipe", "holdings": {"NVDA": 1.0}, "rebalance": "never"}}}}}
PRIVATE = "Qxzorbin,Qxtownvale"
PRACTICE = ("rehearsal", "family-practice")
OFFICIAL = ("season-1", "family-league")


def _et(y, m, d, hh, mm):
    from arena import calendar as cal
    return datetime(y, m, d, hh, mm, tzinfo=cal.ET)


@pytest.fixture
def week(tmp_path, monkeypatch):
    from arena import calendar as cal, claude_pick, config, insights, kalshi, live, season, site
    from arena import data as _data, strategies as _strategies
    import family_card
    store = tmp_path / "store"
    monkeypatch.setenv("STORE_DIR", str(store))
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(json.dumps(PRACTICE_ROSTER)))
    monkeypatch.setenv("ARENA_PANEL_CACHE", "1")   # cached in tmp_path/cache, next to the temp history
    for k in ("ALPACA_API_KEY", "ALPACA_SECRET_KEY", "PRIVATE_WORDS"):
        monkeypatch.delenv(k, raising=False)
    hist = History(tmp_path / "history", cal)
    monkeypatch.setattr(config, "HISTORY_DIR", hist.root)
    monkeypatch.setattr(_data, "INSIDER_DIR", tmp_path / "no-insiders")
    monkeypatch.setattr(_strategies, "_PURCHASES", None, raising=False)
    clock = {"now": _et(2026, 12, 31, 9, 0)}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"] if tz is None else clock["now"].astimezone(tz)

    class Day(date):
        @classmethod
        def today(cls):
            return clock["now"].date()
    for mod in (site, season, family_card):
        monkeypatch.setattr(mod, "datetime", Clock)
    monkeypatch.setattr(insights, "date", Day)
    weeks = site._weeks
    monkeypatch.setattr(site, "_weeks", lambda built, today=None: weeks(built, today or clock["now"].date()))
    monkeypatch.setattr(live, "live_quotes", lambda syms: ({s: v for s in syms if (v := hist.last_close(s))}, "dry-run"))
    monkeypatch.setattr(live, "_insider_data_ok", lambda: True)
    monkeypatch.setattr(live, "option_chain", dry_run.listed_chain)   # live options trade on real (here made-up) quotes only
    pick = {"now": claude_pick.load()}
    monkeypatch.setattr(claude_pick, "load", lambda: pick["now"])

    def sample(now):
        """Today's markets: two temperature markets of one event (one bet per game), a rain market, and a crime
        market the kid filter must skip. All close the next afternoon."""
        tag = now.strftime("%y%m%d")
        close = (now + timedelta(days=1)).astimezone(UTC).replace(hour=20, minute=0, second=0).isoformat().replace("+00:00", "Z")
        mk = lambda t, title, bid, vol, cat: kalshi.normalize({"ticker": t, "title": title, "yes_bid": bid, "yes_ask": bid + 2,
                                                               "volume_24h": vol, "close_time": close, "status": "open"}, cat)
        return [mk(f"KXHIGHQX-{tag}-T30", "Will Qxtown's high be above 30F tomorrow?", 47, 80000, "Climate and Weather"),
                mk(f"KXHIGHQX-{tag}-T35", "Will Qxtown's high be above 35F tomorrow?", 20, 80000, "Climate and Weather"),
                mk(f"KXRAINQX-{tag}", "Will it rain in Qxville tomorrow?", 40, 60000, "Climate and Weather"),
                mk(f"KXARREST-{tag}", "Will anyone be arrested at the parade?", 48, 9_000_000, "World")]

    def by_ticker(tickers):
        """An earlier day's markets settle from 10:30 AM ET (the 30F one yes, the rest no); until then they are
        closed with a last quote."""
        now, out = clock["now"], {}
        for t in tickers:
            tag = t.split("-")[1]
            if tag < now.strftime("%y%m%d") and now.hour * 60 + now.minute >= 630:
                out[t] = kalshi.normalize({"ticker": t, "title": "", "status": "settled", "result": "yes" if t.endswith("T30") else "no"}, None)
            else:
                m = next((m for m in sample(datetime.strptime(tag, "%y%m%d").replace(hour=12, tzinfo=cal.ET)) if m["ticker"] == t), None)
                if m:
                    out[t] = m
        return out
    monkeypatch.setattr(kalshi, "series_in", lambda cats: {"KXHIGHQX": "Climate and Weather", "KXRAINQX": "Climate and Weather"})
    monkeypatch.setattr(kalshi, "markets", lambda series, status="open", limit_pages=20, budget_s=None: sample(clock["now"]))
    monkeypatch.setattr(kalshi, "closing_soon", lambda series, min_hours, max_days, budget_s=45, limit_pages=40: sample(clock["now"]))
    monkeypatch.setattr(kalshi, "by_ticker", by_ticker)

    def tick(now):
        clock["now"] = now
        hist.extend_to(now.date() - timedelta(days=1))
        rep = live.tick(now)
        assert not [w for w in rep["warnings"] if "stale" not in w and "Magnum Opus held" not in w and w != "no active season"], (rep["time"], rep["warnings"])
        return rep

    def at(now):
        clock["now"] = now
    tick.at = at
    return store, hist, tick, pick


def _state(store, sid, cid):
    p = store / "seasons" / sid / "state" / f"{cid}.json"
    return json.loads(p.read_text()) if p.exists() else None


def _trades(store, sid, cid):
    p = store / "seasons" / sid / "ledger" / cid / "trades.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def _finite(o) -> bool:
    if isinstance(o, float):
        return math.isfinite(o)
    if isinstance(o, dict):
        return all(_finite(v) for v in o.values())
    if isinstance(o, list):
        return all(_finite(v) for v in o)
    return True


def _check_day(store, tmp_path, label, now):
    """What the owner would look at each evening: the site JSON, health, replay, and the private-words guard."""
    from arena import health, privacy, replay
    site = store / "site"
    summary = json.loads((site / "summary.json").read_text())
    moves = json.loads((site / "moves.json").read_text())   # its own file since Jan 1 (summary.json budget)
    assert _finite(summary), label
    assert "moves" not in summary, label
    summary["moves"] = moves
    for s in summary["seasons"]:
        for c in s["competitors"]:
            assert all(c.get(k) is not None for k in ("equity", "after_tax", "return_pct")), (label, s["id"], c["id"])
            f = site / c.get("detail", "-")
            if c.get("started") and s["mode"] != "combined" and f.is_file():
                d = json.loads(f.read_text())
                assert _finite(d), (label, c["detail"])
                if c.get("n_trades") and not c.get("benchmark"):
                    assert d.get("insights"), (label, c["detail"])
        if s["mode"] != "combined" and not s.get("slim"):   # slim: a finished practice run once Season 1 is on (no moves)
            traded = {c["id"] for c in s["competitors"] if c.get("n_trades")}
            assert traded <= {m["bot"] for m in summary["moves"].get(s["id"], [])}, (label, s["id"])   # nobody crowded out
    assert replay.check() == {}, label
    assert health.summary(1, now)["ledger_mismatches"] == [], label
    cp = tmp_path / "guard" / label
    shutil.copytree(site, cp)
    assert privacy.redact([str(cp)], privacy.pattern(privacy.words(PRIVATE))) == 0, label
    return summary, cp


def test_opening_week(week, tmp_path, monkeypatch):
    store, hist, tick, pick = week
    from arena import final, live, options, season, site
    import family_card
    base = dict(pick["now"])
    fresh = lambda d: pick.__setitem__("now", {**base, "as_of": d})

    # ---- Thu Dec 31: the practice run's last market day
    fresh("2026-12-30")
    tick(_et(2026, 12, 31, 9, 48))
    tick(_et(2026, 12, 31, 10, 3))
    tick.at(_et(2026, 12, 31, 20, 37))
    hist.extend_to(date(2026, 12, 31))
    assert final.finalize_all(_et(2026, 12, 31, 20, 37)) == {sid: {} for sid in PRACTICE + OFFICIAL}   # nothing has ended yet
    _check_day(store, tmp_path, "dec31", _et(2026, 12, 31, 20, 37))

    # ---- Sat Jan 2: entries close; the cards (first Saturday: the work card too)
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(json.dumps(ROSTER)))
    rep = tick(_et(2027, 1, 2, 9, 12))
    tick.at(_et(2027, 1, 2, 9, 41))
    site.build(live.public_report(rep))
    summary, guarded = _check_day(store, tmp_path, "jan2", _et(2027, 1, 2, 9, 41))
    gs = json.loads((guarded / "summary.json").read_text())
    league = next(s for s in gs["seasons"] if s["id"] == "family-league")
    assert {c["name"] for c in league["competitors"]} >= {"Test Pilot", "Qxrider B", "p03"}   # private word: shown by id
    page, caption, _ = family_card.build(gs, guarded, "example.invalid", now=_et(2027, 1, 2, 9, 41).astimezone(UTC))
    assert "Meet the bots" in page and "2 days until" in caption and "Qxzorbin" not in page
    page, caption, stamp = family_card.build_work(gs, "example.invalid")
    assert "December in review" in page and stamp == "2027-01" and "Test Pilot" not in page   # bots only, never the League
    fresh("2027-01-02")

    # ---- Sun Jan 3 23:59 the practice runs end: the next hourly tick (00:12, in the grace window) writes live finals
    fresh("2027-01-03")
    rep = tick(_et(2027, 1, 4, 0, 12))
    assert {r["id"] for r in rep["seasons"]} == set(PRACTICE)   # Season 1 and the League start at 9:30
    # Entries closed Jan 2: the first tick after records who is in (ids and recipe fingerprints only, no nicknames).
    lock = (store / "seasons" / "family-league" / "entries_lock.json").read_text()
    assert set(json.loads(lock)["players"]) == {"p01", "p02", "p03"} and "Qx" not in lock and "Test Pilot" not in lock
    for sid in PRACTICE:
        for cid in season.competitors(season.load(sid)):
            assert _state(store, sid, cid)["final"], (sid, cid)

    # ---- Mon Jan 4: opening day
    for hh, mm in ((9, 3), (9, 33), (9, 48), (10, 3), (16, 3)):
        rep = tick(_et(2027, 1, 4, hh, mm))
        # 9:03 is between seasons (the practice grace ended at 2 AM; Season 1 opens at 9:30): nothing runs.
        assert {r["id"] for r in rep["seasons"]} == (set() if hh == 9 and mm == 3 else set(OFFICIAL)), rep["time"]
        if (hh, mm) == (9, 33):
            assert not any(_trades(store, sid, cid) for sid in OFFICIAL for cid in season.competitors(season.load(sid)))
    for sid in OFFICIAL:
        s = season.load(sid)
        assert not [c for c, v in s["competitors"].items() if v.get("pending") and _trades(store, sid, c)]
        for cid in season.competitors(s):
            first = _trades(store, sid, cid)[0]["time"]
            assert first[:10] == "2027-01-04" and first >= ("2027-01-04T10:00" if cid == "crystal" else "2027-01-04T09:45"), (sid, cid, first)
    moon = _state(store, "season-1", "moonshot")
    opt = next(k for k in moon["lots"] if " " in k)
    u, exp, _, strike = options.parse(opt)
    # Picked from Jan 4's price (its own account, not the practice run's holding; the two can name the same contract).
    assert abs(strike / moon["last_prices"][u] - 1.15) < 0.05 and 21 <= (exp - date(2027, 1, 4)).days <= 50
    assert _state(store, "season-1", "claude")["last_targets"] == {k: v for k, v in base["targets"].items() if v > 0}
    lg = season.load("family-league")
    for cid in ("p01", "p02", "p03"):
        st = _state(store, "family-league", cid)
        eq = st["cash"] + sum(l["qty"] * st["last_prices"][s] for s, ls in st["lots"].items() for l in ls)
        held = {s: sum(l["qty"] for l in ls) * st["last_prices"][s] / eq for s, ls in st["lots"].items()}
        want = lg["competitors"][cid]["params"]["holdings"]
        assert set(held) == set(want) and all(abs(held[s] - w) < 0.03 for s, w in want.items()), (cid, held, want)
    # The nightly job: the practice runs' official finals from Dec 31's closes (crypto: Jan 3).
    tick.at(_et(2027, 1, 4, 20, 37))
    hist.extend_to(date(2027, 1, 4))
    final.finalize_all(_et(2027, 1, 4, 20, 37))
    for sid in PRACTICE:
        for cid in season.competitors(season.load(sid)):
            st = _state(store, sid, cid)
            assert st["final"]["source"] == ("live" if st.get("kind") == "event" else "official_close"), (sid, cid)
    site.build(live.public_report(rep))
    summary, _ = _check_day(store, tmp_path, "jan4", _et(2027, 1, 4, 20, 37))
    by = {s["id"]: s for s in summary["seasons"]}
    assert all(by[sid]["status"] == "finished" and by[sid]["awards"] for sid in PRACTICE)
    assert all(by[sid]["slim"] and sid not in summary["moves"] for sid in PRACTICE)   # standings only (summary.json budget)
    assert by["season-1"]["status"] == "live" and by["season-1"]["award_race"]
    fresh("2027-01-04")

    # ---- Tue Jan 5: yesterday's bets settle mid-morning, in market hours
    for hh, mm in ((9, 48), (10, 3), (10, 33)):
        tick(_et(2027, 1, 5, hh, mm))
    settled = [t for t in _trades(store, "season-1", "crystal") if t["side"] == "settle"]
    assert settled and all(t["time"] >= "2027-01-05T10:30" for t in settled)
    assert not any(k.split("-")[1] == "270104" for k in _state(store, "season-1", "crystal")["positions"])
    # One game, one bet: never both temperature markets of the same day.
    bets = {t["sym"].split(":")[0] for t in _trades(store, "season-1", "crystal") if t["side"] == "buy"}
    assert not any({f"KXHIGHQX-{d}-T30", f"KXHIGHQX-{d}-T35"} <= bets for d in ("270104", "270105"))

    # ---- Wed Jan 6: the nightly session missed several nights (a pick from Dec 21): Claude's Pick holds
    pick["now"] = {**base, "as_of": "2026-12-21"}   # pinned: the committed pick moves every night
    n = len(_trades(store, "season-1", "claude"))
    rep = tick(_et(2027, 1, 6, 9, 48))
    assert "Magnum Opus held: no fresh pick" in rep["warnings"] and len(_trades(store, "season-1", "claude")) == n

    # ---- Fri Jan 8 and the Friday tuning check, then Sat Jan 9: the first "Week 1" card
    fresh("2027-01-07")
    tick(_et(2027, 1, 8, 9, 48))
    from arena import tuning
    assert tuning.violations(tuning.config.strategies(), tuning.load_snapshot()) == []
    rep = tick(_et(2027, 1, 9, 9, 12))
    tick.at(_et(2027, 1, 9, 9, 41))
    site.build(live.public_report(rep))
    summary, guarded = _check_day(store, tmp_path, "jan9", _et(2027, 1, 9, 9, 41))
    assert [w["week"] for w in summary["weeks"]["season-1"]] == ["2027-01-04"]   # the week just played counts
    assert all(w["week"] <= "2026-12-28" for w in summary["weeks"]["rehearsal"])   # nothing after the practice end
    gs = json.loads((guarded / "summary.json").read_text())
    page, caption, stamp = family_card.build(gs, guarded, "example.invalid", now=_et(2027, 1, 9, 9, 41).astimezone(UTC))
    assert caption.startswith("Week 1 in the AI Trading Arena") and "Bot of the week" in page and stamp == "2027-01-09"
    assert "Qxzorbin" not in page
