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


def _step_script(wf: str, name: str) -> str:
    """The `run: |` block of the named step (plain text parsing, no YAML dependency)."""
    lines = (WF / wf).read_text().splitlines()
    i = next(n for n, x in enumerate(lines) if x.strip() == f"- name: {name}")
    j = next(n for n in range(i, len(lines)) if lines[n].strip() == "run: |")
    body, indent = [], None
    for x in lines[j + 1:]:
        if x.strip() and indent is None:
            indent = len(x) - len(x.lstrip())
        if x.strip() and len(x) - len(x.lstrip()) < indent:
            break
        body.append(x[indent:] if x.strip() else "")
    return "\n".join(body) + "\n"


def test_nightly_carries_on_when_sec_fetch_fails(tmp_path):
    """If SEC is down, the nightly warns and goes on to the backtest, odds and price commit instead of failing
    on the upload of a file that was never made."""
    import os
    import shutil
    import subprocess
    bash = shutil.which("bash")
    script = _step_script("nightly.yml", "Whale bot data, plus the last few days of SEC insider filings")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "bin").mkdir()
    (tmp_path / "data" / "insiders").mkdir(parents=True)
    (tmp_path / "data" / "insiders" / "purchases.csv.gz").write_bytes(b"")
    for f in ("scripts/get_insider_data.sh", "scripts/get_kalshi_data.sh"):
        (tmp_path / f).write_text("#!/bin/sh\nexit 0\n")
    (tmp_path / "bin" / "python").write_text("#!/bin/sh\necho SEC down >&2\nexit 1\n")       # the fetch fails
    (tmp_path / "bin" / "gh").write_text('#!/bin/sh\nfor a; do case "$a" in out/*) [ -f "$a" ] || exit 1;; esac; done\n')
    for f in [*(tmp_path / "scripts").iterdir(), *(tmp_path / "bin").iterdir()]:
        f.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "SEC_CONTACT": "test", "GITHUB_REPOSITORY": "o/r"}
    r = subprocess.run([bash, "-e", "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "::warning::" in r.stdout
