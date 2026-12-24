"""What the whole tick shares with code deep below it: one time budget, and warnings raised where the tick's
report isn't at hand (architecture review S3, Dec 23).

The tick job is killed at its workflow timeout (10 minutes, tick.yml, with room for one rollback update), and a killed job saves nothing. So the tick
starts one deadline (`start`), and every outside call that can be slow asks how much is left (`left`) before it
starts: the Kalshi scan and its fallback, rival scoreboards, quote and option-chain requests. Optional steps are
skipped with a warning when the budget runs low, so the bots' trades are still saved.

Outside a tick (tests, `python -m arena.site`, the family card) there is no deadline and `left()` is unlimited.

It also keeps the tick's per-phase timings (performance scan P1, Dec 24): `timed("quotes")` around a phase adds
its seconds, `count("kalshi_sweep_pages")` counts things like pages fetched, and the run log line
(store/runs/*.jsonl) carries both as "phases" and "counts", so a slow tick shows which outside call was slow.

And it lends the tick's price panel to the site build (performance scan P7, Dec 24): `using_panel(panel)` around
the build lets the bots' Insights read closes from the panel the tick already loaded instead of the history CSVs.
"""
from __future__ import annotations

import time
from contextlib import contextmanager

TICK_BUDGET_S = 240   # 4 minutes of engine time, well inside the job's 10 (checkout and installs take about 1; a rollback needs a second update)

_end: float | None = None
_warnings: list[str] = []
_phases: dict[str, float] = {}
_counts: dict[str, int] = {}
_panel = None


def start(seconds: float = TICK_BUDGET_S) -> None:
    """Start this tick's clock and clear warnings and timings left from an earlier tick in the same process."""
    global _end
    _end = time.monotonic() + seconds
    _warnings.clear()
    _phases.clear()
    _counts.clear()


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


@contextmanager
def timed(phase: str):
    """Add the seconds spent inside the block to `phase` (a phase run twice in a tick adds up). Exceptions pass."""
    t0 = time.perf_counter()
    try:
        yield
    finally:
        _phases[phase] = _phases.get(phase, 0.0) + time.perf_counter() - t0


def add(phase: str, seconds: float) -> None:
    """Add `seconds` to `phase`, for a phase whose start and end aren't in one block."""
    _phases[phase] = _phases.get(phase, 0.0) + max(0.0, seconds)


def count(name: str, n: int = 1) -> None:
    _counts[name] = _counts.get(name, 0) + n


def phases() -> dict[str, float]:
    """This tick's phase timings so far, in seconds rounded to 0.01, by name."""
    return {k: round(v, 2) for k, v in sorted(_phases.items())}


def counts() -> dict[str, int]:
    return dict(sorted(_counts.items()))


@contextmanager
def using_panel(panel):
    """Inside the block, `panel()` is this price panel (load_panel's default symbols, from config.HISTORY_DIR);
    the one before comes back afterwards, even on an error."""
    global _panel
    before, _panel = _panel, panel
    try:
        yield
    finally:
        _panel = before


def panel():
    """The tick's price panel while the site is built inside `using_panel`, else None (read the CSVs then)."""
    return _panel
