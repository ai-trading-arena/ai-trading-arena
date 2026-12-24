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


# ---- Aggressive's swing loop on numpy arrays (performance scan P6, Dec 24) ----

def _swing_row_by_row(panel: Panel, p: dict) -> list[dict]:
    """swing_targets exactly as it was before Dec 24 (a pandas row per day), kept here as the reference."""
    from arena.broker import margin_reqs
    from arena.strategies import _rsi
    pool = [s for s in p["pool"] if s in panel.close.columns]
    c = panel.close[pool]
    rsi = _rsi(c, p.get("rsi_n", 2))
    trend = c.rolling(p.get("trend_sma", 200), min_periods=p.get("trend_sma", 200)).mean()
    short = c.rolling(p.get("exit_sma", 5)).mean()
    slots, gross = p.get("slots", 3), p.get("max_gross", 1.6)
    held: dict[str, int] = {}
    out = []
    hot = p.get("idle_risk_on")
    idle_trend = (panel.close[[hot]].rolling(p.get("idle_trend_sma", 200), min_periods=p.get("idle_trend_sma", 200)).mean()
                  if hot and hot in panel.close.columns else None)
    for i in range(len(panel.dates)):
        r, cl, tr, sh = rsi.iloc[i], c.iloc[i], trend.iloc[i], short.iloc[i]
        for s in list(held):
            if (r.get(s, 50) > p.get("exit_rsi", 70) or cl.get(s, 0) > sh.get(s, np.inf)
                    or i - held[s] >= p.get("max_hold", 10)):
                held.pop(s)
        cands = [s for s in pool if s not in held and np.isfinite(tr.get(s, np.nan)) and cl[s] > tr[s]
                 and r.get(s, 50) < p.get("entry_rsi", 10)]
        for s in sorted(cands, key=lambda s: r[s])[: max(0, slots - len(held))]:
            held[s] = i
        t = {s: gross / slots for s in held}
        cap = p.get("max_margin_use")
        used = sum(w * margin_reqs(s)[0] for s, w in t.items())
        if cap and used > cap:
            t = {s: w * cap / used for s, w in t.items()}
        spare = 0.99 - sum(t.values())
        idle = p.get("idle")
        hot = p.get("idle_risk_on")
        if hot and hot in panel.close.columns:
            hs = idle_trend[hot].iloc[i]
            if np.isfinite(hs) and panel.close[hot].iloc[i] > hs:
                idle = hot
        if spare > 0.01 and idle:
            t[idle] = t.get(idle, 0) + spare * p.get("idle_scale", 1.0)
        out.append(t)
    return out


def _swing_variants() -> dict:
    p = config.strategies()["aggressive"]
    assert p["type"] == "swing"
    return {"aggressive": p,
            # every branch the live settings don't use: a waiting fund with its own trend, a margin cap, a scaled
            # idle slice, looser entries (more trades and full slots), a pool name with no history
            "idle_risk_on": {**p, "idle_risk_on": "TQQQ", "idle_trend_sma": 150, "idle_scale": 0.8},
            "margin_cap": {**p, "max_margin_use": 0.9, "entry_rsi": 25, "slots": 2, "max_hold": 5},
            "busy": {**p, "entry_rsi": 40, "exit_rsi": 60, "pool": p["pool"] + ["QXNOSUCH"], "idle": None}}


@pytest.mark.parametrize("name", sorted(_swing_variants()))
def test_swing_matches_the_row_by_row_version_on_the_full_history(panel, name):
    p = _swing_variants()[name]
    new, old = strategies.swing_targets(panel, p), _swing_row_by_row(panel, p)
    assert len(new) == len(old) == len(panel.dates)
    assert new == old, f"{name}: first difference on {panel.dates[next(i for i in range(len(new)) if new[i] != old[i])].date()}"
    assert [list(t) for t in new] == [list(t) for t in old]   # same key order too (it reaches the trade order)
    assert latest_targets(panel, p) == old[-1]
    assert sum(1 for t in old if any(s in p["pool"] for s in t)) > 20   # the swing slots are really exercised


# ---- features() memo on the panel (performance scan P7, Dec 24) ----

def test_features_memo_gives_the_same_signals_once_per_settings(panel, monkeypatch):
    p = config.strategies()["steady"]
    calls = []
    real = strategies._features
    monkeypatch.setattr(strategies, "_features", lambda pan, q: calls.append(1) or real(pan, q))
    fresh = Panel(open=panel.open, high=panel.high, low=panel.low, close=panel.close, volume=panel.volume)
    a = strategies.features(fresh, p)
    b = strategies.features(fresh, {**p, "type": "momentum", "top_n": 99})   # settings features() doesn't read
    assert len(calls) == 1 and a.keys() == b.keys()
    want = real(panel, p)
    for k, v in want.items():
        if v is None:
            assert a[k] is None
        else:
            pd.testing.assert_series_equal(a[k], v) if isinstance(v, pd.Series) else pd.testing.assert_frame_equal(a[k], v)
    a["extra"] = 1   # the result dict is the caller's own
    assert "extra" not in strategies.features(fresh, p)
    strategies.features(fresh, {**p, "trend_sma": p["trend_sma"] + 1})   # a setting it reads: computed again
    assert len(calls) == 2
    for k in range(strategies._FEATURE_MEMO + 3):   # a backtest sweep: only the latest few are kept
        strategies.features(fresh, {**p, "skip_days": 100 + k})
    assert len(fresh._cached(("features",), dict)) == strategies._FEATURE_MEMO
    # A swapped close frame (another history) never reuses the old signals.
    other = Panel(open=panel.open, high=panel.high, low=panel.low, close=panel.close.iloc[:-5], volume=panel.volume.iloc[:-5])
    assert len(strategies.features(other, p)["mom"]) == len(panel.dates) - 5
