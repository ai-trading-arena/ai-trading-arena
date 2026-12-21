"""Persistent storage for live seasons.

Lives in a separate checkout of the repo's `data` branch (STORE_DIR, default
./store) so frequent writes never clutter the code history:
  seasons/<season>/state/<competitor>.json        current account
  seasons/<season>/ledger/<competitor>/trades.jsonl
  seasons/<season>/ledger/<competitor>/equity.jsonl
  site/                                            JSON the dashboard reads
  runs/<YYYY-MM>.jsonl                             one line per tick (health log, read by arena.health)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import config


def root() -> Path:
    return Path(os.environ.get("STORE_DIR", config.ROOT / "store"))


def season_dir(season_id: str) -> Path:
    return root() / "seasons" / season_id


def load_state(season_id: str, comp: str) -> dict | None:
    p = season_dir(season_id) / "state" / f"{comp}.json"
    return json.loads(p.read_text()) if p.exists() else None


def save_state(season_id: str, comp: str, state: dict) -> None:
    p = season_dir(season_id) / "state" / f"{comp}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, separators=(",", ":")))
    tmp.replace(p)


def append(season_id: str, comp: str, kind: str, rows: list[dict]) -> None:
    if not rows:
        return
    p = season_dir(season_id) / "ledger" / comp / f"{kind}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        for r in rows:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")


def read_jsonl(season_id: str, comp: str, kind: str) -> list[dict]:
    p = season_dir(season_id) / "ledger" / comp / f"{kind}.jsonl"
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def write_site(name: str, obj) -> None:
    p = root() / "site" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, separators=(",", ":")))


def log_run(row: dict) -> None:
    """Append one line to this month's run log (runs/YYYY-MM.jsonl): the structured health record of a tick."""
    p = root() / "runs" / f"{row['t'][:7]}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        f.write(json.dumps(row, separators=(",", ":")) + "\n")


def read_runs(months: list[str]) -> list[dict]:
    out = []
    for m in months:
        p = root() / "runs" / f"{m}.jsonl"
        if p.exists():
            out += [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    return out
