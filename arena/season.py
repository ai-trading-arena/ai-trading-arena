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

from . import config

SEASON_DIR = config.CONFIG_DIR / "seasons"


ROSTER_ID = re.compile(r"^p\d{2}$")


def private_roster(secret_name: str) -> dict:
    """Competitors kept out of the public repo, read from a GitHub secret (JSON):
    {"competitors": {"p01": {"name": "<nickname>", "goal": null, "params": {<recipe>}}}}.
    Ids are opaque (p01, p02, ...) so the public data branch never names anyone."""
    raw = os.environ.get(secret_name)
    if not raw:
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


def is_public(s: dict) -> bool:
    return s.get("public", True)


_WARNED: set = set()


def load(season_id: str) -> dict:
    s = json.loads((SEASON_DIR / f"{season_id}.json").read_text())
    if s.get("roster_secret"):
        try:
            roster = private_roster(s["roster_secret"])
        except (ValueError, TypeError, AttributeError, KeyError) as e:
            # A typo in the roster secret must not stop every bot (opening-day audit, Dec 22): the League's
            # players sit out until it is fixed, and the run log says so. Never print the secret itself.
            if s["roster_secret"] not in _WARNED:   # once per run, not on every load
                _WARNED.add(s["roster_secret"])
                print(f"::warning::{s['roster_secret']} secret could not be read ({type(e).__name__}): "
                      f"its players sit out until it is fixed", file=sys.stderr)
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
