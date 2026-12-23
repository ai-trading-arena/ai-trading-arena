"""Release check (after the Dec 23 outage): run this commit's code on a COPY of the real data branch before CI
moves `live` to it.

On Dec 23 a private-words guard change passed every test (they use fixtures) and then failed every tick for 30
minutes, because the real data held text the fixtures didn't. So CI's `live-data-check` job checks out the data
branch read-only and runs this:

    python scripts/release_check.py <store>      # <store>: a checkout of the data branch; it is never changed

It copies the store to a temp folder and, on the copy only:
  1. replays the books against the ledgers (to know which mismatches were already there),
  2. runs scripts/tick_update.sh, the exact update and private-words guard tick.yml runs,
  3. replays the books again and checks the website files were written.
Nothing is committed or pushed; the copy is deleted at the end.

Exit 1 (CI refuses to promote) when the candidate code is at fault: the update crashed or saved nothing, a bot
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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TICK_TIMEOUT_S = 420   # the tick job is killed at 8 minutes (tick.yml) and its setup takes about 1: past this it would be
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


def check(store: str, keep: str | None = None) -> int:
    """Run the check on a copy of `store`; 0 to promote, 1 to refuse. `keep`: copy into this folder (tests)."""
    src = Path(store).resolve()
    if not (src / "seasons").is_dir() and not (src / "runs").is_dir():
        print(f"::error::{store} doesn't look like a data-branch checkout")
        return 1
    tmp = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="arena-release-check-"))
    copy = tmp / "store"
    try:
        shutil.copytree(src, copy, symlinks=True)
        block, warn = [], []
        before_bad, _ = _replay(copy)
        runs_before = _run_lines(copy)
        last_real = runs_before[-1].get("warnings", []) if runs_before else []
        try:
            r = subprocess.run([str(ROOT / "scripts" / "tick_update.sh"), str(copy)], cwd=ROOT,
                               timeout=TICK_TIMEOUT_S, check=False)
            code = r.returncode
        except subprocess.TimeoutExpired:
            code = None
            block.append(f"the update ran past {TICK_TIMEOUT_S}s: the real tick would be killed at its time limit")
        runs_after = _run_lines(copy)
        new = runs_after[len(runs_before):]
        warnings = new[-1].get("warnings", []) if new else []
        b, w = classify(warnings, last_real)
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
            if before_bad:
                warn += [f"books vs ledger, already off before this update: {x}" for x in _describe(before_bad, public)]
        for x in warn:
            print(f"::warning::release check: {x}")
        for x in block:
            print(f"::error::release check: {x}")
        if block:
            print("Release check FAILED: live stays on its current code. See docs/RUNBOOK.md (j).")
            return 1
        print("Release check passed: this code ran a full update on a copy of the real data"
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
