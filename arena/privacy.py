"""Private-words guard: block anything public that contains a real name, school or town.

The list lives only in the PRIVATE_WORDS GitHub secret (one word or phrase per
line, or comma separated), so nobody reading the repo, Claude included, ever sees it.
Workflows run this before publishing the dashboard, saving ledgers or committing:

    python -m arena.privacy <file-or-folder> ...     # "-" reads stdin (e.g. a commit message)
    python -m arena.privacy --redact <folder> ...    # hide matches in generated data, then check again

Exit code 1 if any private word is found. Output names only the file and line,
never the word itself, because Action logs are public. File and folder names (relative to each scan
root) are checked too, since paths are published; a bad name is reported by number only, never by
path, and --redact fails on one (a name can't be hidden without breaking what reads the file).

--redact is for generated data (the data branch: site JSON, ledgers, run log), so one bad League
nickname can't stop every bot's trades from being saved. A League player whose nickname holds a
private word is shown by their opaque id (p01, p02 ...) instead; any other matching text is replaced
with "(hidden)". Then everything is scanned again and the exit code is 1 only if a match is left.
Keys inside account state files (seasons/*/state/) are never renamed, since the engine reads them.

Kalshi's own text passes (owner, Dec 23): a prediction market's question, subtitle and code come from Kalshi,
not from us, so a private word inside them (a team, a town) is not ours to hide. kalshi_texts() collects those
exact strings from Crystal Ball's records in the scanned files (the question and code fields of bets: side or bet
"yes"/"no", and position keys shaped like Kalshi codes), and the guard ignores them and only them. Text that is little
more than a private word is never allowed (security scan, Dec 24), so a short subtitle can't open a private word up
in our own text. Everything we write, including our own
words around a market's question (a reason, a report, a card, a nickname), is still checked.
"""
from __future__ import annotations

import html
import json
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


def _files(root: Path, all_suffixes: bool = False):
    if root.is_file():
        yield root
        return
    for p in sorted(root.rglob("*")):
        if p.is_file() and not _skipped_dir(p.relative_to(root).parts[:-1]) and \
                (all_suffixes or p.suffix.lower() not in SKIP_SUFFIXES):
            yield p


def name_hit(name: str, pat: re.Pattern) -> bool:
    """A file or folder name holds a private word. _ - . and / count as word breaks, and any case matches."""
    return any(pat.search(v) for v in views(name.replace("_", " ").replace("/", " ")))


def bad_paths(arg: str, pat: re.Pattern) -> list[tuple[int, Path]]:
    """File and folder names under scan root `arg` (relative to it) that hold a private word, as
    (path number, shortest matching path). Paths are published too (the data branch, the website), and
    printing one would leak the word, so callers report only the number. Images and other files whose
    contents are skipped still count: their names are published all the same."""
    root = Path(arg)
    out: dict[Path, int] = {}
    for n, f in enumerate(_files(root, all_suffixes=True), 1):
        parts = (f.name,) if root.is_file() else f.relative_to(root).parts
        for i in range(len(parts)):
            if name_hit(parts[i], pat):
                out.setdefault(f if root.is_file() else root.joinpath(*parts[:i + 1]), n)
                break
    return sorted((n, p) for p, n in out.items())


def _under(f: Path, bad: list[tuple[int, Path]]) -> bool:
    return any(f == p or p in f.parents for _, p in bad)


def path_messages(paths: list[str], pat: re.Pattern) -> list[str]:
    """One BLOCKED line per bad file or folder name, naming only the scan root and a path number."""
    return [f"BLOCKED: a file or folder name under {_shown_root(arg)} contains a word from your private list (path #{n})"
            for arg in paths if arg != "-" for n, _ in bad_paths(arg, pat)]


def _shown_root(arg: str) -> str:
    """The scan root as printed: a single file given as the root is shown by its folder, since its name may be the hit."""
    p = Path(arg)
    return str(p.parent) if p.is_file() else arg


