"""Entries close: after a season's rules.entries_close date, no new players and no recipe changes outside the
monthly change window (owner approved, Control room P-20261223-6, Dec 23).

Any commit can change the roster (config/league_roster.json), so the first trading tick after entries close
records each player's id and a fingerprint of its recipe (a hash of the canonical JSON, never the nickname or the recipe itself) in the data branch:

    store/seasons/<season>/entries_lock.json
    {"closed": "2027-01-02", "made": "2027-01-03", "players": {"p01": {"now": "<hash>", "next": null}, ...}}

From then on every load of the season compares the roster with that record:
  * an id not in the record joined after entries closed: it sits out (no account, no trades);
  * a player whose recipe in effect today differs from the recorded one changed it outside the change window: it
    sits out (keeps its account, does not trade) until the recipe is put back or the owner accepts the change;
  * a new recipe staged in "next" for one of rules.change_days (the first trading days of Feb and Mar) is the
    monthly change window: accepted any time before that day (up to and including it), and on that day it becomes
    the recorded recipe. A "next" for any other date is refused.
Players already in are never affected while they keep their recipe.

The owner can accept a late player or a change on purpose: add {"id": "p07", "recipe": "<fingerprint>"} to
"entries_overrides" in the season file (the roster check prints the exact line). It accepts that player with
exactly that recipe, once recorded; any later change is checked as usual.

Only the tick writes the record (`record`); the roster check and every other reader only compare (`verdicts`).
Every message names players by id: Action logs and the run log are public.
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime
from pathlib import Path

from . import config, store
from .calendar import ET

LOCK_FILE = "entries_lock.json"
SEASON_DIR = config.CONFIG_DIR / "seasons"
_ID_LEN = 3


DAY: str | None = None   # set by the tick to its own New York date, so every load in that tick agrees with it


def today() -> str:
    """New York date (the arena's clock, or the running tick's), as YYYY-MM-DD."""
    return DAY or datetime.now(ET).date().isoformat()


def fingerprint(params) -> str:
    """Short stable hash of a recipe (sorted keys, no whitespace). Not personal: recipes hold symbols and weights."""
    canon = json.dumps(params, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canon.encode()).hexdigest()[:16]


def _valid_id(cid) -> bool:
    return isinstance(cid, str) and len(cid) == _ID_LEN and cid[0] == "p" and cid[1:].isdigit()


def _next(c: dict) -> tuple[str, str] | None:
    """(effective date, recipe fingerprint) of a staged recipe, or None."""
    nxt = c.get("next") if isinstance(c, dict) else None
    if not isinstance(nxt, dict) or "params" not in nxt:
        return None
    return str(nxt.get("effective", "9999-12-31")), fingerprint(nxt["params"])


def _in_effect(c: dict, day: str) -> str:
    """Fingerprint of the recipe the engine trades on `day` (season.private_roster's rule for "next")."""
    nxt = _next(c)
    if nxt and nxt[0] <= day:
        return nxt[1]
    return fingerprint(c.get("params") if isinstance(c, dict) else None)


def closes(season: dict) -> str | None:
    """The entries-close date that is enforced: The League itself (mode "family"). The practice League shows the
    same date but ends the day after, so it is not enforced there."""
    if season.get("mode") != "family":
        return None
    return (season.get("rules") or {}).get("entries_close")


def change_days(season: dict) -> list[str]:
    return sorted(str(d) for d in (season.get("rules") or {}).get("change_days", []))


def switch_days(season: dict) -> list[str]:
    """The days a staged "next" recipe may take effect: the monthly change days, plus the season's first day (a
    recipe staged before entries close for the opening bell is the player's opening recipe; Dec 31: p09's Jan 4
    recipe was about to be benched as an unapproved change)."""
    first = str(season.get("start") or "")[:10]
    return sorted(set(change_days(season)) | ({first} if first else set()))


def overrides(season: dict) -> dict[str, set]:
    """{player id: {accepted recipe fingerprints}} from the season file's entries_overrides."""
    out: dict[str, set] = {}
    for o in season.get("entries_overrides") or []:
        if isinstance(o, dict) and _valid_id(o.get("id")) and isinstance(o.get("recipe"), str):
            out.setdefault(o["id"], set()).add(o["recipe"])
    return out


def lock_path(season_id: str, root: Path | None = None) -> Path:
    return (root or store.root()) / "seasons" / season_id / LOCK_FILE


def read_lock(season_id: str, root: Path | None = None) -> dict | None:
    p = lock_path(season_id, root)
    try:
        lock = json.loads(p.read_text()) if p.exists() else None
    except (OSError, ValueError):
        return None
    return lock if isinstance(lock, dict) and isinstance(lock.get("players"), dict) else None


def _pending(c: dict, day: str, days: list[str]) -> tuple[tuple[str, str] | None, str | None]:
    """(staged change to record, problem) for a player's "next" that has not reached its date yet."""
    nxt = _next(c)
    if nxt is None or nxt[0] <= day:   # already in effect: judged as the recipe in effect
        return None, None
    if nxt[0] not in days:
        when = ", ".join(days) or "none set"
        return None, (f'has a new recipe in "next" for {nxt[0]}, which is not a change day ({when}), '
                      "so it changed its recipe outside the monthly change window")
    return nxt, None


def evaluate(season: dict, comps: dict, lock: dict | None, day: str) -> tuple[dict[str, str], dict | None, list[str]]:
    """(refused {id: why}, the record as it should be after `day`, notes). Pure: reads and writes nothing.

    `comps` is the roster's "competitors" as written (before "next" is applied). Before entries close
    nothing is refused and there is no record. Reasons and notes name players by id only."""
    close = closes(season)
    if not close or day <= close:
        return {}, lock, []
    days = switch_days(season)
    accepted = overrides(season)
    comps = {k: v for k, v in (comps or {}).items() if _valid_id(k) and isinstance(v, dict)}
    notes: list[str] = []
    refused: dict[str, str] = {}
    if lock is None:
        # First look after entries close: everyone in the roster now is in.
        players = {cid: {"now": _in_effect(c, day), "next": None} for cid, c in sorted(comps.items())}
        for cid, c in comps.items():
            nxt, _ = _pending(c, day, days)
            players[cid]["next"] = list(nxt) if nxt else None
        new = {"closed": close, "made": day, "players": players}
        notes.append(f"entries closed {close}: {len(players)} player(s) recorded as in")
        lock = new
    new = copy.deepcopy(lock)
    players = new.setdefault("players", {})
    for cid, rec in players.items():   # a staged change whose day has come becomes the recorded recipe
        nxt = rec.get("next")
        if nxt and nxt[0] <= day:
            rec["now"], rec["next"] = nxt[1], None
    for cid in sorted(comps):
        c = comps[cid]
        now = _in_effect(c, day)
        rec = players.get(cid)
        ok_by_owner = now in accepted.get(cid, set())
        if rec is None:
            if not ok_by_owner:
                refused[cid] = f"joined after entries closed ({close})"
                continue
            notes.append(f"{cid}: joined after entries closed, accepted by the owner (entries_overrides)")
            rec = players[cid] = {"now": now, "next": None}
        if now != rec["now"]:
            nxt = _next(c)
            if nxt and nxt[0] == day and day in days and nxt[1] == now:
                rec["now"], rec["next"] = now, None   # staged for today, the change day itself: still in the window
            elif ok_by_owner:
                notes.append(f"{cid}: recipe changed outside the change window, accepted by the owner (entries_overrides)")
                rec["now"] = now
            else:
                refused[cid] = ("changed its recipe outside the monthly change window (a new recipe goes in "
                                f'"next" for a change day: {", ".join(days) or "none set"})')
                continue
        nxt, why = _pending(c, day, days)
        if why:
            refused[cid] = why
            continue
        rec["next"] = list(nxt) if nxt else None
    return refused, new, notes


def raw_roster(season: dict) -> dict | None:
    """The roster's competitors as written (config/league_roster.json; season.roster_source), or None if it is
    empty or unreadable."""
    from .season import roster_source
    raw, _ = roster_source(season)
    if not raw:
        return None
    try:
        doc = json.loads(raw)
    except ValueError:
        return None
    comps = doc.get("competitors") if isinstance(doc, dict) else None
    return comps if isinstance(comps, dict) and comps else None


def verdicts(season: dict, comps: dict | None, day: str | None = None, root: Path | None = None) -> dict[str, str]:
    """Players refused today ({id: why}), compared with the record in the store. Read-only."""
    if not closes(season) or not comps:
        return {}
    refused, _, _ = evaluate(season, comps, read_lock(season["id"], root), day or today())
    return refused


def record(day: str | None = None, root: Path | None = None) -> list[str]:
    """Called by the tick: write or update each season's entries record in the store (The League, after entries
    close, until it ends). Returns notes (by id) for the run log. An unset or unreadable roster records nothing."""
    day = day or today()
    notes: list[str] = []
    for f in sorted(SEASON_DIR.glob("*.json")):
        s = json.loads(f.read_text())
        close = closes(s)
        if not close or day <= close or day > datetime.fromisoformat(s["end"]).date().isoformat():
            continue
        comps = raw_roster(s)
        if comps is None:
            continue
        lock = read_lock(s["id"], root)
        _, new, n = evaluate(s, comps, lock, day)
        notes += [f"{s.get('name', s['id'])}: {x}" for x in n]
        if new is not None and new != lock:
            p = lock_path(s["id"], root)
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(new, sort_keys=True, separators=(",", ":")))
            tmp.replace(p)
    return notes


def override_line(cid: str, comps: dict, day: str | None = None) -> str:
    """The entries_overrides entry that would accept this player as it is in the roster today."""
    return json.dumps({"id": cid, "recipe": _in_effect(comps[cid], day or today())})
