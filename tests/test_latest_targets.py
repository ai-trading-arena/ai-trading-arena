"""latest_targets' fast paths (performance review, Dec 23) must give exactly the last row of the full-history
target_series, on the real price history, for every strategy type that has one and for many end dates."""
import json

import numpy as np
import pandas as pd
import pytest

from arena import config, strategies
from arena.data import INSIDER_DIR, Panel, load_panel
from arena.strategies import latest_targets, target_series


def _cut(panel: Panel, n: int) -> Panel:
    return Panel(open=panel.open.iloc[:n], high=panel.high.iloc[:n], low=panel.low.iloc[:n],
                 close=panel.close.iloc[:n], volume=panel.volume.iloc[:n])


def _ends(panel: Panel) -> list[int]:
    """Panel lengths to test: today, the first and second days of recent months and weeks, the last day of a
    month, and a spread of older dates."""
    d = panel.dates
    n = len(d)
    month_start = [i for i in range(1, n) if d[i].month != d[i - 1].month]
    week_start = [i for i in range(1, n) if d[i].isocalendar()[:2] != d[i - 1].isocalendar()[:2]]
    picks = {n, n - 1, n - 2}
    for i in month_start[-3:] + week_start[-2:]:
        picks |= {i, i + 1, i + 2}           # panel ends on the period's last day, its first day, its second
    picks |= {int(x) for x in np.linspace(300, n - 20, 6)}
    return sorted(k for k in picks if 260 <= k <= n)


def _params() -> dict:
    cfg = config.strategies()
    out = {k: v for k, v in cfg.items() if isinstance(v, dict) and not k.startswith("_")
           and v.get("type") in strategies._LATEST}
    assert {"moonshot", "cautious", "sp500", "whale"} <= set(out)
    out["tsmom_monthly"] = {**cfg["cautious"], "signal": "tsmom", "refresh": "monthly"}
    out["recipe"] = {"type": "recipe", "holdings": {"AAPL": 0.5, "SPY": 0.25}, "rebalance": "never"}
    for p in out.values():
        assert not p.get("fed_day_scale"), "fed_day_scale looks one day ahead; compare on cut panels instead"
    return out


@pytest.fixture(scope="module")
def panel():
    return load_panel()


def _synthetic_purchases(panel: Panel) -> pd.DataFrame:
    """Whale clusters on liquid universe stocks, spread over the history (used when the real insider data
    isn't downloaded, as in CI)."""
    rng = np.random.default_rng(7)
    stocks = [s for s in ("AAPL", "MSFT", "NVDA", "AMZN", "JPM", "XOM", "KO", "DIS", "META", "TSLA")
              if s in panel.close.columns]
    rows = []
    for day in panel.dates[200::9]:
        for t in rng.choice(stocks, size=3, replace=False):
            for k in range(int(rng.integers(1, 4))):
                rows.append((day - pd.Timedelta(days=int(rng.integers(0, 20))), str(t), f"o{k}", float(rng.integers(3, 30)) * 1e5))
    df = pd.DataFrame(rows, columns=["filed", "ticker", "owner", "value"])
    return df.sort_values("filed").reset_index(drop=True)


def _check(panel: Panel, p: dict, name: str):
    full = target_series(panel, p)
    ends = _ends(panel)
    for n in ends:
        sub = panel if n == len(panel.dates) else _cut(panel, n)
        assert latest_targets(sub, p) == full[n - 1], f"{name}: fast path differs on {panel.dates[n - 1].date()}"
    # Without relying on the signals being causal: the fast path on a cut panel equals that cut's own history.
    for n in ends[:2]:
        sub = _cut(panel, n)
        assert latest_targets(sub, p) == target_series(sub, p)[-1], name


@pytest.mark.parametrize("name", sorted(_params()))
def test_fast_latest_equals_full_history(panel, name, monkeypatch):
    p = _params()[name]
    if p.get("type") == "insider":
        monkeypatch.setattr(strategies, "_PURCHASES", _synthetic_purchases(panel))
    _check(panel, p, name)
    assert latest_targets(panel, p) == target_series(panel, p)[-1]


def test_whale_fast_path_without_insider_data(panel, monkeypatch):
    def missing():
        raise FileNotFoundError("whale data missing")
    monkeypatch.setattr(strategies, "insider_purchases", missing)
    p = config.strategies()["whale"]
    assert latest_targets(panel, p) == target_series(panel, p)[-1] == ({p["fallback"]: 0.99} if p.get("fallback") else {})


def test_whale_fast_path_on_real_insider_data(monkeypatch):
    if not (INSIDER_DIR / "purchases.csv.gz").exists():
        pytest.skip("no insider data here (downloaded by workflows)")
    big = load_panel(insiders=True)
    _check(big, config.strategies()["whale"], "whale (real insider data)")


def test_moonshot_dates_include_held_calls(panel):
    """The options path is exercised: the tested dates include ones holding a call."""
    p = config.strategies()["moonshot"]
    rows = [latest_targets(_cut(panel, n), p) for n in _ends(panel)]
    assert any(any(" " in k for k in r) for r in rows)
    assert json.dumps(rows)   # plain values only
