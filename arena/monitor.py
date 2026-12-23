"""Is everything OK right now? One check over every moving part of the arena (monitoring review, Dec 22).

    STORE_DIR=../store python -m arena.monitor [--runs runs.json] [--releases releases.json] [--site summary.json]
                                               [--json out.json] [--fail-key out.txt] [--now ISO]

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
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from . import calendar as cal, config, store

OK, WARN, FAIL = "OK", "WARN", "FAIL"
_RANK = {FAIL: 0, WARN: 1, OK: 2}

DECIDE_BY = time(10, 30)        # stock bots decide on the first regular-hours update after 9:45 AM ET
CRYSTAL_BY = time(11, 0)        # Crystal Ball looks for bets from 10 AM ET, every day
SETTLE_GRACE = timedelta(hours=36)   # a bet whose market closed this long ago should have settled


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


def _prev_trading_day(d: date) -> date:
    d -= timedelta(days=1)
    while not cal.is_trading_day(d):
        d -= timedelta(days=1)
    return d


class Checks:
    def __init__(self, now: datetime, root: Path, runs=None, releases=None, site=None):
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

    def market_window(self) -> tuple[datetime, datetime] | None:
        """Regular hours plus 15 minutes, when ticks come every 15 minutes."""
        if not cal.is_trading_day(self.today):
            return None
        start = datetime.combine(self.today, time(9, 30), cal.ET)
        end = datetime.combine(self.today, cal.close_time(self.today), cal.ET) + timedelta(minutes=15)
        return (start, end) if start <= self.now <= end else None

    def ticks(self) -> None:
        rows = self._run_log()
        if not rows:
            self.add(FAIL, "tick_age", "Trading updates: the run log on the data branch has no updates at all in the last few days.")
            return
        last = rows[-1]
        age = self.now - _dt(last["t"])
        win = self.market_window()
        if win and self.now - win[0] >= timedelta(minutes=35):
            warn, fail, every = timedelta(minutes=35), timedelta(minutes=60), "15 minutes in market hours"
        else:
            warn, fail, every = timedelta(minutes=150), timedelta(hours=4), "hour outside market hours"
        lvl = FAIL if age > fail else WARN if age > warn else OK
        self.add(lvl, "tick_age", f"Trading updates: the last one ran {_ago(age)} ago (one should run every {every}).")
        ws = last.get("warnings") or []
        if any(w.startswith("no prices from any source") for w in ws):
            self.add(FAIL, "no_prices", "Prices: the latest update got no prices from any source, so nobody traded.")
        elif last.get("source") == "yahoo (backup)":
            self.add(WARN, "backup_prices", "Prices: Alpaca failed at the latest update; Yahoo's backup prices (about 15 minutes behind) were used.")
        if any("roster secret" in w for w in ws):
            self.add(FAIL, "roster", "The League: the player list (FAMILY_LEAGUE secret) could not be read, so the players are sitting out. "
                                     "Fix the secret with the League page's Copy secret value button.")
        late = [w.split(": ", 1)[-1] for w in ws if "after entries closed" in w or "outside the monthly change window" in w]
        if late:   # ids only (the run log is public); arena/entries.py
            self.add(WARN, "entries_closed", "The League: entries are closed, so these players sit out: " + "; ".join(late[:4])
                     + ". Fix the FAMILY_LEAGUE secret, or accept on purpose (RUNBOOK, entries close).")
        if any(w.startswith("price history is stale") for w in ws):
            self.add(WARN, "stale_history", "Prices: the bots' daily price history is more than 4 days old (the nightly job may be failing).")
        held = [w for w in ws if " held off trading" in w or " waited:" in w or " held: no fresh pick" in w]
        if held:
            self.add(WARN, "held", "Bots sitting out at the latest update: " + "; ".join(held[:4]) + ".")
        # Crystal Ball's scans today (10 AM to 4 PM ET, every day): more than half skipped means Kalshi trouble.
        scans = [r for r in rows if _dt(r["t"]).astimezone(cal.ET).date() == self.today
                 and 10 <= _dt(r["t"]).astimezone(cal.ET).hour < 16]
        skipped = [r for r in scans if any(w.startswith("Crystal Ball skipped") for w in r.get("warnings") or [])]
        if len(scans) >= 2 and len(skipped) * 2 > len(scans):
            self.add(FAIL, "kalshi", f"Crystal Ball: skipped {len(skipped)} of its {len(scans)} scans today "
                                     "(prediction-market data problem; Kalshi may be down; RUNBOOK section g).")
        if (last.get("seconds") or 0) > 240:
            self.add(WARN, "slow", f"Trading updates: the latest one took {last['seconds']:.0f} seconds (the limit is 8 minutes).")
        self.last_tick = last

    # ---- each bot's daily decision and the books ----
    def _live_seasons(self) -> list[dict]:
        out = []
        for p in sorted((config.CONFIG_DIR / "seasons").glob("*.json")):
            s = _read_json(p) or {}
            start, end = _dt(s.get("start")), _dt(s.get("end"))
            if start and end and start <= self.now <= end:
                out.append({"id": s.get("id", p.stem), "start": start.astimezone(cal.ET), "end": end})
        return out

    def decisions(self) -> None:
        from . import replay
        late, missed, settle, mism, n = [], [], [], [], 0
        for s in self._live_seasons():
            d = self.store / "seasons" / s["id"] / "state"
            for f in sorted(d.glob("*.json")) if d.exists() else []:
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
                if st.get("kind") == "event":
                    for k, pos in (st.get("positions") or {}).items():
                        c = _dt(pos.get("close_time"))
                        if c and self.now - c > SETTLE_GRACE:
                            settle.append(who)
                            break
                    # Crystal Ball looks every day from 10 AM ET
                    if s["start"].date() < self.today and self.now.time() >= CRYSTAL_BY and last != self.today.isoformat():
                        (missed if last < (self.today - timedelta(days=1)).isoformat() else late).append(f"{who} (last {last or 'never'})")
                    continue
                prev = _prev_trading_day(self.today)
                due_today = cal.is_trading_day(self.today) and self.now.time() >= DECIDE_BY and s["start"].date() <= self.today
                due_prev = s["start"].date() <= prev
                if due_prev and last < prev.isoformat():
                    missed.append(f"{who} (last {last or 'never'})")
                elif due_today and last != self.today.isoformat():
                    late.append(f"{who} (last {last or 'never'})")
        if n == 0:
            self.add(OK, "decisions", "Bots: no season is live right now.")
            return
        if missed:
            self.add(FAIL, "missed_day", "Bots that missed a whole day's decision: " + _names(missed) + ". Check the latest update's warnings.")
        if late:
            self.add(WARN, "late_decision", "Bots that haven't made today's decision yet: " + _names(late) + ".")
        if not missed and not late:
            self.add(OK, "decisions", f"Bots: all {n} accounts in live seasons are up to date with their decisions.")
        if settle:
            self.add(WARN, "unsettled", "Crystal Ball: bets on markets that closed over 36 hours ago are still unsettled (" + ", ".join(settle) + ").")
        if mism:
            self.add(FAIL, "ledger", "Books: these accounts no longer match their trade ledgers: " + ", ".join(mism)
                     + ". Run python -m arena.replay (RUNBOOK section b).")

    def finals(self) -> None:
        """A season that ended should get its official final results from the nightly job within about a day."""
        for p in sorted((config.CONFIG_DIR / "seasons").glob("*.json")):
            s = _read_json(p) or {}
            end = _dt(s.get("end"))
            if not end or not timedelta(hours=30) < self.now - end < timedelta(days=30):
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
                lvl = FAIL if self.now - end > timedelta(hours=54) else WARN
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
        market = cal.is_trading_day(self.today) and time(9, 30) <= self.now.time() <= time(16, 15)
        limit = timedelta(hours=3 if market else 6)
        if age > limit:
            self.add(FAIL, "data_commit", f"Data branch: nothing saved for {_ago(age)} (limit {limit.seconds // 3600} hours"
                     f"{' in market hours' if market else ''}). Ticks are failing to save or not running (RUNBOOK section a).")

    def health(self) -> None:
        """The run-log health check for the last day, the same one the nightly session reads (arena.health)."""
        from . import health
        h = health.summary(1, self.now)
        v = h.get("verdict", "")
        if v.startswith("Needs a look"):
            self.add(FAIL, "health", "Health check (last 24 hours): " + v + ".")

    def nightly(self) -> None:
        """A successful 'Nightly data and backtest' run since the last weekday evening's (it runs 8:37 PM ET Mon-Fri)."""
        if self.runs is None:
            return
        # The latest weekday evening whose run should be done by 4 AM ET the next morning (GitHub can start it hours late).
        d = self.today
        while not (d.weekday() < 5 and self.now >= datetime.combine(d + timedelta(days=1), time(4, 0), cal.ET)):
            d -= timedelta(days=1)
        due = datetime.combine(d, time(19, 0), cal.ET)
        runs = self.runs.get("workflow_runs", []) if isinstance(self.runs, dict) else []
        ok = [r for r in runs if (r.get("path") or "").endswith("nightly.yml") and r.get("conclusion") == "success"
              and _dt(r.get("created_at")) and _dt(r["created_at"]) >= due]
        if not ok:
            self.add(FAIL, "nightly", f"Nightly job: no successful 'Nightly data and backtest' run since {d:%a %b %d} evening "
                     "(Actions, Nightly data and backtest, Run workflow).")

    # ---- the website ----
    def website(self) -> None:
        last = getattr(self, "last_tick", None)
        if not last:
            return
        built = _read_json(self.store / "site" / "summary.json") or {}
        bt = _dt((built.get("tick") or {}).get("time"))
        lt = _dt(last["t"])
        if bt and lt and lt - bt > timedelta(minutes=20):
            self.add(FAIL if lt - bt > timedelta(hours=1) else WARN, "site_data", f"Website data: the latest update ({lt:%H:%M} ET) did not rebuild it; it still shows {bt.astimezone(cal.ET):%b %d %H:%M} ET "
                                        "(usually the private-words guard holding the site back).")
        if self.site is None:
            return
        pt = _dt((self.site.get("tick") or {}).get("time")) if isinstance(self.site, dict) else None
        if not pt:
            self.add(WARN, "site_live", "Website: could not read the public site's data.")
            return
        lag = lt - pt
        lvl = FAIL if lag > timedelta(hours=1) else WARN if lag > timedelta(minutes=30) else OK
        self.add(lvl, "site_live", f"Website: shows the update of {pt.astimezone(cal.ET):%b %d %H:%M} ET"
                 + (f", {_ago(lag)} behind the latest one (the deploy step may be failing)." if lvl != OK else ", the latest one."))

    # ---- content the nightly job and the nightly Claude session put on main ----
    def content(self) -> None:
        now = self.now
        d = self.today
        while not (cal.is_trading_day(d) and datetime.combine(d, cal.close_time(d), cal.ET) + timedelta(hours=10) <= now):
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
        if not eu or now - eu > timedelta(days=4):
            self.add(WARN, "events", "Event calendar (Fed and inflation dates): not refreshed for over 4 days.")
        elif ev.get("problems"):
            self.add(WARN, "events", "Event calendar: the last refresh reported a problem: " + str(ev["problems"][0])[:160])
        bt = _read_json(self.root / "data" / "backtest" / "results.json") or {}
        g = _dt(bt.get("generated"))
        if not g or now - g > timedelta(days=4):
            self.add(WARN, "backtest", "Backtest and goal odds: not refreshed by the nightly job for over 4 days.")
        self.pick()
        self.changelog()

    def pick(self) -> None:
        from . import claude_pick
        p = config.strategies().get("claude", {})
        try:
            pick = json.loads((self.root / "config" / "claude_pick.json").read_text())
        except (OSError, ValueError):
            self.add(FAIL, "pick", "Claude's Pick: config/claude_pick.json is missing or not valid JSON, so the bot holds.")
            return
        probs = claude_pick.problems(pick, p) if p else []
        if probs:
            self.add(FAIL, "pick", "Claude's Pick: tonight's pick is invalid (" + "; ".join(probs[:3]) + "), so the bot holds.")
            return
        try:
            age = (self.today - date.fromisoformat(pick["as_of"])).days
        except (KeyError, TypeError, ValueError):
            self.add(FAIL, "pick", "Claude's Pick: the pick has no valid date, so the bot holds.")
            return
        stale = p.get("stale_days", 5)
        # Trading days since the night it was made (a Friday pick is fresh all weekend and Monday).
        d0 = date.fromisoformat(pick["as_of"])
        tdays = sum(cal.is_trading_day(d0 + timedelta(days=k)) for k in range(1, age + 1))
        lvl = FAIL if age >= stale or tdays > 2 else WARN if age >= 2 and tdays >= 2 else OK
        msg = f"Claude's Pick: made for {pick['as_of']}"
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
        if not newest or (self.today - date.fromisoformat(newest)).days > 2:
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
        for wf in ("kalshi.yml", "insiders.yml", "codeql.yml", "roster-check.yml"):
            done = [r for r in by.get(wf, []) if r.get("status") == "completed" and r.get("conclusion") != "cancelled"]
            if done and done[0].get("conclusion") in bad and self.now - _dt(done[0]["created_at"]) < timedelta(days=2):
                self.add(WARN, f"run:{wf}", f"Actions: the latest '{done[0].get('name', wf)}' run failed.")
        ci = [r for r in by.get("ci.yml", []) if r.get("head_branch") == "main" and r.get("status") == "completed"
              and r.get("conclusion") != "cancelled"]
        if ci and ci[0].get("conclusion") in bad:
            self.add(WARN, "run:ci.yml", "Actions: CI failed on the latest push to main; the bots keep running the last version that passed.")
        hb = by.get("heartbeat.yml", [])
        if runs and not any(r.get("status") in ("in_progress", "queued", "waiting", "pending", "requested") for r in hb):
            self.add(WARN, "heartbeat", "Actions: no Market-day heartbeat is running or queued (the next tick restarts it).")
        if self.today.weekday() == 5 and self.now.time() >= time(11, 0):
            ok = [r for r in by.get("family-card.yml", []) if r.get("conclusion") == "success"
                  and _dt(r.get("created_at")) and _dt(r["created_at"]).astimezone(cal.ET).date() == self.today]
            if not ok:
                self.add(WARN, "family_card", "Family card: no successful run this Saturday morning (Actions, Family card (Saturday), Run workflow).")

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
            if r is not None and r > timedelta(days=4):
                self.add(WARN, "insider_recent", f"Whale Watcher data: the latest SEC filings are {_ago(r)} old (the nightly job refreshes them).")
        k = asset_age("kalshi-data", "kalshi_daily.csv.gz")
        if k is None or k > timedelta(days=40):
            self.add(WARN, "kalshi_data", "Crystal Ball history (kalshi-data release): missing or over 40 days old; only its backtest uses it.")

    def run(self) -> list[dict]:
        for step in (self.ticks, self.data_branch, self.health, self.decisions, self.finals, self.website, self.nightly, self.content, self.actions, self.data_releases):
            try:
                step()
            except Exception as e:   # a broken check is itself a finding, never a crash
                self.add(WARN, f"check:{step.__name__}", f"Monitor: the {step.__name__} check could not run ({type(e).__name__}).")
        self.out.sort(key=lambda c: _RANK[c["level"]])
        return self.out


