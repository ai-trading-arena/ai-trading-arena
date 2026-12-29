"""Dress rehearsal: run real trading ticks with every bot against a throwaway store, with no network.

Quotes come from the last daily close in data/history; prediction markets are a small sample (including a
sports market the kid-friendly filter must skip). Used by tests/test_tick_dryrun.py and scripts/ui_smoke.py.

    python scripts/dry_run.py <store_dir>
    python scripts/dry_run.py <store_dir> --at 2026-12-23T10:00   # one tick at that ET time, exit 1 if nothing saved

The --at form is the offline tick scripts/tick_update.sh runs when ARENA_DRY_RUN_AT is set. The release check
(scripts/release_check.py) uses it for its market-hours passes on a copy of the real data (the next trading day's
9:46 and 10:05 ET), and tests use it to run the check without the network. It also lists a made-up option chain
(model prices with a bid/ask spread, every Friday and strike step), so Moonshot's snap-to-listed and market-price
code runs as it does with Alpaca's real chain.
"""
from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

START = datetime(2026, 12, 21, 10, 0, tzinfo=ZoneInfo("America/New_York"))   # the rehearsal's first tick (ET, as arena.calendar.ET)
SAMPLE_LEAGUE = ('{"competitors":{"p01":{"name":"Test Pilot","goal":null,"params":{"type":"recipe","holdings":'
                 '{"QQQ":0.5,"SPY":0.5},"rebalance":"monthly","trailing_stop":0.15,"stop_basis":"purchase","park_in":"SPY"}}}}')


_ROSTER_DIR: Path | None = None


def roster_file(text: str = SAMPLE_LEAGUE) -> str:
    """A scratch League roster file holding `text` (a path for ARENA_ROSTER_FILE). Rehearsals and tests use it so they
    never read the real roster, config/league_roster.json. One file per distinct text, in this process's temp dir."""
    global _ROSTER_DIR
    import atexit
    import hashlib
    import shutil
    import tempfile
    if _ROSTER_DIR is None or not _ROSTER_DIR.exists():
        _ROSTER_DIR = Path(tempfile.mkdtemp(prefix="arena-roster-"))
        atexit.register(shutil.rmtree, _ROSTER_DIR, True)
    f = _ROSTER_DIR / f"roster-{hashlib.sha256(text.encode()).hexdigest()[:16]}.json"
    if not f.exists():
        f.write_text(text, encoding="utf-8")
    return str(f)


def use_sample_league(mp, text: str = SAMPLE_LEAGUE) -> str:
    """Tests: point every season's League roster at a scratch copy of `text` (the sample League by default) through
    pytest's monkeypatch `mp`, and return its path. One place for the setup 16 test files repeated (backlog T1)."""
    path = roster_file(text)
    mp.setenv("ARENA_ROSTER_FILE", path)
    return path


def listed_chain(under: str, exp_from, exp_to, spot: float, kind: str = "C") -> dict:
    """A made-up option chain in data.option_chain's shape ({"NUGT 2027-01-22 C 122": (bid, ask)}): every Friday
    in the window, strikes from half to twice the spot, priced by the backtest's model with its spread."""
    from datetime import timedelta as td
    from arena import options as opt
    out, d = {}, opt.expiry_on_or_after(exp_from)
    step = opt.strike_step(spot)
    lo, hi = opt.round_strike(spot * 0.5, spot), spot * 2.0
    while d <= exp_to:
        k = lo
        while k <= hi:
            sym = opt.make_symbol(under, d, kind, k)
            bid, _, ask = opt.model_quote(sym, spot, exp_from, 0.6)
            out[sym] = (round(bid, 2), round(ask, 2))
            k = round(k + step, 2)
        d += td(days=7)
    return out


