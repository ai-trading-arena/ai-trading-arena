"""What the whole tick shares with code deep below it: one time budget, and warnings raised where the tick's
report isn't at hand (architecture review S3, Dec 23).

The tick job is killed at its workflow timeout (10 minutes, tick.yml, with room for one rollback update), and a killed job saves nothing. So the tick
starts one deadline (`start`), and every outside call that can be slow asks how much is left (`left`) before it
starts: the Kalshi scan and its fallback, rival scoreboards, quote and option-chain requests. Optional steps are
skipped with a warning when the budget runs low, so the bots' trades are still saved.

Outside a tick (tests, `python -m arena.site`, the family card) there is no deadline and `left()` is unlimited.
"""
from __future__ import annotations

import time

TICK_BUDGET_S = 240   # 4 minutes of engine time, well inside the job's 10 (checkout and installs take about 1; a rollback needs a second update)

_end: float | None = None
_warnings: list[str] = []


def start(seconds: float = TICK_BUDGET_S) -> None:
    """Start this tick's clock and clear warnings left from an earlier tick in the same process."""
    global _end
    _end = time.monotonic() + seconds
    _warnings.clear()


def stop() -> None:
    global _end
    _end = None


def left() -> float:
    """Seconds left in this tick's budget (infinite outside a tick)."""
    return float("inf") if _end is None else _end - time.monotonic()


def cap(seconds: float, reserve: float = 0.0) -> float:
    """`seconds`, or less if the tick has less than that left after keeping `reserve` for the rest; never below 0."""
    return max(0.0, min(seconds, left() - reserve))


def warn(msg: str) -> None:
    if msg not in _warnings:
        _warnings.append(msg)


def drain() -> list[str]:
    """Warnings raised since the last drain, in order; clears them."""
    out = list(_warnings)
    _warnings.clear()
    return out


def peek() -> list[str]:
    return list(_warnings)
