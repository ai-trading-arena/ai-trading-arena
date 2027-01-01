"""A whole season walked with a fake clock, so season-end bugs show up months before Apr 2 2027.

Real ticks against a throwaway store with no network (the dress-rehearsal approach of scripts/dry_run.py): quotes are
the last daily close in a temp copy of data/history, which grows one synthetic bar per day as the clock moves (what the
nightly job would add), and Crystal Ball sees a few sample Kalshi markets that settle the day after they close. Only
the moments that matter are ticked:

  Dec 31 practice ticks, Jan 1 holiday, Jan 2-3 weekend (crypto only), the practice runs' end, opening day Jan 4
  (9:35, 9:50, 10:05, 15:55, 16:05), Friday Jan 8, the MLK holiday Jan 18 and the day after, the DST switch
  (Fri Mar 12 in EST, Mon Mar 15 in EDT, both given in UTC), the last day Apr 2 (15:55, and 16:10 in the grace
  window) and Saturday Apr 3, after every season has ended.
"""
import json
import math
import random
import shutil
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

import dry_run  # noqa: E402

# The dry run's test player, with a slice of Bitcoin so crypto finals are covered too.
LEAGUE = ('{"competitors":{"p01":{"name":"Test Pilot","goal":null,"params":{"type":"recipe","holdings":'
          '{"QQQ":0.4,"SPY":0.4,"BTC-USD":0.2},"rebalance":"monthly","trailing_stop":0.15,"stop_basis":"purchase","park_in":"SPY"}}}}')
UTC = timezone.utc
END = date(2027, 4, 2)
PRACTICE = ("rehearsal", "family-practice")
OFFICIAL = ("season-1", "family-league")


class History:
    """A temp copy of data/history, extended a day at a time with a seeded random walk (stocks on trading days,
    crypto every day) through Apr 2 2027."""

    def __init__(self, root: Path, cal):
        shutil.copytree(self.src(), root)
        self.root, self.rows, self.upto = root, {}, {}
        rng = random.Random(2027)
        for f in sorted(root.glob("*.csv")):
            df = pd.read_csv(f)
            last = df.iloc[-1]
            crypto = f.stem.endswith("-USD")
            d, px, rows = date.fromisoformat(last["Date"]), float(last["Close"]), []
            vol = float(last["Volume"]) if last["Volume"] == last["Volume"] else 0.0
            while d < END:
                d += timedelta(days=1)
                if not (crypto or cal.is_trading_day(d)):
                    continue
                new = px * math.exp(rng.gauss(0.0003, 0.012))
                rows.append((d, f"{d},{px:.6f},{max(px, new) * 1.003:.6f},{min(px, new) * 0.997:.6f},{new:.6f},{vol:.0f}\n", new))
                px = new
            self.rows[f] = rows
            self.upto[f] = 0
            if not f.read_text().endswith("\n"):
                f.write_text(f.read_text() + "\n")

    @staticmethod
    def src() -> Path:
        from arena import config
        return config.HISTORY_DIR

    def extend_to(self, day: date) -> None:
        """Bars through `day` (the nightly job after that day's close)."""
        for f, rows in self.rows.items():
            i = self.upto[f]
            new = [r for r in rows[i:] if r[0] <= day]
            if new:
                with f.open("a") as fh:
                    fh.writelines(r[1] for r in new)
                self.upto[f] = i + len(new)

    def close(self, sym: str, day: date) -> float:
        f = self.root / f"{sym.replace('^', '_')}.csv"
        made = [c for d, _, c in self.rows[f] if d == day]
        if made:
            return made[0]
        # A real close the history already had before the made-up days began (Jan 1: the nightly saved Dec 31's).
        real = pd.read_csv(f, index_col=0)["Close"]
        return float(real[day.isoformat()])

    def last_close(self, sym: str) -> float | None:
        f = self.root / f"{sym.replace('^', '_')}.csv"
        if f not in self.rows:
            return None
        i = self.upto[f]
        if i:
            return self.rows[f][i - 1][2]
        return float(pd.read_csv(f)["Close"].dropna().iloc[-1])


def _et(y, m, d, hh, mm, ss=0):
    from arena import calendar as cal
    return datetime(y, m, d, hh, mm, ss, tzinfo=cal.ET)


def _utc(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=UTC)