def offline_fakes(times: list | None = None, listed_options: bool = True, settled: bool = False) -> dict:
    """The stand-ins a rehearsal tick runs with, as {(module, attribute name): stand-in}: quotes from the last daily
    close, a small sample of prediction markets (the --at form also gets listed_chain). `times` sets when the sample
    markets close (after the last of them); `settled`: held markets read as settled YES (the rehearsal's later days)."""
    import pandas as pd
    from arena import calendar as cal, data, kalshi, live

    def quotes(syms):
        out = {}
        for s in syms:
            for d in (data.config.HISTORY_DIR, data.INSIDER_DIR / "prices"):
                f = d / f"{s.replace('^', '_')}.csv"
                if f.exists():
                    out[s] = float(pd.read_csv(f)["Close"].dropna().iloc[-1])
                    break
        return out, "dry-run"

    base = max(times).replace(tzinfo=cal.ET) if times else START   # sample markets stay open past the last tick
    close = (base + timedelta(days=1)).astimezone(timezone.utc).replace(hour=20).isoformat().replace("+00:00", "Z")
    sample = [kalshi.normalize({"ticker": f"KXHIGHCHI-T{t}", "title": f"Will Chicago's high be above {t}F tomorrow?", "yes_bid": b,
                               "yes_ask": b + 2, "volume_24h": 80000, "close_time": close, "status": "open"}, "Climate and Weather")
              for t, b in ((30, 47), (35, 20))]
    sample.append(kalshi.normalize({"ticker": "KXARREST", "title": "Will anyone be arrested at the parade?", "yes_bid": 48, "yes_ask": 50,
                                    "volume_24h": 9_000_000, "close_time": close}, "World"))
    out = {(live, "live_quotes"): quotes,
           (live, "_insider_data_ok"): lambda: True,   # CI has no insider-data download: Whale Watcher uses its fallback, as before
           (kalshi, "series_in"): lambda cats: {"KXHIGHCHI": "Climate and Weather"},
           (kalshi, "markets"): lambda series, status="open", limit_pages=20, budget_s=None: sample,
           (kalshi, "closing_soon"): lambda series, min_hours, max_days, budget_s=45, limit_pages=40: sample,
           (kalshi, "by_ticker"): _settled if settled else (lambda t: {})}
    if listed_options:
        out[(live, "option_chain")] = listed_chain
    return out


def _settled(tickers) -> dict:
    from arena import kalshi
    return {x: kalshi.normalize({"ticker": x, "title": "", "status": "settled", "result": "yes"}, None) for x in tickers}


def stay_offline(monkeypatch, times: list | None = None, listed_options: bool = True, settled: bool = False) -> None:
    """Install offline_fakes with a pytest monkeypatch, for a test that runs more ticks of its own after run()
    (they are undone when that test ends)."""
    for (m, n), v in offline_fakes(times, listed_options, settled).items():
        monkeypatch.setattr(m, n, v)


def run(store: str, days: int = 2, times: list | None = None, listed_options: bool = True,
        monkeypatch=None) -> list[dict]:
    """Ticks on `days` consecutive days from Dec 21, 2026 10:00 ET, or at the given ET datetimes (opening-day tests).
    `listed_options`: Moonshot sees listed_chain instead of Alpaca's chain (on by default since Dec 28: live trading
    uses real quotes only, so an offline rehearsal needs a made-up listed chain to trade options at all; the
    rehearsal's model-only pricing stays as it was).

    The offline stand-ins replace arena.live's and arena.kalshi's functions only while these ticks run; the real
    ones are back afterwards (Dec 24: they used to stay, so a later test's result depended on the test order). A
    test that keeps ticking after this passes its `monkeypatch`: the stand-ins then stay until that test ends."""
    os.environ["STORE_DIR"] = store
    from arena import calendar as cal, kalshi, live, season
    if not season.file_has_players():   # no League players in the roster file: the sample stands in
        os.environ[season.ROSTER_FILE_ENV] = roster_file()
    with _swapped(offline_fakes(times, listed_options), monkeypatch) as put:
        if times:
            return [live.tick(t.replace(tzinfo=cal.ET) if t.tzinfo is None else t) for t in times]
        reports = [live.tick(START)]
        put(kalshi, "by_ticker", _settled)
        for k in range(1, days):
            reports.append(live.tick(START + timedelta(days=k)))
        return reports


@contextmanager
def _swapped(fakes: dict, monkeypatch=None):
    """Replace module attributes ({(module, name): stand-in}) inside the block, and put every original back after it,
    including ones replaced again inside the block through the `put` it yields. With a pytest monkeypatch the
    stand-ins are set through it instead, so they stay until the test ends."""
    if monkeypatch is not None:
        for (m, n), v in fakes.items():
            monkeypatch.setattr(m, n, v)
        yield monkeypatch.setattr
        return
    saved = {(m, n): getattr(m, n) for m, n in fakes}

    def put(m, n, v):
        saved.setdefault((m, n), getattr(m, n))
        setattr(m, n, v)
    try:
        for (m, n), v in fakes.items():
            setattr(m, n, v)
        yield put
    finally:
        for (m, n), v in saved.items():
            setattr(m, n, v)


if __name__ == "__main__":
    import tempfile
    if len(sys.argv) == 4 and sys.argv[2] == "--at":
        import json
        from arena import live
        rep = run(sys.argv[1], times=[datetime.fromisoformat(sys.argv[3])], listed_options=True)[0]
        print(json.dumps(live.public_report(rep), indent=1))   # as arena.live prints it
        sys.exit(1 if rep.get("nothing_saved") else 0)
    for r in run(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="arena-dry-")):
        print(r["time"], "warnings:", r["warnings"])
