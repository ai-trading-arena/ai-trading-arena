"""Every bot trades through a full live tick without network or errors (the dress rehearsal, on every change)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402


def test_dress_rehearsal_every_bot_trades(tmp_path, monkeypatch):
    import dry_run
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    reports = dry_run.run(str(tmp_path), days=2)
    for r in reports:
        assert not [w for w in r["warnings"] if "stale" not in w], r["warnings"]
    from arena import season
    for sid in ("rehearsal", "family-practice"):
        for cid in season.competitors(season.load(sid)):
            st = json.loads((tmp_path / "seasons" / sid / "state" / f"{cid}.json").read_text())
            assert st["trades"], f"{sid}/{cid} never traded"
    crystal = json.loads((tmp_path / "seasons" / "rehearsal" / "state" / "crystal.json").read_text())
    assert [t["reason"] for t in crystal["trades"]][:2] == ["bold play", "settled: won"]
    assert not any("arrested" in t.get("title", "") for t in crystal["trades"])     # crime market skipped (owner rule)
    # The page says which side each bet took (a win on "Team X wins" with bet "no" means Team X lost), and the win amount.
    page = json.loads((tmp_path / "site" / "rehearsal" / "crystal.json").read_text())
    bets = [t for t in page["trades"] if t["reason"] in ("bold play", "settled: won")]
    assert bets and all(t.get("bet") in ("yes", "no") for t in bets)
    assert all(t.get("gain") is not None for t in page["trades"] if t["reason"].startswith("settled"))
    summary = json.loads((tmp_path / "site" / "summary.json").read_text())
    assert summary["seasons"] and summary["market"] and summary["bots"]


def test_award_names_a_bet_by_side_and_question(monkeypatch):
    """A won bet sits in both "realized" (by market code) and "trades" (with its question): the award must count it
    once and name it as 'NO on "<question>"', never by the raw market code."""
    from arena import site, store
    # The state's own trade list no longer holds the bet (it keeps only recent rows); the ledger file still does.
    st = {"realized": [{"sym": "KXQX-26DEC22QXA-QXA:no", "gain": 900.0}], "trades": []}
    ledger = [{"sym": "KXQX-26DEC22QXA-QXA:no", "side": "settle", "gain": 900.0, "title": "Qxteam wins"}]
    monkeypatch.setattr(store, "load_state", lambda sid, cid: st)
    monkeypatch.setattr(store, "read_jsonl", lambda sid, cid, kind: ledger if kind == "trades" else [])
    comps = [{"id": "crystal", "name": "Crystal Ball", "started": True, "after_tax": 100900.0, "n_trades": 2}]
    best = next(a for a in site.awards({"id": "qx"}, comps, live=True) if "trade" in a["award"].lower())
    assert 'NO on "Qxteam wins"' in best["detail"] and "KX" not in best["detail"]


_SWAPPED = {"kalshi": ("series_in", "markets", "closing_soon", "by_ticker"),
            "live": ("live_quotes", "option_chain", "_insider_data_ok")}


def _current():
    from arena import kalshi, live
    mods = {"kalshi": kalshi, "live": live}
    return {(m, n): getattr(mods[m], n) for m, names in _SWAPPED.items() for n in names}


def test_dry_run_puts_the_real_functions_back(tmp_path, monkeypatch):
    """The rehearsal's offline stand-ins apply only while its ticks run (Dec 24), so test order can't matter."""
    import dry_run
    from arena import kalshi
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    before = _current()
    assert kalshi.series_in.__module__ == "arena.kalshi"
    dry_run.run(str(tmp_path / "a"), days=2)                       # by_ticker is swapped again for day 2
    assert _current() == before
    dry_run.run(str(tmp_path / "b"), times=[dry_run.START], listed_options=True)
    assert _current() == before

    def boom(*a, **k):
        raise RuntimeError("tick failed")
    from arena import live
    monkeypatch.setattr(live, "tick", boom)
    with pytest.raises(RuntimeError):
        dry_run.run(str(tmp_path / "c"), days=1)
    assert _current() == before                                    # an error inside the ticks too


def test_dry_run_with_monkeypatch_keeps_its_stand_ins_for_the_test(tmp_path):
    import dry_run
    before = _current()
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
        dry_run.run(str(tmp_path), days=1, monkeypatch=mp)
        now = _current()
        assert now[("kalshi", "series_in")] is not before[("kalshi", "series_in")]
        assert now[("kalshi", "by_ticker")] is dry_run._settled
    assert _current() == before
