"""Season freeze: the money rules can't change quietly during a live season (architecture review, Dec 21).

Fees, margin and tax settings are read fresh from config/arena.json on every tick, and season rules from
config/seasons/*.json, so one edit mid-season would rewrite the whole season's numbers. This module records
an approved fingerprint (a hash of the canonical JSON) of those settings in config/frozen.json, and
tests/test_season_freeze.py fails when a live (or about-to-start) season's fingerprint no longer matches.

Owner-approved change, or a new season:
    python -m arena.freeze --approve "reason"              # every season
    python -m arena.freeze --approve "reason" season-2     # just these seasons
Check without writing:
    python -m arena.freeze
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date, datetime, timedelta

from . import calendar as cal, config

SEASON_KEYS = ("rules", "starting_cash", "scoring", "start", "end")
UPCOMING = timedelta(days=7)   # a season is enforced from a week before its opening bell
MESSAGE = ("Season rules changed during a live season; if the owner approved this, "
           "run python -m arena.freeze --approve 'reason'")


def _frozen_path():
    return config.CONFIG_DIR / "frozen.json"


def _strip_docs(x):
    """Drop purely descriptive keys ("_doc", "_note" and the like) at any depth."""
    if isinstance(x, dict):
        return {k: _strip_docs(v) for k, v in x.items() if not k.startswith("_")}
    if isinstance(x, list):
        return [_strip_docs(v) for v in x]
    return x


def fingerprint(obj) -> str:
    """Stable hash of the canonical JSON (sorted keys, no whitespace)."""
    canon = json.dumps(_strip_docs(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canon.encode()).hexdigest()


def raw_arena() -> dict:
    """config/arena.json as stored (not config.arena(), which a TAX_PROFILE secret could overlay)."""
    return json.loads((config.CONFIG_DIR / "arena.json").read_text())


def raw_seasons() -> dict[str, dict]:
    """Season files as stored (no private roster merged in: competitors are not part of the freeze)."""
    return {p.stem: json.loads(p.read_text()) for p in sorted((config.CONFIG_DIR / "seasons").glob("*.json"))}


def season_part(season: dict) -> dict:
    return {k: season.get(k) for k in SEASON_KEYS}


def current() -> dict[str, dict]:
    """Fingerprints of the settings as they are now, per season."""
    arena = fingerprint(raw_arena())
    return {sid: {"arena": arena, "season": fingerprint(season_part(s))} for sid, s in raw_seasons().items()}


def load_frozen() -> dict:
    path = _frozen_path()
    return json.loads(path.read_text()) if path.exists() else {"seasons": {}}


def enforced(season: dict, today: date) -> bool:
    """Live, or opening within a week, on `today` (dates in the season's own time zone)."""
    start = datetime.fromisoformat(season["start"]).date()
    end = datetime.fromisoformat(season["end"]).date()
    return start - UPCOMING <= today <= end


def _today() -> date:
    """New York's date (Dec 28: the container's UTC date rolls over at 7 PM ET), like arena.tuning and the CHANGELOG."""
    return datetime.now(cal.ET).date()


def problems(today: date | None = None) -> list[str]:
    """Plain-words problems for every enforced season (empty list: all frozen settings match)."""
    today = today or _today()
    frozen = load_frozen().get("seasons", {})
    now = current()
    out = []
    for sid, s in raw_seasons().items():
        if not enforced(s, today):
            continue
        rec = frozen.get(sid)
        if not rec:
            out.append(f"{sid}: no approved fingerprint in config/frozen.json. {MESSAGE}")
            continue
        changed = [label for key, label in (("arena", "config/arena.json (fees, margin, tax)"),
                                            ("season", f"config/seasons/{sid}.json (rules, cash, scoring, dates)"))
                   if rec.get(key) != now[sid][key]]
        if changed:
            out.append(f"{sid}: {' and '.join(changed)} changed since {rec.get('approved', '?')}. {MESSAGE}")
    return out


def approve(reason: str, only: list[str] | None = None, today: date | None = None) -> dict:
    """Record today's fingerprints as approved, with the date and the reason."""
    if not reason.strip():
        raise ValueError("give a reason, e.g. --approve 'season start'")
    data = load_frozen()
    data["_doc"] = ("Approved fingerprints of the money rules (config/arena.json minus _doc keys; each season's "
                    "rules, starting_cash, scoring, start, end). Written by python -m arena.freeze --approve; "
                    "checked by tests/test_season_freeze.py. Never edit by hand.")
    seasons = data.setdefault("seasons", {})
    now = current()
    unknown = [s for s in (only or []) if s not in now]
    if unknown:
        raise ValueError(f"no such season: {', '.join(unknown)}")
    stamp = (today or _today()).isoformat()
    for sid in only or sorted(now):
        seasons[sid] = {**now[sid], "approved": stamp, "reason": reason.strip()}
    data = {"_doc": data.pop("_doc"), **{k: v for k, v in data.items() if k != "seasons"},
            "seasons": dict(sorted(seasons.items()))}
    _frozen_path().write_text(json.dumps(data, indent=2) + "\n")
    return data


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--approve":
        if len(argv) < 2:
            print("usage: python -m arena.freeze --approve 'reason' [season ...]")
            return 2
        data = approve(argv[1], argv[2:] or None)
        for sid in argv[2:] or sorted(data["seasons"]):
            print(f"frozen {sid} ({data['seasons'][sid]['approved']}): {data['seasons'][sid]['reason']}")
        return 0
    bad = problems()
    for line in bad:
        print(line)
    if not bad:
        print("all live and upcoming seasons match their approved settings")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
