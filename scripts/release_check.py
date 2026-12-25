"""Release check (after the Dec 23 outage): run this commit's code on a COPY of the real data branch before CI
moves `live` to it.

On Dec 23 a private-words guard change passed every test (they use fixtures) and then failed every tick for 30
minutes, because the real data held text the fixtures didn't. So CI's `live-data-check` job checks out the data
branch read-only and runs this:

    python scripts/release_check.py <store>      # <store>: a checkout of the data branch; it is never changed

It runs three passes, each on its own fresh copy of the store in a temp folder:
  1. the real-time pass: scripts/tick_update.sh, the exact update and private-words guard tick.yml runs, now,
     with live quotes (at night this is mostly the off-hours, crypto-only path);
  2. and 3. the market-hours passes: the same script with ARENA_DRY_RUN_AT set to the next trading day's 9:46 ET
     (every bot's daily decision, Moonshot's options, the League recipes) and 10:05 ET (Crystal Ball's scan),
     using the dress rehearsal's offline quotes, made-up listed options and sample Kalshi markets, so no outside
     service can make them flaky. They get the League roster and the private words, as the tick does.
On each copy it replays the books against the ledgers before and after the update and checks the website files
were written. Nothing is committed or pushed; the copies are deleted at the end.

Exit 1 (CI refuses to promote) when the candidate code is at fault in any pass: the update crashed or saved nothing, a bot
hit an error the last real tick didn't have, the site build failed, the guard still blocked after hiding, or a
book stopped matching its ledger. An outside source being down (Kalshi, Yahoo, Alpaca, a rival's site: a
connection error, a timeout, an HTTP error, no prices) only warns, so it never holds a release back on its own.

Action logs are public: this prints what the tick prints (the public report, the guard's file:line messages) and
names accounts by season and id only. It never prints a secret, a private word or a League nickname.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess  # nosec B404
# (subprocess runs only our own scripts/tick_update.sh, with an argument list, never shell text)
import sys
import tempfile
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OFFLINE_TIMEOUT_S = 180   # a market-hours pass calls no outside service: a few seconds of engine time, 180 s is a hang
TICK_TIMEOUT_S = 420   # one update's share of the tick job's 10 minutes (tick.yml; the rest is setup and room for a rollback): past this it would be
# Error types that mean an outside source failed, not our code (requests, urllib, socket and ssl names).
OUTSIDE_ERRORS = {
    "ConnectionError", "ConnectTimeout", "ReadTimeout", "Timeout", "TimeoutError", "timeout", "HTTPError",
    "SSLError", "ProxyError", "ChunkedEncodingError", "RemoteDisconnected", "URLError", "gaierror",
    "ConnectionResetError", "ConnectionRefusedError", "ConnectionAbortedError", "IncompleteRead",
    "TooManyRedirects", "RetryError", "MaxRetryError", "NewConnectionError", "ProtocolError",
}
SKIPPED = re.compile(r"^(?P<who>.+?) skipped this update: (?P<err>[A-Za-z_][\w.]*)")
SITE_FAILED = "the site build failed"


def _error_type(warning: str) -> tuple[str, str] | None:
    """(who, error type) for a "<bot> skipped this update: <Type>[: message]" warning, else None."""
    m = SKIPPED.match(warning)
    return (m["who"], m["err"].rsplit(".", 1)[-1]) if m else None


def classify(warnings: list[str], before: list[str] | None = None) -> tuple[list[str], list[str]]:
    """(blocking problems, outside-source warnings) in one update's warnings. A bot error whose type is an outside
    failure only warns; so does one the last real tick (`before`, live code on the same data) already had, since
    this release didn't cause it. Any other bot error, or a failed site build, blocks."""
    had = {_error_type(w) for w in (before or [])} - {None}
    block, warn = [], []
    for w in warnings:
        e = _error_type(w)
        if e is not None:
            if e[1] in OUTSIDE_ERRORS:
                warn.append(f"{w} (an outside source failed, not this code)")
            elif e in had:
                warn.append(f"{w} (the last real update had the same error, so this release didn't cause it)")
            else:
                block.append(w)
        elif SITE_FAILED in w:
            block.append(w)
        else:
            warn.append(w)
    return block, warn


