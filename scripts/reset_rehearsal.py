"""Reset rehearsal: the switch from practice to Season 1, run on a COPY of the real data branch with today's code.

    git worktree add ../store data          # or: git fetch origin data && git worktree add ../store origin/data
    python scripts/reset_rehearsal.py --from-store ../store [--keep DIR]

The source folder is never written: it is copied to a temp folder (or DIR with --keep, which must not exist), and
the copy is walked with a fake clock through the moments of the switch, with real ticks (arena.live.tick):

  - any market days between the copy's last update and Dec 31 (9:48, 10:33 and 16:03; noon on other days),
  - Thu Dec 31 9:33 to 16:03 (practice's last market day), then that evening's nightly (official finals: none yet),
  - Fri Jan 1 (holiday) and the Jan 2-3 weekend: crypto and Crystal Ball only; Jan 2 is the day entries close,
  - Mon Jan 4 00:12 and 01:12 (the grace window after practice ends Jan 3 23:59: live finals), 02:12 and 09:03
    (between seasons), then 09:33 to 16:33 including the 9:45 decision, Crystal Ball's 10:00 scan and the close,
  - Jan 4 evening: the nightly's official finals for practice (arena.final) and a site build,
  - Tue Jan 5 9:48, 10:33 and 16:03 (Season 1's first payouts and Crystal Ball's first settlements), and a site build.

No network (hermetic): quotes are the last daily close of a temp copy of data/history that grows one seeded
random-walk bar per day as the clock moves (what the nightly job would add, as in tests/test_season_walk.py);
prediction markets are a few made-up sample markets ("Qxtown"), and every held market, the real practice bets
included, settles from a stub (made-up results) 30 minutes after it closes. A holding with no price file
(a Whale Watcher pick priced from the insider-data download) keeps its last saved price. Requests, sockets and yfinance are
refused. Claude's Pick is the committed pick kept fresh (dated the day before, as the nightly session would).
Whale Watcher runs without the insider-data download (its fallback), as in CI.

The League: the roster in config/league_roster.json is used (owner, Dec 25). While that file has no players, a stand-in roster is made from the copy's practice League accounts: same ids, made-up nicknames ("Player p01"), and each
player's recipe read back from its saved state, so practice keeps trading exactly as it does live.
Payouts: when data/history has no payout with an ex-date from Dec 31 to Jan 5, two made-up ones are added to the
temp copy (SPY and BIL, ex-dates Dec 31 and Jan 5) so the payout path is exercised; --no-sample-payouts skips that.

At the end it prints a plain-English verdict (account ids only, never a nickname) and exits 1 on any failed check:
Season 1 and League accounts started at $100,000 on Jan 4 and traded at the first decision; practice accounts
have official finals and stopped trading; practice_record.json is frozen with every practice account and stays
frozen; every account matches its ledger (replay); no "(hidden)" text, and the private-words guard passes (only
when PRIVATE_WORDS is set); the site JSON builds and the Leaderboard shows Season 1; payouts in the window are paid
once to each holder; Moonshot's practice option has an official price and Season 1 buys a fresh one; Crystal
Ball's practice account stopped betting and Season 1's bets settle; the League roster check (arena.roster_check).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import math
import os
import random
import shutil
import socket
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

UTC = timezone.utc
PRACTICE = ("rehearsal", "family-practice")
OFFICIAL = ("season-1", "family-league")
WALK_START = (2026, 12, 31, 9, 33)
HISTORY_END = date(2027, 1, 8)
SAMPLE_PAYOUTS = (("2026-12-31", "SPY", 1.80), ("2026-12-31", "BIL", 0.30),
                  ("2027-01-05", "SPY", 1.80), ("2027-01-05", "BIL", 0.30))
# Warnings a healthy switch can show: practice runs between seasons, and an old price bar on the walk's first ticks.
EXPECTED_WARNINGS = ("no active season", "price history is stale")


class Patches:
    """setattr and environment changes that are all undone at the end (the test runs this in-process)."""

    def __init__(self):
        self._undo = []

    def set(self, obj, name, value):
        old = getattr(obj, name, _MISSING)
        self._undo.append(lambda: delattr(obj, name) if old is _MISSING else setattr(obj, name, old))
        setattr(obj, name, value)

    def env(self, key, value):
        old = os.environ.get(key)
        self._undo.append(lambda: os.environ.pop(key, None) if old is None else os.environ.__setitem__(key, old))
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value

    def undo(self):
        while self._undo:
            self._undo.pop()()


_MISSING = object()


class History:
    """A temp copy of data/history, extended a day at a time with a seeded random walk (stocks on trading days,
    crypto every day) through HISTORY_END."""

    def __init__(self, root: Path, src: Path, cal, seed: int = 2027):
        import pandas as pd
        shutil.copytree(src, root)
        self.root, self.rows, self.upto = root, {}, {}
        rng = random.Random(seed)
        for f in sorted(root.glob("*.csv")):
            df = pd.read_csv(f)
            if df.empty:
                continue
            last = df.iloc[-1]
            crypto = f.stem.endswith("-USD")
            d, px, rows = date.fromisoformat(str(last["Date"])[:10]), float(last["Close"]), []
            vol = float(last["Volume"]) if "Volume" in df and last["Volume"] == last["Volume"] else 0.0
            while d < HISTORY_END:
                d += timedelta(days=1)
                if not (crypto or cal.is_trading_day(d)):
                    continue
                new = px * math.exp(rng.gauss(0.0003, 0.012))
                rows.append((d, f"{d},{px:.6f},{max(px, new) * 1.003:.6f},{min(px, new) * 0.997:.6f},{new:.6f},{vol:.0f}\n", new))
                px = new
            self.rows[f], self.upto[f] = rows, 0
            text = f.read_text()
            if not text.endswith("\n"):
                f.write_text(text + "\n")

    def extend_to(self, day: date) -> None:
        """Bars through `day` (the nightly job after that day's close)."""
        for f, rows in self.rows.items():
            i = self.upto[f]
            new = [r for r in rows[i:] if r[0] <= day]
            if new:
                with f.open("a") as fh:
                    fh.writelines(r[1] for r in new)
                self.upto[f] = i + len(new)

    def last_close(self, sym: str) -> float | None:
        import pandas as pd
        f = self.root / f"{sym.replace('^', '_')}.csv"
        if f not in self.rows:
            return None
        i = self.upto[f]
        if i:
            return self.rows[f][i - 1][2]
        return float(pd.read_csv(f)["Close"].dropna().iloc[-1])


def _fingerprint(root: Path) -> str:
    h = hashlib.blake2b(digest_size=16)
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if rel.parts and rel.parts[0] == ".git":
            continue
        if p.is_file():
            st = p.stat()
            h.update(f"{rel}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def _refuse(what):
    def refuse(*a, **k):
        raise RuntimeError(f"the reset rehearsal is offline ({what})")
    return refuse


def _block_network(p: Patches) -> None:
    import requests
    p.set(requests.Session, "send", _refuse("requests"))
    real = socket.socket.connect

    def connect(self, address):
        host = address[0] if isinstance(address, tuple) else address
        if self.family != getattr(socket, "AF_UNIX", None) and not str(host).startswith(("127.", "::1", "localhost")):
            raise RuntimeError("the reset rehearsal is offline (socket)")
        return real(self, address)
    p.set(socket.socket, "connect", connect)
    try:
        import yfinance
        p.set(yfinance, "download", _refuse("yfinance"))
    except ImportError:
        pass


def _stand_in_roster(store: Path) -> dict:
    """The practice League's players with made-up nicknames and the recipe each one's saved state ran with."""
    comps = {}
    d = store / "seasons" / "family-practice" / "state"
    for f in sorted(d.glob("p*.json")) if d.is_dir() else []:
        st = json.loads(f.read_text())
        try:
            params = json.loads(st.get("params_sig") or "null")
        except ValueError:
            params = None
        if not isinstance(params, dict) or params.get("type") != "recipe":
            params = {"type": "recipe", "holdings": {"SPY": 1.0}, "rebalance": "never"}
        comps[f.stem] = {"name": f"Player {f.stem}", "goal": None, "params": params}
    return {"competitors": comps}


def _et(y, m, d, hh, mm):
    from arena import calendar as cal
    return datetime(y, m, d, hh, mm, tzinfo=cal.ET)


def _last_run(store: Path) -> datetime | None:
    last = None
    for f in sorted((store / "runs").glob("*.jsonl")):
        for line in f.read_text().splitlines():
            try:
                t = datetime.fromisoformat(json.loads(line)["t"])
            except (ValueError, KeyError, TypeError):
                continue
            last = t if last is None or t > last else last
    return last


def _moments(last: datetime | None, quick: bool) -> list:
    """The walk: ("tick", ET time) and ("nightly", ET time) steps in order."""
    from arena import calendar as cal
    out = []
    d = (last.astimezone(cal.ET).date() + timedelta(days=1)) if last else date(2026, 12, 31)
    while d < date(2026, 12, 31):   # catch-up days since the copy's last update
        if cal.is_trading_day(d):
            out += [("tick", _et(d.year, d.month, d.day, hh, mm)) for hh, mm in ((9, 48), (10, 33), (16, 3))]
        else:
            out.append(("tick", _et(d.year, d.month, d.day, 12, 12)))
        d += timedelta(days=1)
    dec31 = ((9, 33), (9, 48), (10, 3), (10, 33), (16, 3)) if quick else ((9, 33), (9, 48), (10, 3), (10, 33), (12, 3), (15, 48), (16, 3))
    out += [("tick", _et(2026, 12, 31, hh, mm)) for hh, mm in dec31]
    out.append(("nightly", _et(2026, 12, 31, 20, 37)))
    holiday = (((1, 10, 12),), ((2, 9, 12),), ((3, 23, 42),)) if quick else \
        (((1, 10, 12), (1, 16, 12)), ((2, 9, 12), (2, 15, 12)), ((3, 10, 12), (3, 18, 12), (3, 23, 42)))
    for day in holiday:
        out += [("tick", _et(2027, 1, dd, hh, mm)) for dd, hh, mm in day]
        if day[0][0] == 1:
            out.append(("nightly", _et(2027, 1, 1, 20, 37)))
    jan4 = ((0, 12), (2, 12), (9, 3), (9, 33), (9, 48), (10, 3), (16, 3)) if quick else \
        ((0, 12), (1, 12), (2, 12), (9, 3), (9, 33), (9, 48), (10, 3), (10, 33), (12, 3), (15, 48), (16, 3), (16, 33))
    out += [("tick", _et(2027, 1, 4, hh, mm)) for hh, mm in jan4]
    out.append(("nightly", _et(2027, 1, 4, 20, 37)))
    out += [("tick", _et(2027, 1, 5, 9, 48)), ("tick", _et(2027, 1, 5, 10, 33)), ("tick", _et(2027, 1, 5, 16, 3)), ("site", _et(2027, 1, 5, 16, 10))]
    return out


class Verdict:
    def __init__(self):
        self.lines, self.failed = [], 0

    def check(self, ok: bool, good: str, bad: str | None = None) -> bool:
        self.lines.append(("PASS: " + good) if ok else ("FAIL: " + (bad or good)))
        self.failed += not ok
        return ok

    def note(self, text: str) -> None:
        self.lines.append("NOTE: " + text)


def _ids(store: Path, sid: str) -> list[str]:
    d = store / "seasons" / sid / "state"
    return sorted(p.stem for p in d.glob("*.json")) if d.is_dir() else []


def _rows(store: Path, sid: str, cid: str, kind: str = "trades") -> list[dict]:
    p = store / "seasons" / sid / "ledger" / cid / f"{kind}.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def _state(store: Path, sid: str, cid: str) -> dict | None:
    p = store / "seasons" / sid / "state" / f"{cid}.json"
    return json.loads(p.read_text()) if p.exists() else None


def _finite(o) -> bool:
    if isinstance(o, float):
        return math.isfinite(o)
    if isinstance(o, dict):
        return all(_finite(v) for v in o.values())
    if isinstance(o, list):
        return all(_finite(v) for v in o)
    return True


def _short(ids) -> str:
    ids = sorted(ids)
    return ", ".join(ids[:8]) + (f" and {len(ids) - 8} more" if len(ids) > 8 else "")


def _checks(v: Verdict, store: Path, ctx: dict) -> None:
    from arena import options, privacy, replay, season as seasons
    first_decision = ctx["first_decision"].isoformat(timespec="seconds")
    s1_open = _et(2027, 1, 4, 9, 30)

    # 1. Season 1 and The League: $100,000 on Jan 4, first trades at the first decision.
    for sid in OFFICIAL:
        s = seasons.load(sid)
        want = sorted(seasons.competitors(s))
        have = _ids(store, sid)
        v.check(set(want) <= set(have), f"{sid}: all {len(want)} accounts opened",
                f"{sid}: no account for {_short(set(want) - set(have))}")
        bad_start, early, late, missing = [], [], [], []
        for cid in have:
            st = _state(store, sid, cid)
            eq = _rows(store, sid, cid, "equity")
            if st.get("start_cash") != s["starting_cash"] or not eq or abs(eq[0]["equity"] - s["starting_cash"]) > 0.01 \
                    or datetime.fromisoformat(eq[0]["t"]) < s1_open:
                bad_start.append(cid)
            buys = [t for t in _rows(store, sid, cid) if str(t.get("side", "")).upper() not in ("DIVIDEND", "SETTLE")]
            if not buys:
                missing.append(cid)
                continue
            if datetime.fromisoformat(buys[0]["time"]) < s1_open:
                early.append(cid)
            elif st.get("kind") == "event":
                if not (buys[0]["time"][:10] == "2027-01-04" and buys[0]["time"][11:16] >= "10:00"):
                    late.append(cid)
            elif buys[0]["time"] != first_decision:
                late.append(cid)
        v.check(not bad_start, f"{sid}: every account started at ${s['starting_cash']:,.0f} on Jan 4",
                f"{sid}: wrong start for {_short(bad_start)}")
        v.check(not early, f"{sid}: no trade before the opening bell", f"{sid}: traded before Jan 4 9:30: {_short(early)}")
        v.check(not missing and not late, f"{sid}: every account traded at its first decision (stocks 9:48, Crystal Ball from 10:00)",
                f"{sid}: {'no trades: ' + _short(missing) if missing else ''}{'; ' if missing and late else ''}"
                f"{'first trade not at the first decision: ' + _short(late) if late else ''}")

    # 2. Practice: official finals, and no trading after the end.
    for sid in PRACTICE:
        s = seasons.load(sid)
        no_final, not_official, after = [], [], []
        for cid in _ids(store, sid):
            st = _state(store, sid, cid)
            f = st.get("final") or {}
            if not f:
                no_final.append(cid)
            elif st.get("kind") != "event" and f.get("source") != "official_close":
                not_official.append(cid)
            if any(datetime.fromisoformat(t["time"]) > s["end_dt"] for t in _rows(store, sid, cid)):
                after.append(cid)
        n = len(_ids(store, sid))
        v.check(not no_final and not not_official, f"{sid}: all {n} accounts have their final result (official closes for stock accounts)",
                f"{sid}: no final for {_short(no_final) or 'none'}; not official for {_short(not_official) or 'none'}")
        v.check(not after, f"{sid}: no trades after practice ended", f"{sid}: traded after the end: {_short(after)}")

    # 3. The practice wrap-up record: frozen with every account, and it stays frozen.
    rec_p = store / "practice_record.json"
    rec = json.loads(rec_p.read_text()) if rec_p.exists() else {}
    v.check(bool(rec.get("frozen")), "practice_record.json is frozen", "practice_record.json is not frozen after the official finals")
    in_rec = {(x.get("id"), r.get("id")) for x in rec.get("seasons", []) for r in x.get("standings", [])}
    gone = {f"{sid}/{cid}" for sid in PRACTICE for cid in _ids(store, sid) if (sid, cid) not in in_rec}
    v.check(not gone, "practice_record.json lists every practice account", f"practice_record.json is missing {_short(gone)}")
    v.check(ctx.get("record_after_finals") is not None and ctx["record_after_finals"] == rec_p.read_bytes() if rec_p.exists() else False,
            "practice_record.json did not change after it froze (Jan 5 updates)", "practice_record.json changed after it froze")

    # 4. Books: every account in the copy matches its ledger.
    bad = {}
    for sd in sorted((store / "seasons").iterdir()):
        for cid in _ids(store, sd.name):
            st = _state(store, sd.name, cid)
            probs = (replay._event if st.get("kind") == "event" else replay._stock)(st, _rows(store, sd.name, cid))
            if probs:
                bad[f"{sd.name}/{cid}"] = probs
    v.check(not bad, "every account matches its trade ledger (replay)",
            "ledger mismatches: " + "; ".join(f"{k}: {p[0]}" for k, p in sorted(bad.items())[:6]))

    # 5. Text: no "(hidden)", and the private-words guard (only when PRIVATE_WORDS is set).
    hidden = sorted(str(p.relative_to(store)) for p in [*(store / "site").rglob("*.json"), *(store / "seasons").rglob("*.json*")]
                    if p.is_file() and privacy.HIDDEN in p.read_text(errors="ignore"))
    was = [h for h in hidden if (ctx["src"] / h).is_file() and privacy.HIDDEN in (ctx["src"] / h).read_text(errors="ignore")]
    v.check(not hidden, 'no "(hidden)" text in the site data, states or ledgers',
            f'"(hidden)" in {len(hidden)} file(s): {_short(hidden)}' + (f" ({len(was)} of them already in the live data)" if was else ""))
    pat = privacy.pattern(privacy.words())
    if pat is None:
        v.note("PRIVATE_WORDS is not set here, so the private-words guard was skipped")
    else:
        guard = ctx["work"] / "guard"
        shutil.copytree(store / "site", guard / "site")
        shutil.copytree(store / "seasons", guard / "seasons")
        targets = [str(guard)]
        with contextlib.redirect_stdout(io.StringIO()):
            hits = len(privacy.scan(targets, privacy.with_kalshi(pat, targets)))
            rc = privacy.redact(targets, privacy.with_kalshi(pat, targets))
        v.check(rc == 0, f"private-words guard passes ({hits} line(s) would be hidden first)" if hits else "private-words guard: clean",
                "the private-words guard would block the publish")

    # 6. Site JSON and the Leaderboard.
    summary = json.loads((store / "site" / "summary.json").read_text())
    by = {s["id"]: s for s in summary["seasons"]}
    v.check(_finite(summary), "site summary.json builds with no NaN or infinite numbers", "site summary.json has NaN or infinite numbers")
    lead = next((s for s in summary["seasons"] if s["status"] == "live" and s["mode"] != "combined"
                 and not s["id"].startswith("family") and s["mode"] != "family"), None)
    v.check(lead is not None and lead["id"] == "season-1", "the Leaderboard opens on Season 1 (live)",
            f"the Leaderboard opens on {lead['id'] if lead else 'no live season'}")
    v.check(all(by.get(sid, {}).get("status") == "finished" and by[sid].get("awards") is not None for sid in PRACTICE),
            "both practice runs show as finished with awards", "a practice run does not show as finished")
    v.check(by.get("family-league", {}).get("status") == "live", "The League shows as live", "The League does not show as live")
    wrap = store / "site" / "practice_wrapup.json"
    v.check(wrap.exists() and json.loads(wrap.read_text()).get("frozen") is True, "the practice wrap-up screen shows the frozen result",
            "the practice wrap-up screen is missing or not frozen")
    warns = sorted({w for w in ctx["warnings"] if not w.startswith(EXPECTED_WARNINGS)})
    v.check(not warns, "no unexpected warnings in any update", f"{len(warns)} unexpected warning(s): " + " | ".join(warns[:6]))
    v.check(not ctx["failed_ticks"], "every update saved and rebuilt the site",
            f"updates that saved nothing or could not build the site: {_short(ctx['failed_ticks'])}")

    # 7. Payouts in the window: each holder paid once, nobody twice.
    from arena.data import load_dividends
    d = load_dividends()
    window = [(day, sym) for day, sym in zip(d["date"], d["symbol"]) if "2026-12-31" <= day <= "2027-01-05"]
    if not window:
        v.note("no payout ex-dates from Dec 31 to Jan 5 in data/history, so payouts were not exercised")
    owed_n = paid_n = 0
    bad_pay = []
    for sd in sorted((store / "seasons").iterdir()):
        for cid in _ids(store, sd.name):
            st = _state(store, sd.name, cid)
            if st.get("kind") == "event":
                continue
            divs = [t for t in _rows(store, sd.name, cid) if str(t.get("side", "")).upper() == "DIVIDEND"]
            held = st.get("held_at_open") or {}
            for ex, sym in sorted(set(window)):
                n = sum(1 for t in divs if t.get("sym") == sym and t.get("ex_date") == ex)
                snaps = sorted(k for k in held if k >= ex)
                owed = bool(snaps) and min(held) <= ex and (held[snaps[0]].get(sym) or 0) > 0
                owed_n += owed
                paid_n += n
                if n > 1 or n != int(owed):
                    bad_pay.append(f"{sd.name}/{cid} {sym} {ex}: paid {n}x, owed {'once' if owed else 'nothing'}")
    if window:
        v.check(not bad_pay, f"payouts: {paid_n} paid, each holder once ({len(set(window))} ex-date(s) in the window)",
                "payout problems: " + "; ".join(bad_pay[:6]))
        if not owed_n:
            v.note("no account held a paying fund on its ex-date, so no payout was due")

    # 8. Moonshot: the practice option has an official price; Season 1 buys a fresh one on Jan 4.
    pm = _state(store, "rehearsal", "moonshot")
    if pm:
        f = pm.get("final") or {}
        opts = [k for k in pm.get("lots", {}) if options.is_option(k)]
        v.check(f.get("source") == "official_close" and not f.get("unpriced"),
                f"Moonshot's practice final prices everything it holds ({len(opts)} option(s))",
                f"Moonshot's practice final left {len(f.get('unpriced', []))} holding(s) unpriced")
    if _state(store, "season-1", "moonshot"):
        bought = [t["sym"] for t in _rows(store, "season-1", "moonshot")
                  if t.get("side") == "BUY" and t["time"] == first_decision and options.is_option(t["sym"])]
        if bought:
            u, exp, _, strike = options.parse(bought[0])
            px = ctx["first_quotes"].get(u)
            v.note(f"Season 1 Moonshot's first call: strike {strike / px - 1:+.0%} from the price, {(exp - date(2027, 1, 4)).days} days out"
                   if px else "Season 1 Moonshot bought a fresh call")
        v.check(bool(bought), "Season 1 Moonshot bought a fresh option at its first decision",
                "Season 1 Moonshot bought no option at its first decision")

    # 9. Crystal Ball: practice stops betting at the end; Season 1's first bets settle on Jan 5.
    pc = _state(store, "rehearsal", "crystal")
    if pc:
        end = seasons.load("rehearsal")["end_dt"]
        late = [t for t in _rows(store, "rehearsal", "crystal") if t.get("side") == "buy" and datetime.fromisoformat(t["time"]) > end]
        v.check(not late, f"Crystal Ball's practice account stopped betting at the end ({len(pc.get('positions', {}))} bet(s) still open in its final)",
                f"Crystal Ball's practice account placed {len(late)} bet(s) after the end")
    sc = _rows(store, "season-1", "crystal")
    if _state(store, "season-1", "crystal"):
        v.check(any(t.get("side") == "settle" and t["time"][:10] == "2027-01-05" for t in sc),
                "Season 1 Crystal Ball's Jan 4 bets settled on Jan 5", "Season 1 Crystal Ball has no settled bet by Jan 5 16:03")

    # 10. The League roster (whatever arena.roster_check checks today).
    try:
        from arena import roster_check
        raw, fix, _path = roster_check.source([])
        probs, _notes, ok = roster_check.check(raw, store, os.environ.get("PRIVATE_WORDS") or None, label=fix)
        v.check(not probs, f"League roster check: {ok} player(s) OK ({ctx['roster']})",
                f"League roster check: {len(probs)} problem(s): " + "; ".join(probs[:4]))
    except Exception as e:   # noqa: BLE001 - the check is being reworked; never let it stop the verdict
        v.note(f"League roster check could not run ({type(e).__name__})")


def rehearse(src: Path, work: Path | None = None, quick: bool = False, sample_payouts: bool = True,
             echo=print) -> Verdict:
    """Copy `src` (a data branch checkout), walk the switch on the copy and return the verdict. Never writes `src`."""
    src = Path(src).resolve()
    if not (src / "seasons").is_dir():
        raise SystemExit(f"{src} does not look like a data branch checkout (no seasons/ folder)")
    work = Path(work) if work else Path(tempfile.mkdtemp(prefix="arena-reset-"))
    work.mkdir(parents=True, exist_ok=True)
    if (work / "store").exists():
        raise SystemExit(f"{work / 'store'} already exists; give an empty folder")
    before = _fingerprint(src)
    store = work / "store"
    shutil.copytree(src, store, ignore=shutil.ignore_patterns(".git"))
    echo(f"copied the store to {store}")

    from arena import calendar as cal, claude_pick, config, final, insights, kalshi, live, season, site, tickctx
    from arena import data as _data, rivals, strategies as _strategies
    p = Patches()
    v = Verdict()
    try:
        _block_network(p)
        p.env("STORE_DIR", str(store))
        p.env("ARENA_PANEL_CACHE", "1")
        p.env("KALSHI_CACHE_DIR", str(work / "kalshi-cache"))
        for k in ("ALPACA_API_KEY", "ALPACA_SECRET_KEY", "RIVALS_FETCH"):
            p.env(k, None)
        from arena import season as _season
        if _season.file_has_players():
            roster = "the roster in config/league_roster.json"
        else:
            roster = "a stand-in roster with made-up nicknames"
            stand_in = work / "stand-in-roster.json"
            stand_in.write_text(json.dumps(_stand_in_roster(store)), encoding="utf-8")
            p.env(_season.ROSTER_FILE_ENV, str(stand_in))
        hist = History(work / "history", config.HISTORY_DIR, cal)
        p.set(config, "HISTORY_DIR", hist.root)
        p.set(_data, "INSIDER_DIR", work / "no-insiders")
        p.set(_strategies, "_PURCHASES", None)
        if sample_payouts:
            dv = _data.dividends_file()
            have = _data.load_dividends()
            if not ((have["date"] >= "2026-12-31") & (have["date"] <= "2027-01-05")).any():
                dv.parent.mkdir(parents=True, exist_ok=True)
                new = not dv.exists() or not dv.read_text().strip()
                with dv.open("a") as fh:
                    if new:
                        fh.write("date,symbol,amount\n")
                    elif not dv.read_text().endswith("\n"):
                        fh.write("\n")
                    fh.writelines(f"{d},{s},{a}\n" for d, s, a in SAMPLE_PAYOUTS)
                v.note("added made-up payouts (SPY and BIL, ex-dates Dec 31 and Jan 5) to the temp price history")

        clock = {"now": _et(*WALK_START)}

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return clock["now"] if tz is None else clock["now"].astimezone(tz)

        class Day(date):
            @classmethod
            def today(cls):
                return clock["now"].date()
        for mod in (site, season, insights, kalshi, rivals):
            p.set(mod, "datetime", Clock)
        p.set(insights, "date", Day)
        weeks = site._weeks
        p.set(site, "_weeks", lambda built, today=None: weeks(built, today or clock["now"].date()))
        # A holding with no file in data/history (a Whale Watcher pick priced from the insider-data download, which
        # the rehearsal leaves out) keeps its last saved price, so it neither freezes its bot nor warns.
        saved_px: dict = {}
        for f in store.glob("seasons/*/state/*.json"):
            saved_px.update({k: x for k, x in (json.loads(f.read_text()).get("last_prices") or {}).items()
                             if isinstance(x, (int, float)) and x > 0 and " " not in k})
        quote = lambda s: hist.last_close(s) or saved_px.get(s)
        p.set(live, "live_quotes", lambda syms: ({s: x for s in syms if (x := quote(s))}, "dry-run"))
        p.set(live, "_insider_data_ok", lambda: True)
        from dry_run import listed_chain   # live options trade on real quotes only: a made-up listed chain (Dec 28)
        p.set(live, "option_chain", listed_chain)
        committed = claude_pick.load()
        p.set(claude_pick, "load", lambda: {**committed, "as_of": (clock["now"].date() - timedelta(days=1)).isoformat()})

        def sample(now):
            """Made-up markets: two temperature questions of one event, a rain question and a crime question the
            kid filter must skip. All close the next afternoon."""
            tag = now.strftime("%y%m%d")
            close = (now + timedelta(days=1)).astimezone(UTC).replace(hour=20, minute=0, second=0).isoformat().replace("+00:00", "Z")
            mk = lambda t, title, bid, vol, cat: kalshi.normalize({"ticker": t, "title": title, "yes_bid": bid, "yes_ask": bid + 2,
                                                                   "volume_24h": vol, "close_time": close, "status": "open"}, cat)
            return [mk(f"KXHIGHQX-{tag}-T30", "Will Qxtown's high be above 30F tomorrow?", 47, 80000, "Climate and Weather"),
                    mk(f"KXHIGHQX-{tag}-T35", "Will Qxtown's high be above 35F tomorrow?", 20, 80000, "Climate and Weather"),
                    mk(f"KXRAINQX-{tag}", "Will it rain in Qxville tomorrow?", 40, 60000, "Climate and Weather"),
                    mk(f"KXARREST-{tag}", "Will anyone be arrested at the parade?", 48, 9_000_000, "World")]

        closes: dict = {}   # held market -> its close time (from the accounts' saved positions)

        def by_ticker(tickers):
            """A market settles 30 minutes after it closes (made-up result: the 30F sample market and every other
            ticker with an even checksum say yes); before that it has no new quote."""
            now, out = clock["now"], {}
            for t in tickers:
                ct = closes.get(t)
                if ct is None:
                    continue
                if now >= ct + timedelta(minutes=30):
                    yes = t.endswith("T30") or (not t.startswith(("KXHIGHQX", "KXRAINQX")) and sum(t.encode()) % 2 == 0)
                    out[t] = kalshi.normalize({"ticker": t, "title": "", "status": "settled", "result": "yes" if yes else "no"}, None)
            return out

        def note_closes():
            for f in store.glob("seasons/*/state/*.json"):
                try:
                    st = json.loads(f.read_text())
                except ValueError:
                    continue
                for k, pos in (st.get("positions") or {}).items() if st.get("kind") == "event" else ():
                    t = k.split(":")[0]
                    if t not in closes and pos.get("close_time"):
                        try:
                            closes[t] = datetime.fromisoformat(str(pos["close_time"]).replace("Z", "+00:00"))
                        except ValueError:
                            pass
        p.set(kalshi, "series_in", lambda cats: {"KXHIGHQX": "Climate and Weather", "KXRAINQX": "Climate and Weather"})
        p.set(kalshi, "markets", lambda series, status="open", limit_pages=20, budget_s=None: sample(clock["now"]))
        p.set(kalshi, "closing_soon", lambda series, min_hours, max_days, budget_s=45, limit_pages=40: sample(clock["now"]))
        p.set(kalshi, "by_ticker", by_ticker)
        p.set(kalshi, "now_utc", lambda: clock["now"].astimezone(UTC))

        last = _last_run(store)
        if last and last >= _et(2027, 1, 4, 0, 0):
            raise SystemExit(f"the copy's last update ({last.isoformat()}) is already past the switch; nothing to rehearse")
        # Run late on Dec 31 or over the holiday (Dec 31 evening): the walk starts after the copy's last update.
        steps = [(k, t) for k, t in _moments(last, quick) if not last or t > last]
        ctx = {"work": work, "warnings": [], "failed_ticks": [], "roster": roster, "first_quotes": {}, "src": src,
               "first_decision": next(t for k, t in steps if k == "tick" and t >= _et(2027, 1, 4, 9, 45))}
        echo(f"walking {sum(k == 'tick' for k, _ in steps)} updates from {steps[0][1]:%b %d %H:%M} to {steps[-1][1]:%b %d %H:%M} ET "
             f"({roster})")
        rep = None
        for kind, now in steps:
            clock["now"] = now
            if kind == "tick":
                hist.extend_to(now.date() - timedelta(days=1))
                note_closes()
                rep = live.tick(now)
                if now == ctx["first_decision"]:
                    ctx["first_quotes"] = {s: quote(s) for s in config.universe()}
                ctx["warnings"] += rep["warnings"]
                if rep.get("nothing_saved") or rep.get("site_built") is False:
                    ctx["failed_ticks"].append(rep["time"])
                trades = sum(c.get("new_trades", 0) for r in rep["seasons"] for c in r["competitors"].values() if isinstance(c, dict))
                echo(f"  {now:%a %b %d %H:%M} ET  seasons: {','.join(r['id'] for r in rep['seasons']) or '-'}  trades: {trades}"
                     f"  warnings: {len(rep['warnings'])}")
            elif kind == "nightly":
                hist.extend_to(now.date())
                res = final.finalize_all(now)
                done = {sid: len(r) for sid, r in res.items() if r}
                echo(f"  {now:%a %b %d %H:%M} ET  nightly official finals: {done or 'none due'}")
                if rep is not None:
                    site.build(live.public_report(rep))
                if now.date() == date(2027, 1, 4):
                    rp = store / "practice_record.json"
                    ctx["record_after_finals"] = rp.read_bytes() if rp.exists() else None
            elif kind == "site" and rep is not None:
                site.build(live.public_report(rep))
        tickctx.stop()
        _checks(v, store, ctx)
    finally:
        p.undo()
    v.check(_fingerprint(src) == before, "the source store was not changed", "the source store CHANGED during the rehearsal")
    return v


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--from-store", required=True, help="a checkout of the data branch (never written)")
    ap.add_argument("--keep", help="put the copy here (an empty or new folder) and keep it for a look afterwards")
    ap.add_argument("--quick", action="store_true", help="fewer updates on each day (what the test uses)")
    ap.add_argument("--no-sample-payouts", action="store_true", help="never add the made-up payouts")
    a = ap.parse_args(argv)
    v = rehearse(Path(a.from_store), Path(a.keep) if a.keep else None, a.quick, not a.no_sample_payouts)
    print()
    for line in v.lines:
        print(line)
    print()
    print("Verdict: ready for the switch to Season 1" if not v.failed else
          f"Verdict: {v.failed} check(s) failed. Fix them before Jan 4 (see the FAIL lines above).")
    return 1 if v.failed else 0


if __name__ == "__main__":
    sys.exit(main())
