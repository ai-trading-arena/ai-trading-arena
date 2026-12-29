"""Fair play with the rival arenas (owner's proposed rule, Dec 29): no bot may use another arena's holdings or trades.
Rival scoreboards are fetched only for the website and the cup score (arena/rivals.py, arena/site.py, arena/cup.py);
nothing that decides a trade may read them. Claude's nightly pick is held to the same rule in its skill."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECIDES = ["strategies.py", "step.py", "broker.py", "options.py", "predict.py", "claude_pick.py", "backtest.py",
           "predict_backtest.py", "kalshi.py", "data.py", "taxes.py"]


def _code(text: str) -> str:
    """Source without comments and docstrings' prose lines (mentions in comments are fine)."""
    return "\n".join(l.split("#", 1)[0] for l in text.splitlines())


def test_trading_code_never_reads_rival_data():
    for name in DECIDES:
        src = _code((ROOT / "arena" / name).read_text())
        assert not re.search(r"\brivals\b|rivals\.json|rivals_history", src), name


def test_the_live_tick_uses_rivals_only_after_trading():
    src = _code((ROOT / "arena" / "live.py").read_text())
    assert not re.search(r"\brivals\.", src) and "import rivals" not in src and "rivals.json" not in src


def test_claude_pick_skill_states_the_rule():
    skill = (ROOT / ".claude" / "skills" / "arena-pick" / "SKILL.md").read_text()
    assert "never use a rival arena's holdings or trades" in skill
