"""Seasons (contests) and competitors.

A season is a JSON file in config/seasons/: dates, starting cash, rules and
competitors. Adding a family member's agent or a new contest is a new file,
not new code.
"""
from __future__ import annotations

import json
import sys
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

from . import config

SEASON_DIR = config.CONFIG_DIR / "seasons"


ROSTER_ID = re.compile(r"^p\d{2}$")

# The League roster (owner decision, Dec 25): nicknames and recipes in config/league_roster.json, a season file's
# "roster_file". Roster changes are ordinary commits, checked in CI (arena.roster_check) before they reach `live`.
ROSTER_FILE_ENV = "ARENA_ROSTER_FILE"   # tests only: point every season's roster_file at a scratch file
# Transition (Dec 25): until the file has players, the old FAMILY_LEAGUE secret is still read, so no tick loses the
# League between this release and the roster commit. Remove with the secret (research/BACKLOG.md).
LEGACY_SECRET = "FAMILY_LEAGUE"
_WARNED: set = set()


def roster_path(s: dict) -> Path | None:
    """Where a season's roster file is (None for a season without one)."""
    rel = s.get("roster_file")
    if not rel:
        return None
    override = os.environ.get(ROSTER_FILE_ENV)
    return Path(override) if override else config.ROOT / rel


def _warn_once(key: str, text: str) -> None:
    if key not in _WARNED:   # once per run, not on every load
        _WARNED.add(key)
        print(text, file=sys.stderr)


def _ids(doc) -> set:
    comps = doc.get("competitors") if isinstance(doc, dict) else None
    return set(comps) if isinstance(comps, dict) else set()


def file_has_players(season_id: str = "family-league") -> bool:
    """True once the season's roster file lists a player (then the FAMILY_LEAGUE secret is no longer read)."""
    s = json.loads((SEASON_DIR / f"{season_id}.json").read_text())
    path = roster_path(s)
    try:
        doc = json.loads(path.read_text(encoding="utf-8")) if path and path.exists() else {}
    except (OSError, ValueError):
        return True   # a broken file is still the file: it is what the League reads
    return bool(isinstance(doc, dict) and doc.get("competitors"))


def roster_source(s: dict) -> tuple[str | None, str]:
    """(roster JSON text, where it came from: "file", "secret" or "none") for a season with a roster_file.

    The file wins once it lists any player. While it has none (or is missing), the FAMILY_LEAGUE secret is read
    if it is set, with a warning. A file that does not parse is returned as it is (its players sit out, as a broken
    secret's did): never silently swapped for the secret. Warnings name ids only."""
    path = roster_path(s)
    if path is None:
        return None, "none"
    try:
        text = path.read_text(encoding="utf-8") if path.exists() else ""
    except OSError:
        text = ""
    secret = os.environ.get(LEGACY_SECRET) or None
    try:
        doc = json.loads(text) if text.strip() else {}
    except ValueError:
        return text, "file"
    if not isinstance(doc, dict) or not isinstance(doc.get("competitors", {}), dict):
        return text, "file"
    if doc.get("competitors"):
        if secret:
            try:
                theirs = _ids(json.loads(secret))
            except ValueError:
                theirs = set()
            if theirs != _ids(doc):
                only_file = ", ".join(sorted(_ids(doc) - theirs)) or "none"
                only_secret = ", ".join(sorted(theirs - _ids(doc))) or "none"
                _warn_once("roster-differs", f"::warning::config/league_roster.json and the {LEGACY_SECRET} secret list "
                           f"different players (only in the file: {only_file}; only in the secret: {only_secret}); "
                           "the file is used")
        return text, "file"
    if secret:
        _warn_once("roster-fallback", f"::warning::League roster still read from the {LEGACY_SECRET} secret; "
                   "move it into config/league_roster.json")
        return secret, "secret"
    return (text or None), "file"


def parse_roster(raw: str | None) -> dict:
    """Competitors from roster JSON:
    {"competitors": {"p01": {"name": "<nickname>", "goal": null, "params": {<recipe>}, "next": {...}}}}.
    Ids are opaque (p01, p02, ...) so the public data branch never names anyone."""
    if not raw or not raw.strip():
        return {}
    comps = json.loads(raw).get("competitors", {})
    today = datetime.now().date().isoformat()
    for cid, c in comps.items():
        if not ROSTER_ID.match(cid):
            raise ValueError(f"private roster ids must look like p01, p02 (got an id of length {len(cid)})")
        # Monthly changes (owner, Dec 20): a new recipe waits in "next" until its effective date,
        # the first trading day of the following month, so every player switches on the same day.
        nxt = c.get("next")
        if nxt and nxt.get("effective", "9999") <= today:
            c["params"] = nxt["params"]
        c.setdefault("owner", "family")
        c.setdefault("strategy", "recipe")
    return comps


def private_roster(s: dict) -> dict:
    """A season's League players, from its roster file (config/league_roster.json)."""
    return parse_roster(roster_source(s)[0])


def is_public(s: dict) -> bool:
    return s.get("public", True)



def load(season_id: str) -> dict:
    s = json.loads((SEASON_DIR / f"{season_id}.json").read_text())
    if s.get("roster_file"):
        try:
            roster = private_roster(s)
        except (ValueError, TypeError, AttributeError, KeyError) as e:
            # A typo in the roster must not stop every bot (opening-day audit, Dec 22): the League's players sit out
            # until it is fixed, and the run log says so. Never print the roster itself.
            _warn_once(f"roster-error:{s['roster_file']}",
                       f"::warning::the League roster ({s['roster_file']}) could not be read ({type(e).__name__}): "
                       "its players sit out until it is fixed")
            roster = {}
            s["roster_error"] = type(e).__name__
        if roster and s.get("mode") == "family" and (s.get("rules") or {}).get("entries_close"):
            # Entries close (owner, Dec 23, P-20261223-6): a player who joined after the deadline sits out with no
            # account; one whose recipe changed outside the monthly change window keeps its account but does not
            # trade. Compared with the record the first tick after the deadline wrote (arena/entries.py).
            from . import entries
            refused = entries.verdicts(s, entries.raw_roster(s))
            for cid, why in refused.items():
                if why.startswith("joined after"):
                    roster.pop(cid, None)
                elif cid in roster:
                    roster[cid]["sits_out"] = why
            if refused:
                s["entries_refused"] = refused
        s["competitors"] = {**s["competitors"], **roster}
    s["start_dt"] = datetime.fromisoformat(s["start"])
    s["end_dt"] = datetime.fromisoformat(s["end"])
    return s


def all_seasons() -> list[dict]:
    return sorted((load(p.stem) for p in SEASON_DIR.glob("*.json")), key=lambda s: s["start_dt"])


def active(now: datetime, grace: timedelta = timedelta(hours=2)) -> list[dict]:
    """Seasons running now (plus a short grace after the end to record the final close)."""
    return [s for s in all_seasons() if s["start_dt"] <= now <= s["end_dt"] + grace]


def competitors(season: dict) -> dict:
    """Competitors that trade. Ones marked "pending" (still in research) are shown on the dashboard only, and so are
    League players sitting out for a recipe changed after entries closed ("sits_out", arena/entries.py)."""
    return {k: v for k, v in season["competitors"].items() if not v.get("pending") and not v.get("sits_out")}


def strategy_params(comp: dict) -> dict:
    return comp.get("params") or config.strategies()[comp["strategy"]]