@pytest.fixture
def walk(tmp_path, monkeypatch):
    """The fake clock, feeds and store. Returns (store dir, history, tick(now) -> report)."""
    from arena import calendar as cal, claude_pick, config, kalshi, live, site
    store = tmp_path / "store"
    monkeypatch.setenv("STORE_DIR", str(store))
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(LEAGUE))
    for k in ("ALPACA_API_KEY", "ALPACA_SECRET_KEY"):
        monkeypatch.delenv(k, raising=False)
    hist = History(tmp_path / "history", cal)
    monkeypatch.setattr(config, "HISTORY_DIR", hist.root)
    # Same run everywhere: ignore a local copy of the insider data (CI has none; with it, every simulated
    # day reloads ~840 extra price files and the walk takes 8 minutes instead of 1 to 2).
    from arena import data as _data, strategies as _strategies
    monkeypatch.setattr(_data, "INSIDER_DIR", tmp_path / "no-insiders")
    monkeypatch.setattr(_strategies, "_PURCHASES", None, raising=False)
    monkeypatch.setenv("ARENA_PANEL_CACHE", "0")
    clock = {"now": _et(2026, 12, 31, 9, 0)}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"] if tz is None else clock["now"].astimezone(tz)
    monkeypatch.setattr(site, "datetime", Clock)   # the dashboard's live/finished status follows the fake clock

    def quotes(syms):
        out = {s: hist.last_close(s) for s in syms}
        return {s: v for s, v in out.items() if v}, "dry-run"
    monkeypatch.setattr(live, "live_quotes", quotes)
    monkeypatch.setattr(live, "_insider_data_ok", lambda: True)
    monkeypatch.setattr(live, "option_chain", dry_run.listed_chain)   # live options trade on real (here made-up) quotes only
    pick = claude_pick.load()
    monkeypatch.setattr(claude_pick, "load", lambda: {**pick, "as_of": clock["now"].date().isoformat()})   # a fresh pick every night

    def sample(now):
        """Today's markets: two weather markets closing tomorrow, and a crime market the kid filter must skip."""
        tag = now.strftime("%y%m%d")
        close = (now + timedelta(days=1)).astimezone(UTC).replace(hour=20, minute=0, second=0).isoformat().replace("+00:00", "Z")
        out = [kalshi.normalize({"ticker": f"KXHIGHCHI-{tag}-T{t}", "title": f"Will Chicago's high be above {t}F tomorrow?",
                                 "yes_bid": b, "yes_ask": b + 2, "volume_24h": 80000, "close_time": close, "status": "open"},
                                "Climate and Weather") for t, b in ((30, 47), (35, 20))]
        out.append(kalshi.normalize({"ticker": f"KXARREST-{tag}", "title": "Will anyone be arrested at the parade?", "yes_bid": 48,
                                     "yes_ask": 50, "volume_24h": 9_000_000, "close_time": close}, "World"))
        return out

    def by_ticker(tickers):
        """Markets from an earlier day have settled (the 30F one yes, the 35F one no); today's are still open."""
        out, today = {}, clock["now"].strftime("%y%m%d")
        for t in tickers:
            tag = t.split("-")[1]
            if tag < today:
                out[t] = kalshi.normalize({"ticker": t, "title": "", "status": "settled", "result": "yes" if t.endswith("T30") else "no"}, None)
            else:
                out[t] = next(m for m in sample(clock["now"]) if m["ticker"] == t)
        return out
    monkeypatch.setattr(kalshi, "series_in", lambda cats: {"KXHIGHCHI": "Climate and Weather"})
    monkeypatch.setattr(kalshi, "markets", lambda series, status="open", limit_pages=20, budget_s=None: sample(clock["now"]))
    monkeypatch.setattr(kalshi, "closing_soon", lambda series, min_hours, max_days, budget_s=45, limit_pages=40: sample(clock["now"]))
    monkeypatch.setattr(kalshi, "by_ticker", by_ticker)

    def tick(now):
        clock["now"] = now.astimezone(cal.ET)
        hist.extend_to(clock["now"].date() - timedelta(days=1))   # the nightly job has added yesterday's bar
        return live.tick(now)

    def at(now):
        clock["now"] = now.astimezone(cal.ET)
    tick.at = at
    return store, hist, tick


def _state(store: Path, sid: str, cid: str) -> dict:
    return json.loads((store / "seasons" / sid / "state" / f"{cid}.json").read_text())


def _trades(store: Path, sid: str, cid: str) -> list[dict]:
    p = store / "seasons" / sid / "ledger" / cid / "trades.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def _crypto(sym: str) -> bool:
    from arena import config
    return config.sym_info(sym)["class"] == "crypto"