def new_mismatches(before: dict, after: dict) -> dict:
    """Accounts whose books stopped matching their ledgers in this update (or whose problems changed)."""
    return {k: v for k, v in after.items() if before.get(k) != v}


def _replay(store: Path) -> tuple[dict | None, set]:
    """(mismatches, public season ids) for the store, with this process reading it; None if the check itself
    crashed (an unreadable state file), with the error type printed."""
    os.environ["STORE_DIR"] = str(store)
    from arena import replay, season
    public = {s["id"] for s in season.all_seasons() if season.is_public(s)}
    try:
        return replay.check(), public
    except Exception as e:   # noqa: BLE001 - reported as a problem, never a traceback (it could show private data)
        print(f"the books check could not read the store ({type(e).__name__})")
        return None, public


def _describe(bad: dict, public: set) -> list[str]:
    """One line per account. A private season's details (holdings, cash) stay out of the public log."""
    out = []
    for k, probs in sorted(bad.items()):
        out.append(f"{k}: {'; '.join(probs)}" if k.split("/", 1)[0] in public else f"{k}: {len(probs)} problem(s)")
    return out


def _run_lines(store: Path) -> list[dict]:
    rows = []
    for f in sorted((store / "runs").glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    return rows


# The market-hours passes (arch review Dec 24, finding 4): pushes mostly land at night, when the real-time pass
# only runs the off-hours, crypto-only path. These two run the dress rehearsal's offline tick (offline quotes from
# the last close, made-up listed options, sample Kalshi markets: scripts/dry_run.py --at) on fresh copies of the
# real data at the next trading day's 9:46 ET (every bot's daily decision, Moonshot's options, the League recipes)
# and 10:05 ET (Crystal Ball's market scan; its copy decides there too, as after a missed 9:46 tick).
MARKET_PASSES = (("9:46 ET decision", time(9, 46)), ("10:05 ET Crystal Ball scan", time(10, 5)))
# The offline passes call no outside service: rivals, Alpaca quotes and option chains are left out (the dry run
# swaps in its own). PRIVATE_WORDS stays, so the guard runs on real data; the League reads config/league_roster.json
# (FAMILY_LEAGUE too, only while that file has no players: transition, Dec 25).
OFFLINE_DROP = ("RIVALS_FETCH", "ALPACA_API_KEY", "ALPACA_SECRET_KEY")


def next_trading_day(now: datetime | None = None) -> date:
    """The first NYSE trading day after today (ET). Strictly after, so a check at 8 PM and one at 11 AM on the
    same day test the same morning (a 9:46 that already passed today would test nothing new)."""
    from arena import calendar as cal
    d = (now or datetime.now(cal.ET)).astimezone(cal.ET).date() + timedelta(days=1)
    while not cal.is_trading_day(d):
        d += timedelta(days=1)
    return d


def _baseline(rows: list[dict], regular: bool = False) -> list[str]:
    """Warnings of the last real tick (live code on this data), and for a market-hours pass also those of the
    last real regular-hours tick, so a bot error live code already has doesn't block an unrelated release."""
    out = list(rows[-1].get("warnings", [])) if rows else []
    if regular:
        reg = [r for r in rows if r.get("session") == "regular"]
        out += reg[-1].get("warnings", []) if reg else []
    return out


def _one_pass(src: Path, copy: Path, label: str, env: dict | None, baseline: list[str],
              timeout: int = TICK_TIMEOUT_S) -> tuple[list, list]:
    """Copy `src` to `copy`, run scripts/tick_update.sh on the copy, and return (blocking problems, warnings),
    each line prefixed with the pass's label."""
    shutil.copytree(src, copy, symlinks=True)
    block, warn = [], []
    before_bad, _ = _replay(copy)
    runs_before = _run_lines(copy)
    try:
        r = subprocess.run([str(ROOT / "scripts" / "tick_update.sh"), str(copy)], cwd=ROOT, env=env,
                           timeout=timeout, check=False)
        code = r.returncode
    except subprocess.TimeoutExpired:
        code = None
        block.append(f"the update ran past {timeout}s: the real tick would be killed at its time limit"
                     if timeout == TICK_TIMEOUT_S else f"the offline update ran past {timeout}s: something in the code hangs")
    runs_after = _run_lines(copy)
    new = runs_after[len(runs_before):]
    warnings = new[-1].get("warnings", []) if new else []
    b, w = classify(warnings, baseline)
    block += b
    warn += w
    if code == 3:
        if not new:
            block.append("the update crashed before writing its run log (see the error above)")
        elif not b:   # nothing saved, but every bot error was an outside failure
            warn.append("no bot could save this update, and every error was an outside source failing")
        else:
            block.append("no bot could save this update")
    elif code == 4:
        block.append("the private-words guard still blocked after hiding: the real tick would save nothing")
    elif code not in (0, None):
        block.append(f"the update and guard script failed (exit {code})")
    if code is not None:
        try:
            json.loads((copy / "site" / "summary.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            block.append("the website's summary.json is missing or unreadable after the update")
        after_bad, public = _replay(copy)
        if after_bad is None:
            (warn if before_bad is None else block).append(
                "the books check could not read the store after the update" +
                (" (nor before it, so this release didn't cause it)" if before_bad is None else ""))
        elif before_bad is not None:
            moved = new_mismatches(before_bad, after_bad)
            block += [f"books vs ledger: {x}" for x in _describe(moved, public)]
        if before_bad and env is None:   # said once, by the real-time pass
            warn += [f"books vs ledger, already off before this update: {x}" for x in _describe(before_bad, public)]
    return [f"{label}: {x}" for x in block], [f"{label}: {x}" for x in warn]


def check(store: str, keep: str | None = None, now: datetime | None = None, market: bool = True) -> int:
    """Run the check on copies of `store`; 0 to promote, 1 to refuse. `keep`: make the copies in this folder
    (tests). `now`: the wall clock (tests); the market passes test the trading day after it. `market`: False runs
    the real-time pass only."""
    src = Path(store).resolve()
    if not (src / "seasons").is_dir() and not (src / "runs").is_dir():
        print(f"::error::{store} doesn't look like a data-branch checkout")
        return 1
    tmp = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="arena-release-check-"))
    try:
        rows = _run_lines(src)
        print("Release check, pass 1: one real-time update on a copy of the real data", flush=True)
        block, warn = _one_pass(src, tmp / "store", "real-time update", None, _baseline(rows))
        day = next_trading_day(now)
        for i, (label, at) in enumerate(MARKET_PASSES if market else (), start=2):
            stamp = datetime.combine(day, at).isoformat(timespec="minutes")
            print(f"Release check, pass {i}: offline update at {stamp} ET on a fresh copy", flush=True)
            env = {k: v for k, v in os.environ.items() if k not in OFFLINE_DROP}
            env["ARENA_DRY_RUN_AT"] = stamp
            b, w = _one_pass(src, tmp / f"store-{at:%H%M}", f"{day} {label} (offline)", env,
                             _baseline(rows, True), OFFLINE_TIMEOUT_S)
            block += b
            warn += w
        for x in warn:
            print(f"::warning::release check: {x}")
        for x in block:
            print(f"::error::release check: {x}")
        if block:
            print("Release check FAILED: live stays on its current code. See docs/RUNBOOK.md (j).")
            return 1
        print("Release check passed: this code ran a full update on a copy of the real data"
              + (f", and the {day} 9:46 and 10:05 ET updates offline" if market else "")
              + (" (with the warnings above)" if warn else ""))
        return 0
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        print(__doc__)
        sys.exit(2)
    sys.exit(check(sys.argv[1]))
