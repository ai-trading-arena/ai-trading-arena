"""Seasons (contests) and competitors.

A season is a JSON file in config/seasons/: dates, starting cash, rules and
competitors. Adding a family member's agent or a new contest is a new file,
not new code.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from . import config

SEASON_DIR = config.CONFIG_DIR / "seasons"


def load(season_id: str) -> dict:
    s = json.loads((SEASON_DIR / f"{season_id}.json").read_text())
    s["start_dt"] = datetime.fromisoformat(s["start"])
    s["end_dt"] = datetime.fromisoformat(s["end"])
    return s


def all_seasons() -> list[dict]:
    return sorted((load(p.stem) for p in SEASON_DIR.glob("*.json")), key=lambda s: s["start_dt"])


def active(now: datetime, grace: timedelta = timedelta(hours=2)) -> list[dict]:
    """Seasons running now (plus a short grace after the end to record the final close)."""
    return [s for s in all_seasons() if s["start_dt"] <= now <= s["end_dt"] + grace]


def competitors(season: dict) -> dict:
    return season["competitors"]


def strategy_params(comp: dict) -> dict:
    return config.strategies()[comp["strategy"]]
