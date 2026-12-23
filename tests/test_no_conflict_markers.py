"""No leftover merge-conflict markers in tracked files (a merge on Dec 22 left one in research/BACKLOG.md)."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARK = re.compile(r"^(<{7} |>{7} |={7}$)", re.M)


def test_no_conflict_markers():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    bad = []
    for f in files:
        p = ROOT / f
        if p.suffix not in {".py", ".js", ".json", ".md", ".yml", ".yaml", ".html", ".css", ".sh", ".txt"} or not p.is_file():
            continue
        if MARK.search(p.read_text(errors="ignore")):
            bad.append(f)
    assert not bad, f"merge-conflict markers left in: {bad}"
