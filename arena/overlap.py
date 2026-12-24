"""Keep the bots distinct: how much do any two bots' current portfolios overlap?

    STORE_DIR=../store python -m arena.overlap [season]

Overlap = sum over symbols of the smaller of the two weights (0 = nothing in common, 1 = identical),
ignoring cash-like holdings (BIL). The analyst runs this weekly; any pair above 0.5 among Claude-owned
bots means one of them is drifting out of its charter (config/charters.json) and must be pulled back.
"""
from __future__ import annotations

import itertools
import sys

from . import season as seasons, store

CASH_LIKE = {"BIL"}


def _same_side(x: float, y: float) -> float:
    """The shared part of two weights: both long, or both short (a League recipe's negative weight), else 0."""
    if x > 0 and y > 0:
        return min(x, y)
    if x < 0 and y < 0:
        return min(-x, -y)
    return 0.0


def overlap(a: dict, b: dict) -> float:
    return sum(_same_side(a.get(s, 0), b.get(s, 0)) for s in set(a) | set(b) if s not in CASH_LIKE and not s.startswith("_"))


def pairs(season_id: str, limit: float = 0.5) -> list[tuple[str, str, float]]:
    s = seasons.load(season_id)
    t = {}
    for cid, comp in seasons.competitors(s).items():
        if comp.get("owner") != "claude":
            continue
        st = store.load_state(season_id, cid) or {}
        t[cid] = st.get("last_targets") or {}
    return [(a, b, round(overlap(t[a], t[b]), 2)) for a, b in itertools.combinations(sorted(t), 2) if overlap(t[a], t[b]) > limit]


if __name__ == "__main__":
    sid = sys.argv[1] if len(sys.argv) > 1 else "season-1"
    hits = pairs(sid)
    print("\n".join(f"TOO SIMILAR: {a} and {b} overlap {o:.0%}" for a, b, o in hits) or "All bots distinct (no pair above 50% overlap).")
