"""Configuration loading."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
HISTORY_DIR = DATA_DIR / "history"


def _load(name: str) -> dict:
    return json.loads((CONFIG_DIR / name).read_text())


_DOCS: dict = {}


def doc(name: str) -> dict:
    """A config JSON object (e.g. "rivals.json"), read once and again only when the file changes (its path or
    modification time), so a site build reads it once instead of once per bot. {} when missing or not an object."""
    p = CONFIG_DIR / name
    try:
        key = (str(p), p.stat().st_mtime_ns)
    except OSError:
        return {}
    if _DOCS.get(name, (None,))[0] != key:
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            d = {}
        _DOCS[name] = (key, d if isinstance(d, dict) else {})
    return _DOCS[name][1]


@lru_cache(maxsize=None)
def arena() -> dict:
    cfg = _load("arena.json")
    override = os.environ.get("TAX_PROFILE")
    if override:
        cfg["tax"].update(json.loads(override))
    return cfg


@lru_cache(maxsize=None)
def universe() -> dict:
    return _load("universe.json")["symbols"]


def strategies() -> dict:
    return _load("strategies.json")


def sym_info(sym: str) -> dict:
    if " " in sym:
        return {"class": "option", "leverage": 1}
    return universe().get(sym, {"class": "stock", "leverage": 1})
