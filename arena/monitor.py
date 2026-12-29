"""Is everything OK right now? One check over every moving part of the arena (monitoring review, Dec 22).

    STORE_DIR=../store python -m arena.monitor [--runs runs.json] [--releases releases.json] [--site summary.json]
                                               [--json out.json] [--fail-key out.txt] [--now ISO]
                                               [--live-sha SHA] [--write-status STORE]
    python -m arena.monitor --watch status.json [--now ISO]      # the dead-man check a watchdog runs

Every limit comes from config/schedule.json (arena/schedule.py), the one table of what should happen when.
Every tick runs this at its end (scripts/tick_status.sh) and writes STORE/status.json and STORE/site/status.json:
the arena's one status file (time, overall OK/WARN/FAIL, one plain line per check with since-when and needs_owner).
Its age is also the dead-man signal: `--watch` reads one and says FAIL when it is older than the schedule allows.

Reads only local files: the data branch checkout (STORE_DIR), this checkout's content from main (price history,
event calendar, backtest, Claude's Pick, changelog) and, when given, three JSON files a workflow or the watchdog
fetched with `gh api`/curl: the Actions run list (`/actions/runs`), the release list (`/releases`) and the public
website's data/summary.json. It never touches the network and never writes anything but the files it is asked to.

Prints one plain line per check, worst first: FAIL (something is broken now: bots not trading, data not updating),
WARN (worth a look today; usually fixes itself) or OK. Exits 1 only when there is a FAIL.
`--fail-key` writes a short fingerprint of today's FAILs (the ET date plus each FAIL's id), so a workflow can alert
once per problem per day instead of every hour.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import calendar as cal, config, schedule, store

OK, WARN, FAIL = "OK", "WARN", "FAIL"
_RANK = {FAIL: 0, WARN: 1, OK: 2}
# The website's summary.json budget (tests/test_budgets.py: 150 KB) and the size at which the monitor warns (Dec 29).
SUMMARY_BUDGET_BYTES = 150 * 1024
SUMMARY_WARN_BYTES = 140 * 1024
_SKIP = re.compile(r"^(.+?) skipped this update: (.*)$")


def _dt(s) -> datetime | None:
    """An ISO time (with Z or an offset) as an aware datetime, or None."""
    if not s or not isinstance(s, str):
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=cal.ET)


def _ago(td: timedelta) -> str:
    m = int(td.total_seconds() // 60)
    if m < 120:
        return f"{m} minutes"
    if m < 48 * 60:
        return f"{m // 60} hours"
    return f"{m // 1440} days"


def _names(xs: list[str], n: int = 6) -> str:
    return ", ".join(xs[:n]) + (f" and {len(xs) - n} more" if len(xs) > n else "")


def _read_json(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def _mins(td: timedelta) -> float:
    return td.total_seconds() / 60


def gap_limits(now: datetime, kind: str = "tick") -> tuple[str, timedelta, timedelta, timedelta]:
    """(mode, expected interval, WARN age, FAIL age) for ticks or for status.json at `now`, from the schedule.
    Market limits apply in the heartbeat's market mode once it has run long enough for a market update to be due,
    so the last off-hours tick is not judged by the 15-minute rule at 9:01."""
    sc = schedule.load()
    t = now.astimezone(cal.ET)
    if kind == "status":
        st = sc["status"]
        m_every, o_every = st["market_max_age_min"], st["offhours_max_age_min"]
        m = (m_every, m_every * st["warn_factor"], m_every * st["fail_factor"])
        o = (o_every, o_every * st["warn_factor"], o_every * st["fail_factor"])
    else:
        mk, of = sc["tick"]["market"], sc["tick"]["offhours"]
        m = (mk["every_min"], mk["warn_gap_min"], mk["fail_gap_min"])
        o = (of["every_min"], of["warn_gap_min"], of["fail_gap_min"])
    w = schedule.market_window(t.date())
    mode, (every, warn, fail) = ("offhours", o)
    if w and w[0] <= t < w[1]:
        mode = "market"
        if t - w[0] >= timedelta(minutes=m[1]):
            every, warn, fail = m
    return mode, timedelta(minutes=every), timedelta(minutes=warn), timedelta(minutes=fail)


def _display_names() -> dict[str, str]:
    """Nickname -> id for every family competitor this process can see: League players from the roster file
    (config/league_roster.json), and
    any family-owned entry in the season files. status.json speaks in ids only, so a line that somehow names a player is rewritten with the id. Bot names
    (Moonshot, Claude's Pick ...) are not nicknames and stay."""
    out = {}
    from . import season as _season
    seasons = []
    for p in sorted((config.CONFIG_DIR / "seasons").glob("*.json")):
        s = _read_json(p) or {}
        if s.get("roster_file"):
            try:
                seasons.append(json.loads(_season.roster_source(s)[0] or "{}").get("competitors") or {})
            except (ValueError, AttributeError, TypeError):
                pass
        seasons.append({k: v for k, v in (s.get("competitors") or {}).items() if (v or {}).get("owner") == "family"})
    for comps in seasons:
        for cid, c in (comps or {}).items():
            name = (c or {}).get("name") if isinstance(c, dict) else None
            if isinstance(name, str) and len(name) >= 2 and name != cid:
                out.setdefault(name, cid)
    return out


def ids_only(text: str, names: dict[str, str] | None = None) -> str:
    names = _display_names() if names is None else names
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", names[name], text, flags=re.I)
    return text


def _prev_trading_day(d: date) -> date:
    d -= timedelta(days=1)
    while not cal.is_trading_day(d):
        d -= timedelta(days=1)
    return d


class Checks:
    def __init__(self, now: datetime, root: Path, runs=None, releases=None, site=None, live_sha: str | None = None):
        self.sc = schedule.load()
        self.live_sha = live_sha
        self.rows: list[dict] = []
        self.now = now.astimezone(cal.ET)
        self.today = self.now.date()
        self.root = root                 # checkout with main's content (data/, config/, reports/)
        self.store = store.root()
        self.runs = runs                 # Actions run list (REST), or None
        self.releases = releases         # release list (REST), or None
        self.site = site                 # the public website's data/summary.json, or None
        self.out: list[dict] = []

    def add(self, level: str, key: str, text: str) -> None:
        self.out.append({"level": level, "key": key, "text": text})

    # ---- trading updates (the run log on the data branch) ----
    def _run_log(self) -> list[dict]:
        months = sorted({(self.now - timedelta(days=k)).strftime("%Y-%m") for k in (0, 3)})
        rows = [r for r in store.read_runs(months) if _dt(r.get("t")) and _dt(r["t"]) <= self.now]
        return sorted(rows, key=lambda r: _dt(r["t"]))

    def ticks(self) -> None:
        rows = self._run_log()
        self.rows = rows
        if not rows:
            self.add(FAIL, "tick_age", "Trading updates: the run log on the data branch has no updates at all in the last few days.")
            return
        last = rows[-1]
        age = self.now - _dt(last["t"])
        mode, every, warn, fail = gap_limits(self.now)
        every_txt = f"{int(_mins(every))} minutes in market hours" if every < timedelta(minutes=60) else "hour outside market hours"
        lvl = FAIL if age > fail else WARN if age > warn else OK
        self.add(lvl, "tick_age", f"Trading updates: the last one ran {_ago(age)} ago (one should run every {every_txt}).")
        ft = self.sc["tick"]["first_tick"]
        if schedule._days_match(ft["days"], self.today) and self.now >= schedule.at(self.today, ft["warn"]):
            w0 = schedule.market_window(self.today)
            if w0 and self.now < w0[1] and not any(_dt(r["t"]) >= w0[0] for r in rows):
                lvl = FAIL if self.now >= schedule.at(self.today, ft["fail"]) else WARN
                self.add(lvl, "first_tick", f"Trading updates: no market-day update since {w0[0]:%I:%M %p} ET "
                         f"(the first should run by {schedule.hm(ft['by']):%I:%M %p}; the heartbeat may be stopped).")
        ws = last.get("warnings") or []
        day = [r for r in rows if self.now - _dt(r["t"]) <= timedelta(hours=24)]
        backups = sum(1 for r in day if r.get("source") == "yahoo (backup)")
        limit = self.sc["prices"]["backup_fail_per_day"]
        if any(w.startswith("no prices from any source") for w in ws):
            self.add(FAIL, "no_prices", "Prices: the latest update got no prices from any source, so nobody traded.")
        elif backups > limit:
            self.add(FAIL, "backup_prices", f"Prices: Alpaca failed at {backups} updates in the last 24 hours (more than {limit}); "
                     "Yahoo's backup prices (about 15 minutes behind) were used. Check the Alpaca keys and status.")
        elif last.get("source") == "yahoo (backup)":
            self.add(WARN, "backup_prices", "Prices: Alpaca failed at the latest update; Yahoo's backup prices (about 15 minutes behind) were used.")
        if any("roster file" in w for w in ws):
            self.add(FAIL, "roster", "The League: the player list (config/league_roster.json) could not be read, so the players are sitting out. "
                                     "Fix the file; the Roster check names the problem by player id.")
        late = [w.split(": ", 1)[-1] for w in ws if "after entries closed" in w or "outside the monthly change window" in w]
        if late:   # ids only (the run log is public); arena/entries.py
            self.add(WARN, "entries_closed", "The League: entries are closed, so these players sit out: " + "; ".join(late[:4])
                     + ". Fix config/league_roster.json, or accept on purpose (RUNBOOK, entries close).")
        if any(w.startswith("price history is stale") for w in ws):
            self.add(WARN, "stale_history", f"Prices: the bots' daily price history is more than {self.sc['prices']['stale_history_days']} "
                     "days old (the nightly job may be failing).")
        from .health import expected_offhours   # P-20261226-1: an off-hours missing stock price is expected
        held = [w for w in ws if (" held off trading" in w or " waited:" in w or " held: no fresh pick" in w)
                and not expected_offhours(w, last)]
        if held:
            self.add(WARN, "held", "Bots sitting out at the latest update: " + "; ".join(held[:4]) + ".")
        # Crystal Ball's scans today (10 AM to 4 PM ET, every day): more than half skipped means Kalshi trouble.
        cb = self.sc["decisions"]["crystal_ball"]
        lo, hi = schedule.at(self.today, cb["from"]), schedule.at(self.today, cb["until"])
        scans = [r for r in rows if lo <= _dt(r["t"]).astimezone(cal.ET) < hi]
        skipped = [r for r in scans if any(w.startswith("Crystal Ball skipped") for w in r.get("warnings") or [])]
        if len(scans) >= cb["min_scans"] and len(skipped) > len(scans) * cb["skipped_scans_fail_share"]:
            self.add(FAIL, "kalshi", f"Crystal Ball: skipped {len(skipped)} of its {len(scans)} scans today "
                                     "(prediction-market data problem; Kalshi may be down; RUNBOOK section g).")
        if last.get("rolled_back"):   # tick.yml's automatic rollback (P0-3): the bots run the release before live
            self.add(WARN, "rollback", "Running on the previous code: the newest release failed twice; Claude's checks will fix it "
                     f"(release {last.get('live_code') or '?'} crashed, the latest update ran {last.get('previous_code') or '?'}; "
                     "fix forward on main, RUNBOOK section k).")
        if (last.get("seconds") or 0) > self.sc["tick"]["warn_seconds"]:
            self.add(WARN, "slow", f"Trading updates: the latest one took {last['seconds']:.0f} seconds (one update should stay under 7 minutes; the job stops at 10).")
        self.last_tick = last

    def skips(self) -> None:
        """A bot whose update crashed on the latest ticks in a row: nothing is saved for it, so its stops and margin go
        unchecked even on days it already decided. Kalshi outages are the kalshi check's job."""
        if not self.rows:
            return
        sk = self.sc["bot_skips"]

        def skipped(r) -> dict[str, str]:
            out = {}
            for w in r.get("warnings") or []:
                m = _SKIP.match(w)
                if m and "prediction-market data problem" not in m.group(2):
                    out[m.group(1)] = m.group(2)
            return out
        latest = skipped(self.rows[-1])
        bad, watch = [], []
        for who, why in sorted(latest.items()):
            n = 0
            for r in reversed(self.rows):
                if who not in skipped(r):
                    break
                n += 1
            line = f"{who} ({n} in a row: {why[:80]})"
            (bad if n >= sk["fail_in_a_row"] else watch if n >= sk["warn_in_a_row"] else []).append(line)
        if bad:
            self.add(FAIL, "bot_skips", "Bots whose update keeps crashing (nothing saved for them, stops not checked): "
                     + "; ".join(bad[:4]) + ". A code bug: fix it on main (RUNBOOK section b).")
        if watch:
            self.add(WARN, "bot_skip", "Bots that skipped the latest update after an error: " + "; ".join(watch[:4]) + ".")

    # ---- each bot's daily decision and the books ----
    def _live_seasons(self) -> list[dict]:
        out = []
        for p in sorted((config.CONFIG_DIR / "seasons").glob("*.json")):
            s = _read_json(p) or {}
            start, end = _dt(s.get("start")), _dt(s.get("end"))
            if start and end and start <= self.now <= end:
                out.append({"id": s.get("id", p.stem), "start": start.astimezone(cal.ET), "end": end})
        return out

    def real_money_cash(self) -> None:
        """Our Real-Money Cup bots must never borrow (rivals' rules v5: cash >= $0 at order time). Official seasons
        only: the practice run still carries a few dollars of margin from before the Dec 28 no-borrowing fix."""
        buckets = config.doc("rivals.json").get("buckets") or {}
        rm = [cid for cid, b in buckets.items() if b == "real_money"]
        bad = []
        for p in sorted((config.CONFIG_DIR / "seasons").glob("*.json")):
            sj = _read_json(p) or {}
            if sj.get("mode") != "official":
                continue
            sid = sj.get("id", p.stem)
            for cid in rm:
                st = _read_json(self.store / "seasons" / sid / "state" / f"{cid}.json")
                if isinstance(st, dict) and isinstance(st.get("cash"), (int, float)) and st["cash"] < -0.005:
                    bad.append(f"{sid}/{cid} (cash ${st['cash']:,.2f})")
        if bad:
            self.add(FAIL, "real_money_cash", "Real-Money rules: a Real-Money Cup bot borrowed, which the rival arenas' rules "
                     "forbid: " + "; ".join(bad) + ". Find the trade that did it and fix it today.")

    def decisions(self) -> None:
        """Every live, non-pending account's daily decision. Stock bots: due at the first regular-hours tick after
        9:45 AM ET; missing at 10:05 is a WARN, at 10:30 a FAIL the same day. Crystal Ball: a scan from 10 AM ET every
        day; missing at 10:30 is a WARN, at 11:00 a FAIL. A whole day missed is always a FAIL."""
        from . import replay
        late, missed, settle, mism, n = [], [], [], [], 0
        today_fail = []
        st_rule, cb = self.sc["decisions"]["stock"], self.sc["decisions"]["crystal_ball"]
        pending = set()
        for p in (config.CONFIG_DIR / "seasons").glob("*.json"):
            sj = _read_json(p) or {}
            pending |= {(sj.get("id", p.stem), k) for k, v in (sj.get("competitors") or {}).items() if (v or {}).get("pending")}
        for s in self._live_seasons():
            d = self.store / "seasons" / s["id"] / "state"
            for f in sorted(d.glob("*.json")) if d.exists() else []:
                if (s["id"], f.stem) in pending:
                    continue
                st = _read_json(f)
                if not isinstance(st, dict):
                    mism.append(f"{s['id']}/{f.stem} (state file unreadable)")
                    continue
                n += 1
                who = f"{s['id']}/{f.stem}"
                trades = store.read_jsonl(s["id"], f.stem, "trades")
                if (replay._event if st.get("kind") == "event" else replay._stock)(st, trades):
                    mism.append(who)
                if st.get("final") or st.get("busted"):
                    continue
                last = st.get("last_decision") or ""
                tag = f"{who} (last {last or 'never'})"
                # A player can join mid-season: a day counts only if the account existed before that day's close.
                opened = max(filter(None, (s["start"], _dt((st.get("meta") or {}).get("created")))))
                if st.get("kind") == "event":
                    grace = timedelta(hours=cb["settle_grace_hours"])
                    for k, pos in (st.get("positions") or {}).items():
                        c = _dt(pos.get("close_time"))
                        if c and self.now - c > grace:
                            settle.append(who)
                            break
                    # Crystal Ball looks every day from 10 AM ET
                    if opened.astimezone(cal.ET).date() < self.today and schedule._days_match(cb["days"], self.today) and last != self.today.isoformat():
                        yday = self.today - timedelta(days=1)
                        if last < yday.isoformat() and opened < schedule.at(yday, cb["until"]):
                            if self.now >= schedule.at(self.today, cb["warn"]):
                                missed.append(tag)
                        elif self.now >= schedule.at(self.today, cb["fail"]):
                            today_fail.append(tag)
                        elif self.now >= schedule.at(self.today, cb["warn"]):
                            late.append(tag)
                    continue
                prev = _prev_trading_day(self.today)
                due_today = schedule._days_match(st_rule["days"], self.today) and opened < datetime.combine(self.today, cal.close_time(self.today), cal.ET)
                due_prev = opened < datetime.combine(prev, cal.close_time(prev), cal.ET)
                if due_prev and last < prev.isoformat():
                    missed.append(tag)
                elif due_today and last != self.today.isoformat():
                    if self.now >= schedule.at(self.today, st_rule["fail"]):
                        today_fail.append(tag)
                    elif self.now >= schedule.at(self.today, st_rule["warn"]):
                        late.append(tag)
        if n == 0:
            self.add(OK, "decisions", "Bots: no season is live right now.")
            return
        if missed:
            self.add(FAIL, "missed_day", "Bots that missed a whole day's decision: " + _names(missed) + ". Check the latest update's warnings.")
        if today_fail:
            self.add(FAIL, "missed_decision", "Bots that missed today's decision (due by "
                     f"{schedule.hm(st_rule['by']):%I:%M %p} ET; Crystal Ball by {schedule.hm(cb['fail']):%I:%M %p}): "
                     + _names(today_fail) + ". Check the latest update's warnings.")
        if late:
            self.add(WARN, "late_decision", "Bots that haven't made today's decision yet: " + _names(late) + ".")
        if not missed and not late and not today_fail:
            self.add(OK, "decisions", f"Bots: all {n} accounts in live seasons are up to date with their decisions.")
        if settle:
            self.add(WARN, "unsettled", f"Crystal Ball: bets on markets that closed over {cb['settle_grace_hours']} hours ago are still unsettled (" + ", ".join(settle) + ").")
        if mism:
            self.add(FAIL, "ledger", "Books: these accounts no longer match their trade ledgers: " + ", ".join(mism)
                     + ". Run python -m arena.replay (RUNBOOK section b).")

    def finals(self) -> None:
        """A season that ended should get its official final results from the nightly job within about a day."""
        fi = self.sc["official_finals"]
        for p in sorted((config.CONFIG_DIR / "seasons").glob("*.json")):
            s = _read_json(p) or {}
            end = _dt(s.get("end"))
            if not end or not timedelta(hours=fi["warn_hours_after_end"]) < self.now - end < timedelta(days=30):
                continue
            sid = s.get("id", p.stem)
            d = self.store / "seasons" / sid / "state"
            missing = []
            for f in sorted(d.glob("*.json")) if d.exists() else []:
                st = _read_json(f) or {}
                fin = st.get("final") or {}
                if not fin or (st.get("kind") != "event" and fin.get("source") != "official_close"):
                    missing.append(f.stem)
            if missing:
                lvl = FAIL if self.now - end > timedelta(hours=fi["fail_hours_after_end"]) else WARN
                self.add(lvl, f"final:{sid}", f"Final results: {sid} ended {_ago(self.now - end)} ago but "
                         f"{len(missing)} accounts have no official final yet (the nightly job's Official final results step).")

    def data_branch(self) -> None:
        """The newest commit on the data branch: every tick that changes anything commits, so a stale branch means
        ticks aren't saving (or not running at all)."""
        import subprocess
        try:
            out = subprocess.run(["git", "-C", str(self.store), "log", "-1", "--format=%cI"],
                                 capture_output=True, text=True, timeout=30, check=True).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return   # not a git checkout (a test store, a copied folder): the run-log check still covers ticks
        t = _dt(out)
        if not t:
            return
        age = self.now - t
        mh, lim = self.sc["tick"]["market_hours_for_commits"], self.sc["tick"]["data_commit_fail_hours"]
        market = cal.is_trading_day(self.today) and schedule.hm(mh["from"]) <= self.now.time() <= schedule.hm(mh["until"])
        limit = timedelta(hours=lim["market"] if market else lim["offhours"])
        if age > limit:
            self.add(FAIL, "data_commit", f"Data branch: nothing saved for {_ago(age)} (limit {limit.seconds // 3600} hours"
                     f"{' in market hours' if market else ''}). Ticks are failing to save or not running (RUNBOOK section a).")

    def health(self) -> None:
        """The run-log health check for the last day, the same one the nightly session reads (arena.health)."""
        from . import health
        h = health.summary(1, self.now)
        v = h.get("verdict", "")
        if v.startswith("Needs a look"):   # a single Yahoo-backup update no longer counts (backup_prices covers it)
            self.add(FAIL, "health", "Health check (last 24 hours): " + v + ".")

    def nightly(self) -> None:
        """A successful 'Nightly data and backtest' run since the last weekday evening's (it runs 8:37 PM ET Mon-Fri)."""
        if self.runs is None:
            return
        # The latest weekday evening whose run should be done by 4 AM ET the next morning (GitHub can start it hours late).
        ni = self.sc["nightly"]
        d = self.today
        while not (schedule._days_match(ni["days"], d) and self.now >= schedule.at(d + timedelta(days=1), ni["fail_next_day"])):
            d -= timedelta(days=1)
        due = schedule.at(d, ni["window_from"])
        runs = self.runs.get("workflow_runs", []) if isinstance(self.runs, dict) else []
        ok = [r for r in runs if (r.get("path") or "").endswith("nightly.yml") and r.get("conclusion") == "success"
              and _dt(r.get("created_at")) and _dt(r["created_at"]) >= due]
        if not ok:
            self.add(FAIL, "nightly", f"Nightly job: no successful 'Nightly data and backtest' run since {d:%a %b %d} evening "
                     "(Actions, Nightly data and backtest, Run workflow).")

    # ---- the website ----
    def website(self) -> None:
        f = self.store / "site" / "summary.json"
        if f.exists() and f.stat().st_size > SUMMARY_WARN_BYTES:   # the real file (tests only measure a sample)
            self.add(WARN, "site_size", f"Website: data/summary.json is {f.stat().st_size / 1000:.0f} KB, near its "
                     f"{SUMMARY_BUDGET_BYTES // 1000} KB budget (tests/test_budgets.py); trim what it repeats before it grows past it.")
        last = getattr(self, "last_tick", None)
        if not last:
            return
        built = _read_json(f) or {}
        bt = _dt((built.get("tick") or {}).get("time"))
        lt = _dt(last["t"])
        ws = self.sc["website"]
        if bt and lt and lt - bt > timedelta(minutes=ws["site_data_warn_min"]):
            self.add(FAIL if lt - bt > timedelta(minutes=ws["site_data_fail_min"]) else WARN, "site_data", f"Website data: the latest update ({lt:%H:%M} ET) did not rebuild it; it still shows {bt.astimezone(cal.ET):%b %d %H:%M} ET "
                                        "(usually the private-words guard holding the site back).")
        if self.site is None:
            return
        pt = _dt((self.site.get("tick") or {}).get("time")) if isinstance(self.site, dict) else None
        if not pt:
            self.add(WARN, "site_live", "Website: could not read the public site's data.")
            return
        lag = lt - pt
        lvl = FAIL if lag > timedelta(minutes=ws["site_live_fail_min"]) else WARN if lag > timedelta(minutes=ws["site_live_warn_min"]) else OK
        self.add(lvl, "site_live", f"Website: shows the update of {pt.astimezone(cal.ET):%b %d %H:%M} ET"
                 + (f", {_ago(lag)} behind the latest one (the deploy step may be failing)." if lvl != OK else ", the latest one."))

    # ---- content the nightly job and the nightly Claude session put on main ----
    def content(self) -> None:
        now = self.now
        d = self.today
        due = timedelta(hours=self.sc["prices"]["history_due_hours_after_close"])
        cn = self.sc["content"]
        while not (cal.is_trading_day(d) and datetime.combine(d, cal.close_time(d), cal.ET) + due <= now):
            d -= timedelta(days=1)
        want = d   # the nightly job runs after the close (8:37 PM ET); 10 hours allows for GitHub's delays
        bar = None
        try:
            lines = (self.root / "data" / "history" / "SPY.csv").read_text().strip().splitlines()
            bar = date.fromisoformat(lines[-1].split(",")[0])
        except (OSError, ValueError, IndexError):
            pass
        if bar is None:
            self.add(FAIL, "history", "Price history: data/history/SPY.csv is missing or unreadable.")
        else:
            lvl = OK if bar >= want else WARN if bar >= _prev_trading_day(want) else FAIL
            self.add(lvl, "history", f"Price history: ends {bar}" + ("." if lvl == OK else
                     f"; the nightly job should have added {want} by now (Actions, Nightly data and backtest)."))
        ev = _read_json(self.root / "data" / "events.json") or {}
        eu = _dt(ev.get("updated"))
        if not eu or now - eu > timedelta(days=cn["events_warn_days"]):
            self.add(WARN, "events", f"Event calendar (Fed and inflation dates): not refreshed for over {cn['events_warn_days']} days.")
        elif ev.get("problems"):
            self.add(WARN, "events", "Event calendar: the last refresh reported a problem: " + str(ev["problems"][0])[:160])
        bt = _read_json(self.root / "data" / "backtest" / "results.json") or {}
        g = _dt(bt.get("generated"))
        if not g or now - g > timedelta(days=cn["backtest_warn_days"]):
            self.add(WARN, "backtest", f"Backtest and goal odds: not refreshed by the nightly job for over {cn['backtest_warn_days']} days.")
        self.pick()
        self.changelog()

    def pick(self) -> None:
        from . import claude_pick
        p = config.strategies().get("claude", {})
        try:
            pick = json.loads((self.root / "config" / "claude_pick.json").read_text())
        except (OSError, ValueError):
            self.add(FAIL, "pick", "Magnum Opus (Claude's Pick): config/claude_pick.json is missing or not valid JSON, so the bot holds.")
            return
        probs = claude_pick.problems(pick, p) if p else []
        if probs:
            self.add(FAIL, "pick", "Magnum Opus (Claude's Pick): tonight's pick is invalid (" + "; ".join(probs[:3]) + "), so the bot holds.")
            return
        try:
            age = (self.today - date.fromisoformat(pick["as_of"])).days
        except (KeyError, TypeError, ValueError):
            self.add(FAIL, "pick", "Magnum Opus (Claude's Pick): the pick has no valid date, so the bot holds.")
            return
        stale = p.get("stale_days", 5)
        # Trading days since the night it was made (a Friday pick is fresh all weekend and Monday).
        d0 = date.fromisoformat(pick["as_of"])
        tdays = sum(cal.is_trading_day(d0 + timedelta(days=k)) for k in range(1, age + 1))
        cp = self.sc["claude_pick"]
        lvl = (FAIL if age >= stale or tdays > cp["fail_after_trading_days"]
               else WARN if age >= 2 and tdays >= cp["warn_trading_days"] else OK)
        msg = f"Magnum Opus (Claude's Pick): made for {pick['as_of']}"
        if lvl == OK:
            self.add(OK, "pick", msg + ".")
        else:
            self.add(lvl, "pick", msg + f", {age} days ago: the nightly Claude session has missed "
                     + (f"{tdays} trading days' worth of nights (the bot holds after {stale} days)." if lvl == FAIL else "at least one night (RUNBOOK section c)."))

    def changelog(self) -> None:
        import re
        try:
            text = (self.root / "reports" / "CHANGELOG.md").read_text()
        except OSError:
            return
        dates = re.findall(r"^- (\d{4}-\d{2}-\d{2}):", text, re.M)
        newest = max(dates) if dates else None
        if not newest or (self.today - date.fromisoformat(newest)).days > self.sc["content"]["changelog_warn_days"]:
            self.add(WARN, "sessions", f"Claude sessions: nothing logged in reports/CHANGELOG.md since {newest or 'ever'}; "
                                       "the nightly or early-morning session may not be running.")

    # ---- Actions runs (optional) ----
    def actions(self) -> None:
        if self.runs is None:
            return
        runs = self.runs.get("workflow_runs", []) if isinstance(self.runs, dict) else []
        by = {}
        for r in sorted(runs, key=lambda r: r.get("created_at") or "", reverse=True):
            by.setdefault((r.get("path") or "").split("/")[-1].split("@")[0], []).append(r)
        bad = ("failure", "timed_out", "startup_failure")
        important = {"tick.yml": "Trading tick", "nightly.yml": "Nightly data and backtest", "heartbeat.yml": "Market-day heartbeat",
                     "family-card.yml": "Family card", "pages.yml": "Publish dashboard"}
        for wf, name in important.items():
            done = [r for r in by.get(wf, []) if r.get("status") == "completed" and r.get("conclusion") != "cancelled"]
            if done and done[0].get("conclusion") in bad:
                lvl = WARN if wf == "pages.yml" else FAIL
                self.add(lvl, f"run:{wf}", f"Actions: the latest '{name}' run {done[0]['conclusion'].replace('_', ' ')} "
                         f"({_ago(self.now - _dt(done[0]['created_at']))} ago).")
        other = self.sc["other_runs"]
        for wf in other["workflows"]:
            done = [r for r in by.get(wf, []) if r.get("status") == "completed" and r.get("conclusion") != "cancelled"]
            if done and done[0].get("conclusion") in bad and self.now - _dt(done[0]["created_at"]) < timedelta(days=other["warn_days"]):
                self.add(WARN, f"run:{wf}", f"Actions: the latest '{done[0].get('name', wf)}' run failed.")
        ci = [r for r in by.get("ci.yml", []) if r.get("head_branch") == "main" and r.get("status") == "completed"
              and r.get("conclusion") != "cancelled"]
        if ci and ci[0].get("conclusion") in bad:
            soon = self._season_starting_within(timedelta(hours=self.sc["live_vs_main"]["season_start_fail_hours"]))
            self.add(FAIL if soon else WARN, "run:ci.yml", "Actions: CI failed on the latest push to main; the bots keep running the last version that passed"
                     + (f", and {soon} starts within {self.sc['live_vs_main']['season_start_fail_hours']} hours: fix main now." if soon else "."))
        hb = by.get("heartbeat.yml", [])
        if runs and not any(r.get("status") in ("in_progress", "queued", "waiting", "pending", "requested") for r in hb):
            self.add(WARN, "heartbeat", "Actions: no Market-day heartbeat is running or queued (the next tick restarts it).")
        fc = self.sc["family_card"]
        if schedule._days_match(fc["days"], self.today) and self.now >= schedule.at(self.today, fc["warn"]):
            ok = [r for r in by.get("family-card.yml", []) if r.get("conclusion") == "success"
                  and _dt(r.get("created_at")) and _dt(r["created_at"]).astimezone(cal.ET).date() == self.today]
            if not ok:
                self.add(WARN, "family_card", f"Family card: no successful run this Saturday morning (due by {schedule.hm(fc['by']):%I:%M %p} ET; "
                         "Actions, Family card (Saturday), Run workflow).")

    def _season_starting_within(self, td: timedelta) -> str | None:
        for p in sorted((config.CONFIG_DIR / "seasons").glob("*.json")):
            s = _read_json(p) or {}
            st = _dt(s.get("start"))
            if st and self.now < st <= self.now + td:
                return s.get("id", p.stem)
        return None

    def live_vs_main(self) -> None:
        """The bots run the live branch, which CI's promote moves to each main commit that passes. live should equal
        the newest green CI run's commit within 30 minutes of that run finishing. (Content-only commits the nightly
        job pushes never run CI, so live legitimately trails main's tip by those.)"""
        if self.runs is None or not self.live_sha:
            return
        runs = self.runs.get("workflow_runs", []) if isinstance(self.runs, dict) else []
        ci = [r for r in runs if (r.get("path") or "").split("/")[-1].split("@")[0] == "ci.yml" and r.get("head_branch") == "main"
              and r.get("event", "push") == "push" and r.get("status") == "completed" and r.get("conclusion") == "success"
              and r.get("head_sha")]
        if not ci:
            return
        g = max(ci, key=lambda r: r.get("created_at") or "")
        live = self.live_sha.strip()
        if g["head_sha"].startswith(live) or live.startswith(g["head_sha"]):
            self.add(OK, "live_lag", f"Release: the bots run {live[:7]}, the newest commit that passed CI.")
            return
        done = _dt(g.get("updated_at")) or _dt(g.get("created_at"))
        lag = self.now - done if done else timedelta(0)
        grace = timedelta(minutes=self.sc["live_vs_main"]["grace_min"])
        if lag > grace:
            self.add(FAIL, "live_lag", f"Release: CI passed {g['head_sha'][:7]} on main {_ago(lag)} ago but the bots still run "
                     f"{live[:7]} (the promote step did not move live; Actions, CI, re-run the promote job).")

    # ---- data releases (optional) ----
    def data_releases(self) -> None:
        if self.releases is None:
            return
        rel = {r.get("tag_name"): r for r in self.releases} if isinstance(self.releases, list) else {}

        def asset_age(tag, name):
            for a in (rel.get(tag) or {}).get("assets", []):
                if a.get("name") == name and _dt(a.get("updated_at")):
                    return self.now - _dt(a["updated_at"])
            return None
        a = asset_age("insider-data", "purchases.csv.gz")
        if a is None:
            self.add(FAIL, "insider_data", "Whale Watcher data: the insider-data release is missing, so Whale Watcher waits.")
        else:
            r = asset_age("insider-data", "recent.csv.gz")
            if r is not None and r > timedelta(days=self.sc["data_releases"]["insider_recent_warn_days"]):
                self.add(WARN, "insider_recent", f"Whale Watcher data: the latest SEC filings are {_ago(r)} old (the nightly job refreshes them).")
        k = asset_age("kalshi-data", "kalshi_daily.csv.gz")
        if k is None or k > timedelta(days=self.sc["data_releases"]["kalshi_warn_days"]):
            self.add(WARN, "kalshi_data", "Crystal Ball history (kalshi-data release): missing or over 40 days old; only its backtest uses it.")

    def run(self) -> list[dict]:
        for p in schedule.problems():
            self.add(WARN, "schedule", "Monitor: " + p + ".")
        for step in (self.ticks, self.skips, self.data_branch, self.health, self.decisions, self.real_money_cash, self.finals, self.website, self.nightly,
                     self.content, self.actions, self.live_vs_main, self.data_releases):
            try:
                step()
            except Exception as e:   # a broken check is itself a finding, never a crash
                self.add(WARN, f"check:{step.__name__}", f"Monitor: the {step.__name__} check could not run ({type(e).__name__}).")
        self.out.sort(key=lambda c: _RANK[c["level"]])
        return self.out


def status(now: datetime | None = None, root: Path | None = None, runs=None, releases=None, site=None,
           live_sha: str | None = None) -> dict:
    now = (now or datetime.now(timezone.utc)).astimezone(cal.ET)
    c = Checks(now, root or config.ROOT, runs, releases, site, live_sha)
    checks = c.run()
    last = getattr(c, "last_tick", None) or {}
    rollback = ({"live": last.get("live_code"), "previous": last.get("previous_code"), "at": last.get("t")}
                if last.get("rolled_back") else None)
    fails = [c for c in checks if c["level"] == FAIL]
    warns = [c for c in checks if c["level"] == WARN]
    head = ("All OK" if not fails and not warns else
            f"{len(fails)} problem{'s' * (len(fails) != 1)}, {len(warns)} to watch")
    return {"checked": now.isoformat(timespec="seconds"), "verdict": head, "fails": len(fails), "warns": len(warns),
            "checks": checks, "fail_key": fail_key(now, checks), "rollback": rollback}


def fail_key(now: datetime, checks: list[dict]) -> str:
    """ET date plus the ids of today's FAILs: the same problem on the same day gives the same key."""
    keys = sorted({c["key"] for c in checks if c["level"] == FAIL})
    if not keys:
        return ""
    return now.astimezone(cal.ET).date().isoformat() + "-" + hashlib.sha256(",".join(keys).encode()).hexdigest()[:12]


def text(res: dict) -> str:
    now = _dt(res["checked"]).astimezone(cal.ET)
    lines = [f"Arena status {now:%a %b %d, %I:%M %p} ET: {res['verdict']}"]
    lines += [f"{c['level']:<4}  {c['text']}" for c in res["checks"]]
    return "\n".join(lines)


# ---- status.json: the arena's one status file (every tick writes it; the watchdog and the website read it) ----
HIDDEN = "A status line was hidden because it matched the private-words list (RUNBOOK section h)."


def _owner_only() -> set:
    return set(schedule.load()["owner_only"]["keys"])


def staleness(st, now: datetime | None = None) -> tuple[str, str]:
    """The dead-man check: (level, plain line) for a status.json document at `now`. Every tick writes a new one, so
    one older than the schedule allows (20 minutes in market hours, 75 otherwise; WARN at 1.5x, FAIL at 3x) means
    ticks have stopped or are failing before their end."""
    now = (now or datetime.now(timezone.utc)).astimezone(cal.ET)
    g = _dt(st.get("generated")) if isinstance(st, dict) else None
    if not g:
        return FAIL, "Arena status: status.json is missing or unreadable, so nobody can tell whether the arena is running."
    age = now - g
    mode, every, warn, fail = gap_limits(now, "status")
    lvl = FAIL if age > fail else WARN if age > warn else OK
    tail = {OK: ".", WARN: ": the latest trading updates may have failed or been skipped.",
            FAIL: ": the arena looks down (trading updates stopped or failing; RUNBOOK sections a and h)."}[lvl]
    return lvl, f"Arena status: written {_ago(age)} ago (a new one is expected about every {int(_mins(every))} minutes){tail}"


def _stale_times(g: datetime) -> tuple[str | None, str | None]:
    """When a status.json written at g turns WARN and FAIL, so a reader (the website) needs no schedule of its own."""
    out = {WARN: None, FAIL: None}
    for k in range(1, 12 * 60 + 1):
        t = g + timedelta(minutes=k)
        lvl = staleness({"generated": g.isoformat()}, t)[0]
        for L in (WARN, FAIL):
            if out[L] is None and _RANK[lvl] <= _RANK[L]:
                out[L] = t.isoformat(timespec="minutes")
        if out[FAIL]:
            break
    return out[WARN], out[FAIL]


def _next_event(now: datetime) -> str | None:
    t = now.astimezone(cal.ET)
    for d in (t.date(), t.date() + timedelta(days=1)):
        for e in schedule.plan(d):
            if e["at"] == "00:00":
                continue
            when = schedule.at(d, e["at"])
            if when > t:
                return f"{when:%a %I:%M %p} ET: {e['what']}"
    return None


def build_status(res: dict, prev=None, live_sha: str | None = None, content_sha: str | None = None,
                 words_pattern=None) -> dict:
    """The status.json document: ids only (bots and League players by id, never a display name or nickname), one
    plain line per check, each with since-when (carried from the previous file while its level stays the same) and
    needs_owner (true only for what only the owner can do: a secret, a GitHub setting)."""
    now = _dt(res["checked"]).astimezone(cal.ET)
    names = _display_names()
    before = {c.get("id"): c for c in (prev.get("checks") or [])} if isinstance(prev, dict) else {}
    owner = _owner_only()
    stamp = now.isoformat(timespec="seconds")
    lines = []
    for c in res["checks"]:
        txt = ids_only(c["text"], names)
        if words_pattern is not None:
            from . import privacy
            if privacy.scan_text(txt, words_pattern):
                txt = HIDDEN
        old = before.get(c["key"]) or {}
        since = old.get("since") if old.get("level") == c["level"] and old.get("since") else stamp
        lines.append({"id": c["key"], "level": c["level"], "text": txt, "since": since,
                      "needs_owner": c["key"] in owner and c["level"] != OK})
    overall = FAIL if res["fails"] else WARN if res["warns"] else OK
    po = prev.get("overall") if isinstance(prev, dict) else None
    overall_since = prev.get("overall_since") if po == overall and prev.get("overall_since") else stamp
    top = next((l for l in lines if l["level"] == overall), None) if overall != OK else None
    summary = "All systems normal" if overall == OK else top["text"] if top else res["verdict"]
    warn_at, fail_at = _stale_times(now)
    mode = gap_limits(now, "status")[0]
    return {"schema": 1, "generated": stamp, "overall": overall, "overall_since": overall_since, "summary": summary,
            "verdict": res["verdict"], "fail_key": res["fail_key"], "day": schedule.day_kind(now.date()), "mode": mode,
            "next": _next_event(now), "stale_warn_after": warn_at, "stale_fail_after": fail_at,
            "needs_owner": any(l["needs_owner"] for l in lines),
            "code": (live_sha or "")[:12] or None, "content": (content_sha or "")[:12] or None,
            "rolled_back": bool(res.get("rollback")), "rollback": res.get("rollback"), "checks": lines}


def write_status(store_dir: Path, res: dict, live_sha: str | None = None, content_sha: str | None = None) -> dict:
    """Write STORE/status.json (data branch) and STORE/site/status.json (the website); both are public. Lines that
    match the private-words list (PRIVATE_WORDS) are hidden; if anything still matches, both copies carry only the
    time and the overall level (still a dead-man signal). The matched word is never printed."""
    from . import privacy
    pat = privacy.pattern(privacy.words())
    prev = _read_json(store_dir / "status.json")
    doc = build_status(res, prev, live_sha, content_sha, pat)
    if pat is not None and privacy.scan_text(json.dumps(doc, indent=1), pat):
        doc = {k: doc[k] for k in ("schema", "generated", "overall", "stale_warn_after", "stale_fail_after", "rolled_back")}
        doc.update(summary=HIDDEN, checks=[])
        print("::warning::status.json matched the private-words list after hiding its lines; only the overall level is kept")
    (store_dir / "status.json").write_text(json.dumps(doc, indent=1) + "\n")
    site = store_dir / "site" / "status.json"
    site.parent.mkdir(parents=True, exist_ok=True)
    site.write_text(json.dumps(doc, separators=(",", ":")))
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs")
    ap.add_argument("--releases")
    ap.add_argument("--site")
    ap.add_argument("--json")
    ap.add_argument("--fail-key")
    ap.add_argument("--now")
    ap.add_argument("--live-sha", default=os.environ.get("LIVE_SHA"))
    ap.add_argument("--content-sha", default=os.environ.get("CONTENT_SHA"))
    ap.add_argument("--write-status", metavar="STORE", help="write STORE/status.json and STORE/site/status.json")
    ap.add_argument("--watch", metavar="STATUS_JSON", help="only the dead-man check on a status.json file")
    a = ap.parse_args(argv)
    if a.watch:
        lvl, line = staleness(_read_json(Path(a.watch)), _dt(a.now) if a.now else None)
        print(f"{lvl:<4}  {line}")
        return 1 if lvl == FAIL else 0
    load = lambda p: _read_json(Path(p)) if p else None
    res = status(_dt(a.now) if a.now else None, runs=load(a.runs), releases=load(a.releases), site=load(a.site),
                 live_sha=a.live_sha)
    print(text(res))
    if a.write_status:
        write_status(Path(a.write_status), res, a.live_sha, a.content_sha)
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    if a.fail_key:
        Path(a.fail_key).write_text(res["fail_key"])
    return 1 if res["fails"] else 0


if __name__ == "__main__":
    sys.exit(main())
