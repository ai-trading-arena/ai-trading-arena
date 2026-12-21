"""Supply-chain guard: every GitHub Action is pinned to a full commit SHA (a tag can be moved; a SHA can't)."""
import re
from pathlib import Path

WF = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def test_every_action_is_pinned_to_a_commit():
    bad = []
    for f in sorted(WF.glob("*.yml")):
        for n, line in enumerate(f.read_text().splitlines(), 1):
            m = re.search(r"uses:\s*([^\s#]+)", line)
            if m and not m.group(1).startswith("./") and not re.search(r"@[0-9a-f]{40}$", m.group(1)):
                bad.append(f"{f.name}:{n}: {m.group(1)}")
    assert not bad, "Pin these to a full commit SHA (with a # vX.Y.Z comment):\n" + "\n".join(bad)


def test_no_pull_request_target():
    for f in WF.glob("*.yml"):
        assert "pull_request_target" not in f.read_text(), f.name
