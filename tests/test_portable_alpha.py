"""Research 21: portable alpha (a leveraged S&P 500 slice for market exposure, the rest in an alpha sleeve)."""
import json

import numpy as np
import pandas as pd

from arena import config
from arena.data import Panel
from arena.strategies import band_for, portable_alpha_targets, target_series


def _panel(cols: dict, start: str = "2023-01-02") -> Panel:
    n = len(next(iter(cols.values())))
    idx = pd.bdate_range(start, periods=n)
    close = pd.DataFrame(cols, index=idx)
    return Panel(open=close, high=close, low=close, close=close, volume=close * 0 + 1e6)


def _flat(n: int) -> dict:
    return {s: np.full(n, 100.0) for s in ("SPY", "UPRO", "TLT", "GLD", "BIL", "XLK", "XLE", "SPXU")}


def test_beta_leg_plus_scaled_sleeve_and_t_bills_for_the_rest():
    p = {"beta": {"UPRO": 0.33}, "sleeve": {"type": "buy_hold", "holdings": {"TLT": 0.5, "GLD": 0.49}}}
    t = portable_alpha_targets(_panel(_flat(30)), p)
    d = t[-1]
    assert abs(d["UPRO"] - 0.33) < 1e-9
    assert abs(d["TLT"] - 0.5 * 0.66) < 1e-9 and abs(d["GLD"] - 0.49 * 0.66) < 1e-9
    assert abs(sum(d.values()) - 0.99) < 0.011
    alone = portable_alpha_targets(_panel(_flat(30)), {"beta": {"UPRO": 0.33}})   # no sleeve: the control
    assert set(alone[-1]) == {"UPRO", "BIL"} and abs(alone[-1]["BIL"] - 0.66) < 1e-9


def test_hedge_pairs_the_sleeve_with_an_inverse_fund():
    assert config.sym_info("SPXU").get("inverse") and config.sym_info("SPXU")["leverage"] == 3
    p = {"beta": {"UPRO": 0.33}, "sleeve": {"type": "buy_hold", "holdings": {"XLK": 0.4, "XLE": 0.4}},
         "sleeve_frac": 0.6, "hedge": "SPXU"}
    d = portable_alpha_targets(_panel(_flat(10)), p)[-1]
    risky = 0.8 * 0.6
    assert abs(d["XLK"] + d["XLE"] - risky * 3 / 4) < 1e-9
    assert abs(d["SPXU"] - risky / 4) < 1e-9            # 3x the inverse slice offsets the sector funds' exposure
    assert abs(3 * d["SPXU"] - (d["XLK"] + d["XLE"])) < 1e-9


def test_monthly_book_changes_only_on_a_months_last_close_and_risk_off_swaps_the_beta_leg():
    n = 260
    cols = _flat(n)
    spy = np.full(n, 100.0)
    spy[230:] = 80.0                                    # SPY falls well under its 200-day line mid-month
    cols["SPY"] = spy
    pn = _panel(cols)
    p = {"beta": {"UPRO": 0.33}, "risk_off": {"BIL": 0.33}, "trend_sma": 200, "refresh": "monthly"}
    t = portable_alpha_targets(pn, p)
    d = pn.dates
    assert "UPRO" in t[230]                              # not yet: the book waits for the month's last close
    last = next(i for i in range(230, n - 1) if d[i + 1].month != d[i].month)
    assert "UPRO" in t[last - 1] and "UPRO" not in t[last] and t[last]["BIL"] > 0.98
    for i in range(1, n):
        if t[i] != t[i - 1]:
            assert i + 1 == n or d[i + 1].month != d[i].month   # changes only on a month's last trading day


def test_band_lets_the_book_move_only_on_the_first_day_of_a_period():
    p = {"type": "portable_alpha", "refresh": "monthly", "rebalance_band": 0.02, "drift_band": 0.15}
    assert band_for(p, "2027-02-01", "2027-01-29") == 0.02
    assert band_for(p, "2027-02-02", "2027-02-01") == 0.15
    assert band_for(p, "2027-01-04", None) == 0.02
    w = {**p, "refresh": "weekly"}
    assert band_for(w, "2027-01-11", "2027-01-08") == 0.02 and band_for(w, "2027-01-12", "2027-01-11") == 0.15


def test_research_setting_runs_on_history_inside_season_rules_and_stays_out_of_every_season():
    from arena.broker import margin_reqs
    from arena.data import load_panel
    S = config.strategies()
    p = S["portable_alpha"]
    panel = load_panel()
    t = target_series(panel, p)
    assert len(t) == len(panel.dates) and all(abs(d.get("UPRO", 0) - 0.33) < 1e-9 for d in t[300:])
    assert max(sum(abs(v) for v in d.values()) for d in t) <= 2.0 + 1e-9   # Season 1 gross limit
    assert max(sum(v * margin_reqs(k)[0] for k, v in d.items()) for d in t) <= 0.98   # never at the margin cap
    for f in (config.CONFIG_DIR / "seasons").glob("*.json"):
        comps = json.loads(f.read_text()).get("competitors", {})
        assert not any(c.get("strategy") == "portable_alpha" for c in comps.values()), f.name   # owner decides
    assert "portable_alpha" not in (config.CONFIG_DIR / "rivals.json").read_text()
