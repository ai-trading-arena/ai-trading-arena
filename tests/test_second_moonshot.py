"""Research 18 candidates for a second Moonshot Cup entry: crypto breakout and crash rebound (strategy types)."""
import json

import numpy as np
import pandas as pd

from arena import config
from arena.data import Panel
from arena.strategies import crypto_breakout_targets, rebound_targets, target_series


def _panel(cols: dict, n: int) -> Panel:
    idx = pd.bdate_range("2023-01-02", periods=n)
    close = pd.DataFrame(cols, index=idx)
    return Panel(open=close, high=close, low=close, close=close, volume=close * 0 + 1e6)


def test_crypto_breakout_buys_the_new_high_and_sells_below_the_exit_low():
    n = 80
    px = np.full(n, 100.0)
    px[40:50] = np.linspace(101, 120, 10)      # day 40 closes above every close of the last 20 days
    px[50:55] = 118.0
    px[55:] = 95.0                              # day 55 closes below the lowest close of the last 10 days
    p = {"pool": ["BTC-USD"], "entry_n": 20, "exit_n": 10, "top_n": 1}
    t = crypto_breakout_targets(_panel({"BTC-USD": px}, n), p)
    assert "BTC-USD" not in t[39] and t[39]["BIL"] > 0.98
    assert t[40]["BTC-USD"] > 0.98 and "BTC-USD" in t[54]
    assert "BTC-USD" not in t[55] and t[55]["BIL"] > 0.98
    assert all(sum(v for k, v in d.items()) <= 0.99 + 1e-9 for d in t)   # coins are paid in full: never borrows


def test_crypto_breakout_splits_the_book_between_coins_it_holds():
    n = 60
    a, b = np.full(n, 100.0), np.full(n, 50.0)
    a[30:], b[31:] = 130.0, 70.0
    a[30:] += np.arange(n - 30) * 0.1            # keep making new highs
    b[31:] += np.arange(n - 31) * 0.1
    t = crypto_breakout_targets(_panel({"BTC-USD": a, "ETH-USD": b}, n),
                                {"pool": ["BTC-USD", "ETH-USD"], "entry_n": 20, "exit_n": 10, "top_n": 3})
    assert set(t[30]) == {"BTC-USD"}
    assert abs(t[35]["BTC-USD"] - t[35]["ETH-USD"]) < 1e-9 and sum(t[35].values()) <= 0.99 + 1e-9


def test_rebound_buys_a_crash_below_trend_and_sells_on_the_bounce():
    n = 120
    px = np.full(n, 100.0)
    px[90:100] = np.linspace(95, 60, 10)          # a 40% fall in 10 days, well under the 50-day line
    px[100:103] = 62.0
    px[103:] = 110.0                              # well over +30% from the signal close: take profit
    p = {"pool": ["TQQQ"], "drop_n": 10, "drop": 0.3, "trend_sma": 50, "take_profit": 0.3, "max_hold": 20,
         "slots": 1, "max_gross": 1.0}
    t = rebound_targets(_panel({"TQQQ": px}, n), p)
    first = next(i for i, d in enumerate(t) if "TQQQ" in d)
    assert 95 <= first <= 99
    assert "TQQQ" in t[102] and "TQQQ" not in t[103] and t[103]["BIL"] > 0.98


def test_rebound_ignores_dips_in_an_uptrend_and_respects_max_hold_and_margin():
    n = 160
    px = 50 * 1.02 ** np.arange(n)                # strong uptrend
    px[100:103] = px[99] * np.array([0.9, 0.8, 0.75])   # sharp drop, but still above the 50-day line
    assert px[102] > px[53:103].mean() and px[102] / px[92] - 1 < -0.1
    t = rebound_targets(_panel({"TQQQ": px.copy()}, n), {"pool": ["TQQQ"], "drop_n": 10, "drop": 0.1, "trend_sma": 50,
                                                          "take_profit": 0.3, "max_hold": 20, "slots": 1, "max_gross": 1.0})
    assert not any("TQQQ" in d for d in t[100:105])
    flat = np.full(n, 100.0)
    flat[90:100] = np.linspace(95, 60, 10)
    flat[100:] = 58.0                             # never bounces: sold after max_hold
    t = rebound_targets(_panel({"TQQQ": flat}, n), {"pool": ["TQQQ"], "drop_n": 10, "drop": 0.3, "trend_sma": 50,
                                                     "take_profit": 0.3, "max_hold": 20, "slots": 1, "max_gross": 1.3,
                                                     "max_margin_use": 0.95})
    held = [i for i, d in enumerate(t) if "TQQQ" in d]
    assert held and held[-1] - held[0] <= 20 + 15  # one hold plus at most one fresh crash signal after it
    from arena.broker import margin_reqs
    assert all(d.get("TQQQ", 0) * margin_reqs("TQQQ")[0] <= 0.95 + 1e-9 for d in t)


def test_research_ids_run_on_the_real_history_and_stay_out_of_every_season():
    from arena.data import load_panel
    S = config.strategies()
    panel = load_panel()
    for sid in ("crypto_breakout", "rebound"):
        t = target_series(panel, S[sid])
        assert len(t) == len(panel.dates) and any(set(d) - {"BIL"} for d in t)
    for f in (config.CONFIG_DIR / "seasons").glob("*.json"):
        comps = json.loads(f.read_text()).get("competitors", {})
        assert not any(c.get("strategy") == "rebound" for c in comps.values()), f.name   # rejected (research/18)
    s1 = json.loads((config.CONFIG_DIR / "seasons" / "season-1.json").read_text())["competitors"]
    assert s1["crypto_breakout"]["name"] == "HODL My Beer"   # entered Dec 28 (owner): our 2nd Moonshot Cup bot
