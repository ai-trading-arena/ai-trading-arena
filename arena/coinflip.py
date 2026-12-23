"""Coin-flip odds for the Learn card "Why Moonshot bets more when it's far behind" (P-20261222-3).

The question: start with $10, need $100, and each flip wins your stake with chance p (else you lose it).
Timid play bets $1 a flip; bold play bets everything it can, but never more than it still needs. These are exact
answers (a closed form for timid play, a converged solve over every dollar amount for bold play), not a simulation.
Only for the lesson: nothing here touches trading.
"""
from __future__ import annotations


def timid_odds(p: float, start: int = 10, goal: int = 100) -> float:
    """Chance of reaching `goal` before $0 betting $1 a flip (the gambler's ruin formula)."""
    if abs(p - 0.5) < 1e-12:
        return start / goal
    r = (1 - p) / p
    return (1 - r ** start) / (1 - r ** goal)


def odds(p: float, stake, start: int = 10, goal: int = 100, tol: float = 1e-14, max_rounds: int = 100_000) -> float:
    """Chance of reaching `goal` before $0 when `stake(x)` dollars are bet with x dollars in hand, solved for every
    whole-dollar amount at once until the answers stop changing."""
    v = [0.0] * (goal + 1)
    v[goal] = 1.0
    for _ in range(max_rounds):
        moved = 0.0
        for x in range(1, goal):
            s = stake(x)
            n = p * v[min(goal, x + s)] + (1 - p) * v[max(0, x - s)]
            moved = max(moved, abs(n - v[x]))
            v[x] = n
        if moved < tol:
            break
    return v[start]


def bold_odds(p: float, start: int = 10, goal: int = 100) -> float:
    """Bold play: bet everything, or just what is still needed if that is less."""
    return odds(p, lambda x: min(x, goal - x), start, goal)


def fair_flips(start: int = 10, goal: int = 100) -> int:
    """Average number of $1 flips on a fair coin before the game ends either way: start x (goal - start)."""
    return start * (goal - start)


def lesson(p: float = 0.48, start: int = 10, goal: int = 100) -> dict:
    """The numbers the Learn card shows (summary.json, a few bytes)."""
    return {"p": p, "start": start, "goal": goal, "timid": round(timid_odds(p, start, goal), 6),
            "bold": round(bold_odds(p, start, goal), 4), "fair": round(start / goal, 4), "fair_flips": fair_flips(start, goal)}
