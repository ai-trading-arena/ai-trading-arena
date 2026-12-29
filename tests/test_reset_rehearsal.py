"""The reset rehearsal (scripts/reset_rehearsal.py) works end to end, hermetically.

The real data branch isn't available offline, so the store to copy is made by the existing dry run for the practice
days (Dec 21 to Dec 30). The rehearsal then copies it, walks the switch to Season 1 (Dec 31 to Jan 5) with a fake
clock and checks the result: every check must pass, and the source store must be left exactly as it was.
The League runs on the stand-in roster (the roster file is empty), and the private-words guard runs with made-up words.
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402


def _digest(root: Path) -> str:
    h = hashlib.blake2b(digest_size=16)
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(root)).encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def test_reset_rehearsal_on_a_practice_store(tmp_path, monkeypatch):
    import dry_run
    import reset_rehearsal
    from arena import data as _data, strategies as _strategies
    src = tmp_path / "practice-store"
    monkeypatch.setenv("STORE_DIR", str(src))
    dry_run.use_sample_league(monkeypatch)
    monkeypatch.setenv("ARENA_PANEL_CACHE", "0")
    monkeypatch.setattr(_data, "INSIDER_DIR", tmp_path / "no-insiders")   # CI has none; keeps the run quick
    monkeypatch.setattr(_strategies, "_PURCHASES", None, raising=False)
    dry_run.run(str(src), days=10)   # Dec 21 .. Dec 30, 10:00 ET
    assert (src / "seasons" / "family-practice" / "state" / "p01.json").exists()
    before = _digest(src)

    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(""))
    monkeypatch.setenv("PRIVATE_WORDS", "Qxzorbin,Qxtownvale")
    lines = []
    v = reset_rehearsal.rehearse(src, tmp_path / "work", quick=True, echo=lines.append)

    assert v.failed == 0, "\n".join(x for x in v.lines if x.startswith("FAIL"))
    text = "\n".join(v.lines)
    for what in ("season-1: every account started at $100,000", "family-league: every account traded at its first decision",
                 f"rehearsal: all {len(json.loads((Path(__file__).resolve().parents[1] / 'config' / 'seasons' / 'rehearsal.json').read_text())['competitors'])} accounts have their final result", "practice_record.json is frozen",
                 "every account matches its trade ledger", "the Leaderboard opens on Season 1", "payouts:",
                 "Season 1 Moonshot bought a fresh option", "private-words guard", "the source store was not changed"):
        assert what in text, what
    assert _digest(src) == before   # the source store is never written
    # The patches are undone: the module clock is the real one again.
    from arena import site
    from datetime import datetime
    assert site.datetime is datetime
    # Ids only: the stand-in roster's made-up nicknames never reach the printed lines.
    assert not any("Player p0" in x or "Test Pilot" in x for x in v.lines + lines)