def scan(paths: list[str], pat: re.Pattern) -> list[str]:
    """"file:line" for each line that holds a private word. Files under a bad file or folder name are
    left out here (their path would leak the word); path_messages reports those."""
    hits = []
    for arg in paths:
        if arg == "-":
            hits += [f"<stdin>:{n}" for n in scan_text(sys.stdin.read(), pat)]
            continue
        bad = bad_paths(arg, pat)
        for f in _files(Path(arg)):
            if _under(f, bad):
                continue
            try:
                text = f.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue  # binary file
            hits += [f"{f}:{n}" for n in scan_text(text, pat, f.suffix.lower() in CODE_SUFFIXES)]
    return hits


HIDDEN = "(hidden)"

# Kalshi text (see the module notes): fields of a bet record that are Kalshi's words or codes.
KALSHI_FIELDS = {"title", "subtitle", "q", "question", "sym", "ticker", "event", "event_title"}
_BET_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*:(yes|no)$")   # positions keyed "TICKER:side"
_TICKER_SHAPE = re.compile(r"-[A-Za-z0-9]*\d")                       # Kalshi codes: SERIES-26DEC25-..., never a plain word
# Security scan Dec 24: an allowed string that is little more than a private word (a subtitle that is just a town)
# would let that word through everywhere. Only allow text with at least this many other letters and digits.
MIN_OTHER_CHARS = 12


def kalshi_texts(paths: list[str]) -> set[str]:
    """Exact strings that came from Kalshi, found in the scanned JSON and JSONL files."""
    out: set[str] = set()

    def add(v):
        if isinstance(v, str) and len(v.strip()) >= 4:
            out.add(v)
            if _BET_KEY.match(v):
                out.add(v.rsplit(":", 1)[0])          # the market code alone

    def walk(o):
        if isinstance(o, dict):
            bet = o.get("bet") in ("yes", "no") or o.get("side") in ("yes", "no")
            for k, v in o.items():
                if _BET_KEY.match(str(k)) and _TICKER_SHAPE.search(str(k)):
                    add(k)
                if bet and k in KALSHI_FIELDS:
                    add(v)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    for arg in paths:
        if arg == "-":
            continue
        for f in _files(Path(arg)):
            suffix = f.suffix.lower()
            if suffix not in (".json", ".jsonl"):
                continue
            try:
                text = f.read_text(encoding="utf-8")
                docs = [json.loads(text)] if suffix == ".json" else [json.loads(l) for l in text.splitlines() if l.strip()]
            except (ValueError, OSError, UnicodeDecodeError):
                continue
            for d in docs:
                walk(d)
    return out


class Masked:
    """A private-words pattern that ignores the given exact strings (Kalshi's text): search, finditer and sub
    see each such string as a blank, so only the words around it count."""

    def __init__(self, pat: re.Pattern, allow: set[str]):
        self.pat = pat
        # Every form the scan may see the text in: as written, JSON- or HTML-escaped, and each decoded and folded
        # view of those (views(): a "&" in Kalshi text decodes differently in a whole line, Dec 23).
        raw = {f for a in allow for f in (a, html.escape(a), html.escape(a, quote=False),
                                          json.dumps(a)[1:-1], json.dumps(a, ensure_ascii=False)[1:-1])}
        forms = {v for f in raw for v in views(f)}
        self.forms = sorted((f for f in forms if len(f.strip()) >= 4 and self._mostly_other(f)), key=len, reverse=True)

    def _mostly_other(self, text: str) -> bool:
        """True unless the text is little more than a private word (see MIN_OTHER_CHARS)."""
        if not any(self.pat.search(v) for v in views(text)):
            return True
        rest = self.pat.sub(" ", fold(text))
        return len(re.sub(r"[^0-9a-z]", "", rest)) >= MIN_OTHER_CHARS

    def _mask(self, text: str) -> tuple[str, list[str]]:
        kept: list[str] = []
        for f in self.forms:
            if f in text:
                parts = text.split(f)
                text = parts[0]
                for rest in parts[1:]:
                    kept.append(f)
                    text += f"\x00{len(kept) - 1}\x00" + rest
        return text, kept

    def search(self, text: str):
        return self.pat.search(self._mask(text)[0])

    def finditer(self, text: str):
        return self.pat.finditer(self._mask(text)[0])

    def sub(self, repl: str, text: str) -> str:
        masked, kept = self._mask(text)
        out = self.pat.sub(repl, masked)
        return re.sub("\x00(\\d+)\x00", lambda m: kept[int(m[1])], out)