def status(now: datetime | None = None, root: Path | None = None, runs=None, releases=None, site=None) -> dict:
    now = (now or datetime.now(timezone.utc)).astimezone(cal.ET)
    checks = Checks(now, root or config.ROOT, runs, releases, site).run()
    fails = [c for c in checks if c["level"] == FAIL]
    warns = [c for c in checks if c["level"] == WARN]
    head = ("All OK" if not fails and not warns else
            f"{len(fails)} problem{'s' * (len(fails) != 1)}, {len(warns)} to watch")
    return {"checked": now.isoformat(timespec="seconds"), "verdict": head, "fails": len(fails), "warns": len(warns),
            "checks": checks, "fail_key": fail_key(now, checks)}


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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs")
    ap.add_argument("--releases")
    ap.add_argument("--site")
    ap.add_argument("--json")
    ap.add_argument("--fail-key")
    ap.add_argument("--now")
    a = ap.parse_args(argv)
    load = lambda p: _read_json(Path(p)) if p else None
    res = status(_dt(a.now) if a.now else None, runs=load(a.runs), releases=load(a.releases), site=load(a.site))
    print(text(res))
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    if a.fail_key:
        Path(a.fail_key).write_text(res["fail_key"])
    return 1 if res["fails"] else 0


if __name__ == "__main__":
    sys.exit(main())
