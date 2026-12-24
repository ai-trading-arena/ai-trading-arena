"""The recipe check's speed-ups (performance scan P4, Dec 24) must never change a number: the cached comparison
windows equal freshly computed ones, the cache rebuilds when the history changes, and the numpy-built price dicts
equal the old per-row ones. Synthetic prices, no network."""
import json
import shutil

import numpy as np
import pandas as pd
import pytest

from arena import backtest, config, data, recipe
from arena.backtest import Sim, _row, _rows, window_rows, window_starts
from arena.data import Panel
from arena.strategies import league_rules


def _panel(key="hist-1", days=420, bump=0.0) -> Panel:
    idx = pd.bdate_range("2019-01-02", periods=days)
    t = np.arange(days)
    close = pd.DataFrame({"SPY": 300 + t * 0.3 + 5 * np.sin(t / 9), "QQQ": 200 + t * 0.4 + 8 * np.sin(t / 7) + bump,
                          "GLD": 150 + 3 * np.cos(t / 11), "BIL": np.full(days, 91.5)}, index=idx)
    close.iloc[:30, 1] = np.nan                         # QQQ starts later: the recipe's windows start later too
    p = Panel(open=close * 0.999, high=close * 1.01, low=close * 0.99, close=close, volume=close * 0 + 1e7)
    p.key = key
    return p


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(recipe, "_cache_dir", lambda: tmp_path)
    monkeypatch.setenv("ARENA_WORKERS", "1")
    return tmp_path


def _fresh_rows(panel, params, rules):
    sim = Sim(panel, params, rules)
    return window_rows(sim, None, 100_000, window_starts(sim))


def test_cached_comparison_windows_equal_fresh_ones(cache, monkeypatch):
    panel, rules, spy = _panel(), league_rules(), recipe.COMPARE[0][1]
    fresh = _fresh_rows(panel, spy, rules)
    assert len(fresh) > 20
    first = recipe.compare_rows(panel, spy, rules, 100_000)        # computes and writes the cache
    assert len(list(cache.glob("compare-*.json"))) == 1
    monkeypatch.setattr(recipe, "Sim", lambda *a, **k: pytest.fail("should have been served from the cache"))
    again = recipe.compare_rows(panel, spy, rules, 100_000)        # read back
    assert first == fresh and again == fresh
    assert json.dumps(again) == json.dumps(fresh)


def test_cached_and_uncached_checks_give_the_same_report(cache, monkeypatch):
    monkeypatch.setattr(recipe, "load_panel", lambda: _panel())
    p = {"type": "recipe", "holdings": {"SPY": 0.6, "QQQ": 0.4}}
    monkeypatch.setenv("ARENA_PANEL_CACHE", "0")
    plain = recipe.report(p)
    assert not list(cache.glob("compare-*.json")), "the cache switch turns this cache off too"
    monkeypatch.setenv("ARENA_PANEL_CACHE", "1")
    cold, warm = recipe.report(p), recipe.report(p)
    assert list(cache.glob("compare-*.json"))
    assert plain["since"] > "2019-01-02"                           # windows start once QQQ has a price
    assert json.dumps(plain, sort_keys=True) == json.dumps(cold, sort_keys=True) == json.dumps(warm, sort_keys=True)
    # And exactly what the old code computed: every comparison through backtest.windows with the same since.
    for name, params in recipe.COMPARE:
        w = backtest.windows(Sim(_panel(), params, league_rules()), None, config.arena()["starting_cash"],
                             since=plain["since"])
        assert warm["backtest"][name] == {k: w[k] for k in warm["backtest"][name]}


def test_cache_rebuilds_when_history_or_rules_change(cache, monkeypatch):
    rules, spy = league_rules(), recipe.COMPARE[0][1]
    recipe.compare_rows(_panel(), spy, rules, 100_000)
    calls = []
    real = recipe.Sim
    monkeypatch.setattr(recipe, "Sim", lambda *a, **k: calls.append(1) or real(*a, **k))
    changed = _panel(key="hist-2", bump=4.0)                       # new history: a different panel key
    assert recipe.compare_rows(changed, spy, rules, 100_000) == _fresh_rows(changed, spy, rules)
    recipe.compare_rows(_panel(), spy, {**rules, "max_gross": 1.0}, 100_000)   # other season rules
    assert len(calls) == 2
    recipe.compare_rows(_panel(), spy, rules, 100_000)             # the first one is still cached
    assert len(calls) == 2
    # A panel built with the cache off has no key: computed afresh, nothing written.
    n = len(list(cache.glob("compare-*.json")))
    nokey = _panel(key=None)
    assert recipe.compare_rows(nokey, spy, rules, 100_000) == _fresh_rows(nokey, spy, rules)
    assert len(calls) == 3 and len(list(cache.glob("compare-*.json"))) == n


def test_damaged_or_foreign_cache_file_is_ignored(cache):
    panel, rules, spy = _panel(), league_rules(), recipe.COMPARE[0][1]
    good = recipe.compare_rows(panel, spy, rules, 100_000)
    (path,) = cache.glob("compare-*.json")
    for bad in ("{not json", json.dumps({"key": "someone-else", "rows": []}),
                json.dumps({"key": json.loads(path.read_text())["key"], "rows": [{"start": 1}]})):
        path.write_text(bad)
        assert recipe.compare_rows(panel, spy, rules, 100_000) == good


def test_panel_key_follows_the_history_files(tmp_path, monkeypatch):
    h = tmp_path / "data" / "history"
    h.mkdir(parents=True)
    shutil.copy(config.HISTORY_DIR / "SPY.csv", h / "SPY.csv")
    monkeypatch.setattr(config, "HISTORY_DIR", h)
    k1 = data.load_panel(["SPY"]).key
    assert k1 and data.load_panel(["SPY"]).key == k1               # read back from the panel cache: same key
    assert data.load_panel(["SPY"], cache=False).key is None
    lines = (h / "SPY.csv").read_text().splitlines()
    (h / "SPY.csv").write_text("\n".join(lines[:-1]) + "\n")       # drop the last day
    assert data.load_panel(["SPY"]).key not in (None, k1)


def test_numpy_price_rows_equal_the_per_row_ones():
    panel = data.load_panel()
    for df in (panel.open, panel.close, panel.low):
        fast = _rows(df)
        assert fast == [_row(df, i) for i in range(len(df.index))]
        assert all(list(a) == list(_row(df, i)) for i, a in enumerate(fast[-50:], len(fast) - 50))   # key order
    mixed = pd.DataFrame({"A": [1.5, np.nan, -2.0, np.inf], "B": [1, 2, 0, 3]})   # an int column: the old path
    assert _rows(mixed) == [_row(mixed, i) for i in range(4)]