def with_kalshi(pat: re.Pattern, paths: list[str]):
    allow = kalshi_texts(paths)
    return Masked(pat, allow) if allow else pat
_ROSTER_ID = re.compile(r"^p\d{2}$")


def _hit(text: str, pat: re.Pattern, code: bool = False) -> bool:
    return bool(scan_text(text, pat, code))


def league_names(paths: list[str]) -> dict[str, str]:
    """{nickname: opaque id} for League players, from the roster (config/league_roster.json) and from the
    generated site JSON (every competitor entry there carries its id and display name)."""
    out: dict[str, str] = {}
    try:
        from . import season
        found = season.all_seasons()
    except Exception:   # no roster or a config problem: the site JSON below still has the names
        found = []
    for s in found:
        for cid, c in s.get("competitors", {}).items():
            if _ROSTER_ID.match(cid) and isinstance(c.get("name"), str):
                out[c["name"]] = cid

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("id"), str) and _ROSTER_ID.match(o["id"]) and isinstance(o.get("name"), str):
                out[o["name"]] = o["id"]
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    for arg in paths:
        for f in _files(Path(arg)):
            if f.suffix.lower() == ".json":
                try:
                    walk(json.loads(f.read_text(encoding="utf-8")))
                except (ValueError, OSError):
                    continue
    return out


class _Redactor:
    def __init__(self, pat: re.Pattern, names: dict[str, str]):
        self.pat = pat
        # Only nicknames that hold a private word are swapped; longest first, so a two-word nickname is swapped before its first word.
        self.swap = sorted(((n, cid) for n, cid in names.items() if n and _hit(n, pat)), key=lambda x: -len(x[0]))
        self.swapped: set[str] = set()
        self.hidden = 0

    def names(self, s: str) -> str:
        """Swap each flagged nickname (as written or HTML-escaped) for its player id."""
        for name, cid in self.swap:
            for form in {name, html.escape(name), html.escape(name, quote=False)}:
                if form in s:
                    s = s.replace(form, cid)
                    self.swapped.add(cid)
        return s

    def text(self, s: str, code: bool = False) -> str:
        """A JSON string: the nickname swapped for the id, or the whole string hidden if a match is left."""
        if not _hit(s, self.pat, code):
            return s
        s = self.names(s)
        if _hit(s, self.pat, code):
            self.hidden += 1
            return HIDDEN
        return s

    def obj(self, o, keep_keys: bool):
        if isinstance(o, str):
            return self.text(o)
        if isinstance(o, list):
            return [self.obj(v, keep_keys) for v in o]
        if isinstance(o, dict):
            out = {}
            for k, v in o.items():
                if not keep_keys:
                    k2 = self.text(k)
                    n = 2
                    while k2 != k and k2 in out:   # two hidden keys must not overwrite each other
                        k2, n = f"{HIDDEN} {n}", n + 1
                    k = k2
                out[k] = self.obj(v, keep_keys)
            return out
        return o

    def file(self, f: Path, text: str) -> str:
        suffix = f.suffix.lower()
        keep_keys = "state" in f.parts   # account state: keys are positions the engine looks up
        if suffix == ".json":
            try:
                doc = json.loads(text)
            except ValueError:
                doc = None
            if doc is not None:
                body = json.dumps(self.obj(doc, keep_keys), separators=(",", ":")) if text.count("\n") <= 1 \
                    else json.dumps(self.obj(doc, keep_keys), indent=1)
                return body + ("\n" if text.endswith("\n") else "")
        lines = text.split("\n")
        code = suffix in CODE_SUFFIXES
        for i, line in enumerate(lines):
            if not line or not _hit(line, self.pat, code):
                continue
            if suffix == ".jsonl":
                try:
                    lines[i] = json.dumps(self.obj(json.loads(line), keep_keys), separators=(",", ":"))
                    continue
                except ValueError:
                    pass
            new = self.names(line)
            if _hit(new, self.pat, code):
                new = self.pat.sub(HIDDEN, new)    # plain text: hide just the word if that clears the line
                if _hit(new, self.pat, code):
                    new = ""                       # still there in an encoded form: blank the line
                self.hidden += 1
            lines[i] = new
        return "\n".join(lines)


