"""Backlog A3: arena/env.py lists every environment setting the code reads, and nothing stale."""
import re
from pathlib import Path

from arena import env

ROOT = Path(__file__).resolve().parents[1]
READ = re.compile(r"""(?:os\.environ\.get\(|os\.getenv\(|os\.environ\[)\s*["']([A-Z][A-Z0-9_]+)["']""")
CONST = re.compile(r"""^[A-Z_]+_ENV\s*=\s*["']([A-Z][A-Z0-9_]+)["']""", re.M)


def _sources():
    for folder in ("arena", "scripts"):
        for f in sorted((ROOT / folder).rglob("*")):
            if f.suffix in (".py", ".sh") and "__pycache__" not in f.parts and f.name != "env.py":
                yield f, f.read_text(encoding="utf-8")


def test_every_setting_read_is_listed():
    read = {(name, f.relative_to(ROOT).as_posix()) for f, text in _sources()
            for name in READ.findall(text) + CONST.findall(text)}
    missing = sorted(f"{n} ({where})" for n, where in read if n not in env.VARS)
    assert not missing, "add these to arena/env.py: " + ", ".join(missing)


def test_no_stale_entries():
    text = "\n".join(t for _, t in _sources())
    stale = sorted(n for n in env.VARS if not re.search(rf"\b{n}\b", text))
    assert not stale, "no longer read anywhere, remove from arena/env.py: " + ", ".join(stale)


def test_every_entry_says_who_sets_and_reads_it():
    for name, d in env.VARS.items():
        assert d.get("set_by") and d.get("read_by") and d.get("does"), name


def test_chromium_path_prefers_the_setting_then_the_preinstalled_build(monkeypatch, tmp_path):
    monkeypatch.setenv("CHROMIUM_PATH", "/x/chrome")
    assert env.chromium_path() == "/x/chrome"
    monkeypatch.delenv("CHROMIUM_PATH")
    monkeypatch.setattr(env, "PREINSTALLED_CHROMIUM", str(tmp_path / "missing"))
    assert env.chromium_path() is None
    (tmp_path / "chrome").write_text("")
    monkeypatch.setattr(env, "PREINSTALLED_CHROMIUM", str(tmp_path / "chrome"))
    assert env.chromium_path() == str(tmp_path / "chrome")
