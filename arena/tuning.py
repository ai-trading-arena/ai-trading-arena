"""The weekly 25% rule for bot settings, checked against a snapshot (CLAUDE.md "Cadence").

`config/strategies_week.json` holds every bot's numeric settings as they stood at the start of the current
tuning week. A test (tests/test_tuning.py) fails when a setting in `config/strategies.json` has moved further
than the rule allows from that snapshot, unless the bot is listed under "structural" with a date and the exact
text of its `reports/CHANGELOG.md` line.

    python -m arena.tuning check                 # list every setting that moved too far (exit 1 if any)
    python -m arena.tuning structural <bot> '<changelog text>'
                                                 # record a backtested structural change for this week
    python -m arena.tuning snapshot              # start the next week: run on Friday AFTER the tuning commit

How far a setting may move in one week, from its snapshot value `old`:
  * at most 25% of |old| (relative), and
  * at least a small absolute step, so settings at or near 0 and small whole numbers can move at all:
    1 for whole-number settings written without a decimal point (top_n 1 -> 2, min_insiders 3 -> 4), 0.01 for
    others (a 0.00 setting may go
    to 0.01, not to 0.10).
A numeric setting that appears or disappears, a bot that is added or removed, or a move past those limits
counts as a structural change: allowed only with a "structural" entry for that bot.
Booleans, text and symbol lists are not numeric settings and are not checked here.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime

from . import calendar as cal, config

SNAPSHOT = config.CONFIG_DIR / "strategies_week.json"
CHANGELOG = config.ROOT / "reports" / "CHANGELOG.md"
MAX_REL = 0.25
MIN_STEP_INT = 1
MIN_STEP = 0.01


def numeric_settings(params: dict, prefix: str = "") -> dict:
    """Flatten a bot's settings to {"name": number}; nested dicts as "options.otm", number lists as "mom_weights[1]"."""
    out = {}
    for k, v in params.items():
        if k.startswith("_"):
            continue
        name = f"{prefix}{k}"
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            out[name] = v
        elif isinstance(v, dict):
            out.update(numeric_settings(v, name + "."))
        elif isinstance(v, list) and v and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
            out.update({f"{name}[{i}]": x for i, x in enumerate(v)})
    return out


def bots(strategies: dict) -> dict:
    return {k: numeric_settings(v) for k, v in strategies.items() if not k.startswith("_") and isinstance(v, dict)}


def allowed_move(old: float, new: float) -> float:
    whole = isinstance(old, int) and isinstance(new, int)   # JSON 2.0 stays a float, so max_gross is not whole
    return max(MAX_REL * abs(old), MIN_STEP_INT if whole else MIN_STEP)


def violations(strategies: dict, snap: dict) -> list[str]:
    """Every setting that moved more than the weekly rule allows, skipping bots with a structural entry."""
    structural = {e["bot"] for e in snap.get("structural", [])}
    now, then = bots(strategies), snap["settings"]
    out = []
    for bot in sorted(set(now) | set(then)):
        if bot in structural:
            continue
        if bot not in then or bot not in now:
            out.append(f"{bot}: bot {'added' if bot not in then else 'removed'} (structural change)")
            continue
        a, b = then[bot], now[bot]
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{bot}.{k}: setting {'added' if k not in a else 'removed'} (structural change)")
            elif abs(b[k] - a[k]) > allowed_move(a[k], b[k]) + 1e-12:
                out.append(f"{bot}.{k}: {a[k]} -> {b[k]} moves more than 25% in a week")
    return out


def structural_problems(snap: dict, changelog: str) -> list[str]:
    """Each structural entry needs a bot, a date and the text of a CHANGELOG line dated that day."""
    lines = changelog.splitlines()
    out = []
    for e in snap.get("structural", []):
        if not all(e.get(k) for k in ("bot", "date", "changelog")):
            out.append(f"structural entry {e} needs bot, date and changelog")
            continue
        if not any(ln.startswith(f"- {e['date']}:") and e["changelog"] in ln for ln in lines):
            out.append(f"structural entry for {e['bot']}: no CHANGELOG line dated {e['date']} contains its text")
    return out


def load_snapshot() -> dict:
    return json.loads(SNAPSHOT.read_text())


def _today() -> str:
    """New York's date, like every CHANGELOG line (Dec 28: the container's UTC date rolls over at 7 PM ET)."""
    return datetime.now(cal.ET).date().isoformat()


def snapshot(today: str | None = None) -> dict:
    snap = {"_doc": "Bot settings at the start of this tuning week, written by `python -m arena.tuning snapshot` "
                    "on Friday after the tuning commit. tests/test_tuning.py fails if a numeric setting in "
                    "strategies.json moves more than 25% from here (see arena/tuning.py), unless the bot is "
                    "listed in structural with a date and its CHANGELOG line.",
            "taken": today or _today(),
            "structural": [],
            "settings": bots(config.strategies())}
    SNAPSHOT.write_text(json.dumps(snap, indent=2) + "\n")
    return snap


def add_structural(bot: str, text: str, today: str | None = None) -> dict:
    snap = load_snapshot()
    snap["structural"].append({"bot": bot, "date": today or _today(), "changelog": text})
    SNAPSHOT.write_text(json.dumps(snap, indent=2) + "\n")
    return snap


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "check"
    if cmd == "snapshot":
        snap = snapshot()
        print(f"snapshot taken {snap['taken']} for {len(snap['settings'])} bots")
        return 0
    if cmd == "structural" and len(argv) == 3:
        add_structural(argv[1], argv[2])
        print(f"{argv[1]}: structural change recorded for this week")
        return 0
    if cmd == "check":
        snap = load_snapshot()
        probs = violations(config.strategies(), snap) + structural_problems(snap, CHANGELOG.read_text())
        print("\n".join(probs) if probs else "all settings within 25% of this week's snapshot")
        return 1 if probs else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