def redact(paths: list[str], pat: re.Pattern) -> int:
    bad = path_messages(paths, pat)
    if bad:   # a name can't be hidden without breaking whatever reads that file: change nothing, fail
        for m in bad:
            print(m)
        print("A file or folder name can't be hidden safely. Nothing was changed or published. Rename it.")
        return 1
    hits = scan(paths, pat)
    if not hits:
        print("private-words guard: clean")
        return 0
    per_file: dict[str, int] = {}
    for h in hits:
        f = h.rsplit(":", 1)[0]
        per_file[f] = per_file.get(f, 0) + 1
    r = _Redactor(pat, league_names(paths))
    for f, n in sorted(per_file.items()):
        p = Path(f)
        new = r.file(p, p.read_text(encoding="utf-8"))
        tmp = p.with_name(p.name + ".redact-tmp")
        tmp.write_text(new, encoding="utf-8")
        tmp.replace(p)
        print(f"HIDDEN: {f} ({n} line{'s' if n != 1 else ''})")
    left = scan(paths, pat)
    if left and isinstance(pat, Masked):
        # Fail safe (Dec 23 outage: a Kalshi data file stayed blocked and every tick stopped): a file the Kalshi
        # allowance can't clear is redacted the old way, every matching string hidden, which always cleared it.
        strict = _Redactor(pat.pat, league_names(paths))
        for f in sorted({h.rsplit(":", 1)[0] for h in left}):
            q = Path(f)
            tmp = q.with_name(q.name + ".redact-tmp")
            tmp.write_text(strict.file(q, q.read_text(encoding="utf-8")), encoding="utf-8")
            tmp.replace(q)
            print(f"HIDDEN: {f} (Kalshi text hidden too: the allowance could not clear this file)")
        r.hidden += strict.hidden
        r.swapped |= strict.swapped
        left = scan(paths, pat)
    for h in left:
        print(f"BLOCKED: {h} still contains a word from your private list")
    if left:
        print("Some text could not be hidden. Nothing was published. Change the nickname or text on those lines.")
        return 1
    if r.swapped:
        ids = ", ".join(sorted(r.swapped))
        print(f"::warning::A League nickname contains a word from your private list, so the site shows player {ids} "
              "by id instead. Change that nickname in config/league_roster.json.")
    if r.hidden:
        print(f"::warning::The private-words guard hid {r.hidden} piece{'s' if r.hidden != 1 else ''} of text that "
              "contained a word from your private list (see the HIDDEN lines above).")
    print("private-words guard: clean after hiding")
    return 0


def main(argv: list[str]) -> int:
    pat = pattern(words())
    if pat is None:
        print("private-words guard: PRIVATE_WORDS secret not set, nothing checked")
        return 0
    if argv and argv[0] == "--redact":
        targets = argv[1:] or ["."]
        if "-" in targets:
            print("--redact works on files and folders, not stdin")
            return 2
        return redact(targets, with_kalshi(pat, targets))
    targets = argv or ["."]
    pat = with_kalshi(pat, targets)
    bad = path_messages(targets, pat)
    hits = scan(targets, pat)
    for m in bad:
        print(m)
    for h in hits:
        print(f"BLOCKED: {h} contains a word from your private list")
    if hits or bad:
        print("Nothing was published. Change the nickname or text on those lines" +
              (", and rename the file or folder (path #N is its place in a sorted list of the files under that folder)"
               if bad else "") + ", then run again.")
        return 1
    print("private-words guard: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
