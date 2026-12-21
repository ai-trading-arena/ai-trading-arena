"""Private-words guard: block anything public that contains a real name, school or town.

The list lives only in the PRIVATE_WORDS GitHub secret (one word or phrase per
line, or comma separated), so nobody reading the repo, Claude included, ever sees it.
Workflows run this before publishing the dashboard, saving ledgers or committing:

    python -m arena.privacy <file-or-folder> ...     # "-" reads stdin (e.g. a commit message)

Exit code 1 if any private word is found. Output names only the file and line,
never the word itself, because Action logs are public.
"""
from __future__ import annotations

import html
import os
import re
import sys
import unicodedata
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", ".pytest_cache", "history"}  # data/history: prices only
# Big generated downloads (SEC insider filings, Kalshi markets) and build output: no family text, and
# insider filings name real executives who could share a name with the list.
SKIP_DIR_RUNS = [("data", "insiders"), ("data", "kalshi"), (".claude", "worktrees")]  # worktrees: local repo copies
SKIP_TOP_DIRS = {"out"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".gz", ".zip", ".pdf", ".woff", ".woff2",
                 ".ttf", ".otf", ".eot", ".mp3", ".mp4", ".wav", ".pyc", ".parquet", ".sqlite", ".db", ".lock"}
# Program code and workflows are scanned too, but there a hit must start with a capital letter, so a
# common first name on the list does not fire on an ordinary code word such as a function name.
CODE_SUFFIXES = {".py", ".js", ".mjs", ".ts", ".css", ".yml", ".yaml", ".toml", ".sh", ".cfg", ".ini"}


def words(raw: str | None = None) -> list[str]:
    raw = os.environ.get("PRIVATE_WORDS", "") if raw is None else raw
    out = {w.strip() for w in re.split(r"[\n,;]+", raw)}
    return sorted((w for w in out if len(w) >= 2), key=len, reverse=True)


def _strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text))
    return unicodedata.normalize("NFC", "".join(c for c in text if not unicodedata.combining(c)))


def fold(text: str) -> str:
    """Compare form: NFKC, accents removed ("José" -> "Jose"), case folded."""
    return _strip_accents(text).casefold()


def pattern(ws: list[str]) -> re.Pattern | None:
    if not ws:
        return None
    # Each word as written and in its folded form (no accents, case folded).
    forms = sorted({f for w in ws for f in (w, fold(w))}, key=len, reverse=True)
    # Whole words only, any case; spaces inside a phrase match any run of spaces, dots, dashes or underscores.
    alts = [r"[\s._-]+".join(re.escape(p) for p in w.split()) for w in forms]
    return re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(alts) + r")(?![A-Za-z0-9_])", re.IGNORECASE)


_JSON_PAIR = re.compile(r"\\u([dD][89abAB][0-9a-fA-F]{2})\\u([dD][c-fC-F][0-9a-fA-F]{2})")
_JSON_ONE = re.compile(r"\\u([0-9a-fA-F]{4})")
_JSON_SIMPLE = {"n": " ", "r": " ", "t": " ", "b": " ", "f": " ", "/": "/", '"': '"', "\\": "\\"}
_JSON_ESC = re.compile(r'\\([nrtbf/"\\])')


def _json_unescape(line: str) -> str:
    """Undo JSON string escapes (\\u00e9, surrogate pairs, \\n ...) so escaped names are seen as text."""
    line = _JSON_PAIR.sub(lambda m: chr(0x10000 + ((int(m[1], 16) - 0xD800) << 10) + (int(m[2], 16) - 0xDC00)), line)
    line = _JSON_ONE.sub(lambda m: chr(int(m[1], 16)), line)
    return _JSON_ESC.sub(lambda m: _JSON_SIMPLE[m[1]], line)


def views(line: str, keep_case: bool = False) -> set[str]:
    """The line as written and decoded (JSON escapes, then HTML entities), each also normalized
    (NFKC, accents removed and, unless keep_case, case folded)."""
    out = {line}
    decoded = _json_unescape(line) if "\\" in line else line
    if "&" in decoded:
        decoded = html.unescape(decoded)
    out.add(decoded)
    norm = _strip_accents if keep_case else fold
    return out | {norm(v) for v in out}


def scan_text(text: str, pat: re.Pattern, code: bool = False) -> list[int]:
    """Line numbers that hold a private word. In code, a hit must start with a capital letter."""
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        if code:
            found = any(m.group(0)[:1].isupper() for v in views(line, keep_case=True) for m in pat.finditer(v))
        else:
            found = any(pat.search(v) for v in views(line))
        if found:
            hits.append(i)
    return hits


def _skipped_dir(parts: tuple[str, ...]) -> bool:
    if set(parts) & SKIP_DIRS or (parts and parts[0] in SKIP_TOP_DIRS):
        return True
    return any(parts[i:i + len(run)] == run for run in SKIP_DIR_RUNS for i in range(len(parts)))


def _files(root: Path):
    if root.is_file():
        yield root
        return
    for p in root.rglob("*"):
        if p.is_file() and not _skipped_dir(p.relative_to(root).parts[:-1]) and p.suffix.lower() not in SKIP_SUFFIXES:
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
                continue  # binary file
            hits += [f"{f}:{n}" for n in scan_text(text, pat, f.suffix.lower() in CODE_SUFFIXES)]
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