def test_season_walk(walk):
    store, hist, tick = walk
    from arena import calendar as cal, final, replay, season
    comps = {sid: list(season.competitors(season.load(sid))) for sid in PRACTICE + OFFICIAL}
    stock = {sid: {c for c in comps[sid] if season.strategy_params(season.load(sid)["competitors"][c]).get("type") != "prediction"}
             for sid in OFFICIAL}   # Crystal Ball looks for bets from 10:00 instead
    ticks = []

    def run(now):
        rep = tick(now)
        ticks.append(rep)
        assert not [w for w in rep["warnings"] if "stale" not in w and w != "no active season"], (rep["time"], rep["warnings"])
        return rep

    def decided(sid, day):
        return {cid for cid in comps[sid] if (store / "seasons" / sid / "state" / f"{cid}.json").exists()
                and _state(store, sid, cid).get("last_decision") == day}

    # ---- the practice runs' last days
    run(_et(2026, 12, 31, 10, 5))
    run(_et(2026, 12, 31, 16, 5))
    for sid in PRACTICE:
        assert decided(sid, "2026-12-31") == set(comps[sid]), sid
    run(_et(2027, 1, 1, 12, 0))                  # New Year's Day: closed
    run(_et(2027, 1, 2, 12, 0))                  # weekend: crypto only
    run(_et(2027, 1, 3, 12, 0))
    run(_et(2027, 1, 3, 23, 59, 30))             # after the practice end (23:59), inside the grace window
    for sid in PRACTICE:
        for cid in comps[sid]:
            assert _state(store, sid, cid)["final"]["source"] == "live", (sid, cid)

    # ---- opening day
    for hh, mm in ((9, 35), (9, 50), (10, 5), (15, 55), (16, 5)):
        rep = run(_et(2027, 1, 4, hh, mm))
        assert {r["id"] for r in rep["seasons"]} == set(OFFICIAL), rep["time"]   # the practice runs are over
        if (hh, mm) == (9, 35):
            for sid in OFFICIAL:
                assert not list((store / "seasons" / sid / "ledger").rglob("trades.jsonl")), sid
    for sid in OFFICIAL:
        for cid in comps[sid]:
            tr = _trades(store, sid, cid)
            assert tr and tr[0]["time"][:10] == "2027-01-04", (sid, cid)
            assert tr[0]["time"] >= ("2027-01-04T10:00" if cid == "crystal" else "2027-01-04T09:45"), (sid, cid, tr[0]["time"])

    # The practice runs' official finals, from the nightly job after the opening day.
    hist.extend_to(date(2027, 1, 4))
    res = final.finalize_all(_et(2027, 1, 4, 21, 37))
    assert res["season-1"] == {} and res["family-league"] == {}
    for sid in PRACTICE:
        for cid in comps[sid]:
            st = _state(store, sid, cid)
            f = st["final"]
            if st.get("kind") == "event":
                assert f["source"] == "live", (sid, cid)
                continue
            assert f["source"] == "official_close" and f["close_date"] == "2026-12-31" and not f.get("unpriced"), (sid, cid, f)
            for sym in (k for k in st["lots"] if " " not in k):   # options: real bid or intrinsic (test_final)
                # v5: crypto at the quote of the first update after the end (23:59:30, inside 30 minutes)
                want = st["close_quotes"]["px"][sym] if _crypto(sym) else hist.close(sym, date(2026, 12, 31))
                assert st["last_prices"][sym] == pytest.approx(want), (sid, cid, sym)
    p01 = _state(store, "family-practice", "p01")
    assert any(_crypto(s) for s in p01["lots"])
    qt = datetime.fromisoformat(p01["final"]["crypto_quote_t"]).astimezone(final.cal.ET)
    assert (qt.date(), qt.hour) == (date(2027, 1, 3), 23) and p01["final"]["crypto_quoted"] == ["BTC-USD"]

    # ---- ordinary days: Friday of week 1, the MLK holiday and the day after
    run(_et(2027, 1, 8, 10, 0))
    run(_et(2027, 1, 18, 12, 0))
    for sid in OFFICIAL:
        assert not decided(sid, "2027-01-18") & stock[sid], sid   # Crystal Ball bets every day, like its backtest
    run(_et(2027, 1, 19, 10, 0))
    for sid in OFFICIAL:
        assert decided(sid, "2027-01-19") == set(comps[sid]), sid

    # ---- the DST switch: the decision waits for 9:45 New York time, in EST and in EDT (clock given in UTC)
    run(_utc(2027, 3, 12, 14, 40))               # 9:40 EST
    for sid in OFFICIAL:
        assert not decided(sid, "2027-03-12"), sid
    run(_utc(2027, 3, 12, 14, 50))               # 9:50 EST
    for sid in OFFICIAL:
        assert decided(sid, "2027-03-12") == stock[sid], sid
    rep = run(_utc(2027, 3, 15, 13, 40))         # 9:40 EDT: the market is open, but it's before decision time
    assert rep["session"] == "regular" and rep["time"] == "2027-03-15T09:40:00-04:00"
    for sid in OFFICIAL:
        assert not decided(sid, "2027-03-15"), sid
    run(_utc(2027, 3, 15, 13, 50))               # 9:50 EDT
    for sid in OFFICIAL:
        assert decided(sid, "2027-03-15") == stock[sid], sid

    # ---- the last day: trades before the bell, a provisional final after it
    run(_et(2027, 4, 2, 15, 55))
    for sid in OFFICIAL:
        assert decided(sid, "2027-04-02") == set(comps[sid]), sid
        assert not any(_state(store, sid, cid).get("final") for cid in comps[sid]), sid
    rep = run(_et(2027, 4, 2, 16, 10))
    assert {r["id"] for r in rep["seasons"]} == set(OFFICIAL)
    for sid in OFFICIAL:
        for cid in comps[sid]:
            assert _state(store, sid, cid)["final"]["source"] == "live", (sid, cid)
            assert not [t for t in _trades(store, sid, cid) if t["time"] >= "2027-04-02T16:00"], (sid, cid)

    # Official finals from Apr 2's closes (crypto at the quote of the first update after the 4:00 PM bell, v5).
    hist.extend_to(END)
    tick.at(_et(2027, 4, 2, 21, 37))
    res = final.finalize_all(_et(2027, 4, 2, 21, 37))
    assert all(v == "already official" or (isinstance(v, str) and "prediction" in v) for sid in PRACTICE for v in res[sid].values())
    for sid in OFFICIAL:
        assert set(res[sid]) == set(comps[sid]), sid
        for cid in comps[sid]:
            st = _state(store, sid, cid)
            f = st["final"]
            if st.get("kind") == "event":
                assert f["source"] == "live", (sid, cid)
                continue
            assert f["source"] == "official_close" and f["close_date"] == "2027-04-02", (sid, cid, f)
            assert f["t"] == "2027-04-02T16:00:00-04:00" and not f.get("unpriced"), (sid, cid, f)
            for sym in st["lots"]:
                if " " not in sym:   # v5: crypto at the 4:05 PM update's quote, everything else at the Apr 2 close
                    want = st["close_quotes"]["px"][sym] if _crypto(sym) and f.get("crypto_quote_t") else hist.close(sym, END)
                    assert st["last_prices"][sym] == pytest.approx(want), (sid, cid, sym)
    hodl = _state(store, "season-1", "crypto_breakout")
    if any(_crypto(s) for s in hodl["lots"]):   # held a coin at the bell: priced at the 4:05 PM quote
        qt = datetime.fromisoformat(hodl["final"]["crypto_quote_t"]).astimezone(final.cal.ET)
        assert (qt.date(), qt.hour, qt.minute // 30) == (END, 16, 0), hodl["final"]
    snap = {p: p.read_bytes() for p in sorted((store / "seasons").rglob("*.json"))}
    final.finalize_all(_et(2027, 4, 3, 21, 37))
    assert {p: p.read_bytes() for p in sorted((store / "seasons").rglob("*.json"))} == snap   # idempotent

    # ---- Saturday Apr 3: every season is over; the dashboard shows the final results and awards
    rep = run(_et(2027, 4, 3, 10, 0))
    assert rep["warnings"] == ["no active season"] and not rep["seasons"]
    summary = json.loads((store / "site" / "summary.json").read_text())
    by_id = {s["id"]: s for s in summary["seasons"]}
    for sid in PRACTICE + OFFICIAL:
        s = by_id[sid]
        assert s["status"] == "finished" and s["awards"], sid
        assert all(a["name"] and a["detail"] for a in s["awards"]), sid
        for c in s["competitors"]:
            if c.get("pending"):
                continue
            assert c["started"] and c["final"], (sid, c["id"])
            if c["final"]["source"] == "official_close":
                assert c["after_tax"] == pytest.approx(c["final"]["after_tax"], abs=0.01), (sid, c["id"])
    s1 = {c["id"]: c for c in by_id["season-1"]["competitors"]}
    assert s1["sp500"]["final"]["source"] == "official_close" and s1["sp500"]["final"]["close_date"] == "2027-04-02"
    assert "family-league" in by_id and all(c["id"] in ("sp500", "p01") for c in by_id["family-league"]["competitors"])

    # ---- the whole walk
    for sid in PRACTICE + OFFICIAL:
        for cid in comps[sid]:
            for t in _trades(store, sid, cid):
                when = datetime.fromisoformat(t["time"])
                if cal.session(when) == "regular" or str(t.get("side", "")).lower() in ("settle", "expire"):
                    continue
                # Off hours, weekends and holidays: only crypto trades (and Crystal Ball's bets: Kalshi never closes).
                assert _crypto(t["sym"]) or _state(store, sid, cid).get("kind") == "event", (sid, cid, t)
    assert replay.check() == {}
    runs = [json.loads(x) for f in sorted((store / "runs").glob("*.jsonl")) for x in f.read_text().splitlines()]
    assert [r["t"] for r in runs] == [r["time"] for r in ticks]
    assert [r["session"] for r in runs] == [r["session"] for r in ticks]
