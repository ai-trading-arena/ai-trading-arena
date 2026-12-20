"""Private-words guard: block anything public that contains a real name, school or town.

The list lives only in the PRIVATE_WORDS GitHub secret (one word or phrase per
line, or comma separated), so nobody reading the repo, Claude included, ever sees it.
Workflows run this before publishing the dashboard, saving ledgers or committing:

    python -m arena.privacy <file-or-folder> ...     # "-" reads stdin (e.g. a commit message)

Exit code 1 if any private word is found. Output names only the file and line,
never the word itself, because Action logs are public.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "__pycache__", "history"}  # data/history is market prices only
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".gz", ".zip", ".pdf", ".woff", ".woff2",
                 # Program code: names never belong there, and common names ("Max") would match code words.
                 ".py", ".js", ".css", ".yml", ".yaml", ".toml", ".txt", ".lock"}


def words(raw: str | None = None) -> list[str]:
    raw = os.environ.get("PRIVATE_WORDS", "") if raw is None else raw
    out = {w.strip() for w in re.split(r"[\n,;]+", raw)}
    return sorted((w for w in out if len(w) >= 2), key=len, reverse=True)


def pattern(ws: list[str]) -> re.Pattern | None:
    if not ws:
        return None
    # Whole words only, any case; spaces inside a phrase match any run of spaces, dots, dashes or underscores.
    alts = [r"[\s._-]+".join(re.escape(p) for p in w.split()) for w in ws]
    return re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(alts) + r")(?![A-Za-z0-9_])", re.IGNORECASE)


def scan_text(text: str, pat: re.Pattern) -> list[int]:
    return [i for i, line in enumerate(text.splitlines(), 1) if pat.search(line)]


def _files(root: Path):
    if root.is_file():
        yield root
        return
    for p in root.rglob("*"):
        if p.is_file() and not (set(p.relative_to(root).parts[:-1]) & SKIP_DIRS) and p.suffix.lower() not in SKIP_SUFFIXES:
            yield p


def scan(paths: list[str], pat: re.Pattern) -> list[str]:
    hits = []
    for arg in paths:
        if arg == "-":
            hits += [f"<stdin>:{n}" for n in scan_text(sys.stdin.read(), pat)]
            continue
        for f in _files(Path(arg)):
            try:
                text = f.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            hits += [f"{f}:{n}" for n in scan_text(text, pat)]
    return hits


def main(argv: list[str]) -> int:
    pat = pattern(words())
    if pat is None:
        print("private-words guard: PRIVATE_WORDS secret not set, nothing checked")
        return 0
    hits = scan(argv or ["."], pat)
    for h in hits:
        print(f"BLOCKED: {h} contains a word from your private list")
    if hits:
        print("Nothing was published. Change the nickname or text on those lines, then run again.")
        return 1
    print("private-words guard: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
