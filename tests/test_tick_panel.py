"""The site build reads closes from the tick's loaded price panel instead of re-reading the history CSVs (performance
scan P7, Dec 24), with the same numbers: the Insights closes match the CSV path exactly, and a site built on a
dress-rehearsal store is the same file for file (apart from the build time stamp)."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from arena import config, insights, tickctx
from arena.data import load_panel

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402


@pytest.fixture(scope="module")
def panel():
    return load_panel()


def _sym_lists() -> list[list[str]]:
    s = config.strategies()
    steady, moon = s["steady"], s["moonshot"]
    return [sorted(set(steady["risk_on_pool"]) | set(steady["risk_off_pool"]) | {"QQQ", "SPY", "^VIX"}),
            sorted(set(moon["risk_on_pool"]) | set(moon["risk_off_pool"]) | {"QQQ", "SPY", "^VIX"}),
            list(s["aggressive"]["pool"]) + ["SPY"],
            list(s["cautious"]["assets"]) + ["SPY"],
            ["SPY", "BTC-USD", "QXNOSUCH", "SPY"],     # crypto, a symbol with no history file, a repeat
            ["QQQ", "AAPL"]]                            # no SPY: None both ways


@pytest.mark.parametrize("k", range(len(_sym_lists())))
def test_closes_from_the_panel_equal_the_csv_closes(panel, k):
    syms = _sym_lists()[k]
    want = insights._closes(syms)
    with tickctx.using_panel(panel):
        got = insights._closes(syms)
    assert tickctx.panel() is None   # lent for the block only
    if want is None:
        assert got is None
        return
    pd.testing.assert_frame_equal(got, want, check_names=False, check_column_type=False, check_index_type=False)
    assert list(got.columns) == list(want.columns) and (got.index == want.index).all()


def test_momentum_lines_use_the_tick_panel_and_its_features_memo(panel):
    p = config.strategies()["steady"]
    want = insights._momentum_lines(p, "funds")
    with tickctx.using_panel(panel):
        syms = list(set(p["risk_on_pool"]) | set(p["risk_off_pool"]) | {"QQQ", "SPY", "^VIX"})
        assert insights._panel(syms) is panel
        assert insights._momentum_lines(p, "funds") == want
    assert want


def test_a_panel_that_lacks_a_symbol_is_not_used():
    small = load_panel(symbols=["SPY", "QQQ"], cache=False)
    with tickctx.using_panel(small):
        assert insights._panel_closes(["SPY", "XLV"]) == (None, None)   # XLV has a history file the panel lacks
        pd.testing.assert_frame_equal(insights._closes(["SPY", "QQQ"]),
                                      small.close.loc[:, ["SPY", "QQQ"]], check_names=False, check_column_type=False)
    shuffled = load_panel(symbols=["SPY", "QQQ"], cache=False)
    shuffled.close = shuffled.close.iloc[::-1]
    with tickctx.using_panel(shuffled):
        assert insights._panel_closes(["SPY"]) == (None, None)


def _site_files(root: Path) -> dict:
    def strip(o):
        if isinstance(o, dict):
            return {k: strip(v) for k, v in o.items() if k not in ("generated", "as_of")}
        if isinstance(o, list):
            return [strip(v) for v in o]
        return o
    return {str(f.relative_to(root)): json.dumps(strip(json.loads(f.read_text())))
            for f in sorted(root.rglob("*.json"))}


def test_site_built_from_the_tick_panel_is_unchanged(tmp_path, monkeypatch):
    import dry_run
    from arena import site
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    dry_run.run(str(tmp_path), days=2)
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    reads = []
    real = pd.read_csv
    monkeypatch.setattr(pd, "read_csv", lambda f, *a, **k: reads.append(Path(str(f)).parent == config.HISTORY_DIR) or real(f, *a, **k))
    site.build()
    want, csv_reads = _site_files(tmp_path / "site"), sum(reads)
    reads.clear()
    with tickctx.using_panel(load_panel(insiders=True)):   # the tick loads it this way when Whale Watcher runs
        site.build()
    assert _site_files(tmp_path / "site") == want
    assert want and sum(reads) < csv_reads / 2, (sum(reads), csv_reads)


def test_publish_lends_the_panel_to_the_site_build_only(monkeypatch, tmp_path, panel):
    from arena import live, site
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    seen = []
    monkeypatch.setattr(site, "build", lambda pub: seen.append(tickctx.panel()))
    live.publish({"time": "2026-12-24T10:00:00-05:00", "seasons": [], "warnings": [], "seconds": 1.0}, "regular", panel)
    assert seen == [panel] and tickctx.panel() is None
