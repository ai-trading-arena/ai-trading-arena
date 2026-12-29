"""scripts/ship.sh (backlog, Dec 29): one all-or-nothing gate before every push."""
import subprocess
from pathlib import Path

SHIP = Path(__file__).resolve().parents[1] / "scripts" / "ship.sh"


def test_ship_script_parses_and_runs_every_gate_before_the_push():
    assert subprocess.run(["bash", "-n", str(SHIP)]).returncode == 0
    text = SHIP.read_text()
    assert "set -euo pipefail" in text
    order = ["pytest -q -n auto", "scripts/ui_smoke.py", "scripts/security_check.sh", "arena.freeze",
             "arena.roster_check", "git rebase", "git push"]
    pos = [text.index(x) for x in order]
    assert pos == sorted(pos), "every check must come before the push"
