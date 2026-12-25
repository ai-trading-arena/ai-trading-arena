"""Full legal trading for The League, tier 1 (owner decision Dec 24): margin, shorts and bought calls and puts.

Simulation only: every test below runs on the simulated Account. Synthetic prices, no network."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from arena import config, entries, options as opt, replay, step
from arena.backtest import Sim
from arena.broker import Account, short_reqs
from arena.data import Panel
from arena.strategies import check_recipe, describe_recipe, league_rules, target_series

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402

OLD = {"type": "recipe", "holdings": {"AAPL": 0.5, "SPY": 0.3}, "rebalance": "monthly", "trailing_stop": 0.15}
CALLS = {"under": "NVDA", "kind": "call", "otm": 0.2, "months": 2, "weight": 0.1, "roll": "expiry"}


def _panel(prices: dict, days: int = 260, start: str = "2025-01-02") -> Panel:
    idx = pd.bdate_range(start, periods=days)
    close = pd.DataFrame({k: (v(np.arange(days)) if callable(v) else np.full(days, float(v))) for k, v in prices.items()},
                         index=idx)
    return Panel(open=close, high=close, low=close, close=close, volume=close * 0 + 1e7)


# ---------------------------------------------------------------- old recipes behave exactly as before
def test_old_recipe_unchanged_targets_fingerprint_and_backtest():
    panel = _panel({"AAPL": lambda i: 100 + i * 0.1, "SPY": 400, "QQQ": 300, "GLD": 180, "BIL": 91})
    assert all(t == OLD["holdings"] for t in target_series(panel, OLD))
    # The entries-close record stores this hash for each player (arena/entries.py, unchanged): it must not move.
    assert entries.fingerprint(OLD) == entries.fingerprint(json.loads(json.dumps(OLD)))
    assert entries.fingerprint(OLD) == "c4ce2c0b4e232dd0"
    a1, c1 = Sim(panel, OLD).run(20, 200, 100000, record_trades=True)
    a2, c2 = Sim(panel, OLD, league_rules()).run(20, 200, 100000, record_trades=True)
    assert c1 == c2 and a1.s["trades"] == a2.s["trades"]
    assert "shorts" not in a2.s and "borrow_fee" not in a2.s["costs"]   # saved accounts look exactly as before
    assert check_recipe(OLD, config.universe()) == []
    assert describe_recipe(OLD) == ("Buys at the opening bell: 50% AAPL, 30% SPY, 20% cash. Every month it trades "
                                    "back to those percentages. If any holding falls 15% below its highest price, it "
                                    "sells that holding and stays out for the rest of the season.")


def test_league_seasons_open_with_the_bots_margin_limits():
    for sid in ("family-league", "family-practice"):
        r = json.loads((config.CONFIG_DIR / "seasons" / f"{sid}.json").read_text())["rules"]
        assert r["allow_options"] is r["allow_margin"] is r["allow_short"] is r["options_paid_in_cash"] is True
        assert r["max_gross"] == 2.0
    m = config.arena()["margin"]
    assert (m["initial_req"], m["maint_req"], m["short_maint_req"]) == (0.5, 0.25, 0.3)
    # Bot seasons never short.
    s1 = json.loads((config.CONFIG_DIR / "seasons" / "season-1.json").read_text())["rules"]
    assert "allow_short" not in s1
    assert step.apply_season_rules({"SPY": 1.0, "TSLA": -0.2}, s1) == {"SPY": 1.0}


# ---------------------------------------------------------------- margin
def test_margin_recipe_borrows_and_pays_interest():
    panel = _panel({"SPY": 100, "BIL": 91})
    acct, curve = Sim(panel, {"type": "recipe", "holdings": {"SPY": 1.5}}, league_rules()).run(1, 31, 100000)
    assert acct.qty("SPY") == pytest.approx(1500, rel=0.01)
    assert acct.borrowed() == pytest.approx(50000, rel=0.02)
    days = (pd.Timestamp(acct.s["last_interest_date"]) - panel.dates[1]).days
    assert acct.s["costs"]["margin_interest"] == pytest.approx(50000 * 0.0725 * days / 360, rel=0.03)


def test_margin_call_force_sells():
    a = Account(100000)
    a.trade("SPY", 1500, 100, "2027-01-04T10:00:00", "entry", slip=0.0)
    assert a.cash == pytest.approx(-50000)
    assert not a.enforce_margin({"SPY": 60}, "2027-01-05T10:00:00")      # equity 40k, needs 22.5k: fine
    fills = a.enforce_margin({"SPY": 40}, "2027-01-06T10:00:00")          # equity 10k, needs 15k: margin call
    assert fills and all(f["reason"] == "margin call" and f["side"] == "SELL" for f in fills)
    assert a.s["margin_calls"] == 1 and a.equity({"SPY": 40}) >= a.maint_requirement({"SPY": 40}) * 1.1


# ---------------------------------------------------------------- shorts
def _short_account(price=200.0, w=-0.2):
    a = Account(100000)
    a.mark({"TSLA": price, "SPY": 400}, "2027-01-04T10:00:00")
    a.rebalance({"TSLA": w}, {"TSLA": price, "SPY": 400}, "2027-01-04T10:00:00", 0.01)
    return a


def test_short_opens_with_reg_t_and_pays_borrow_fee_and_payouts():
    a = _short_account()
    q = a.qty("TSLA")
    assert q == pytest.approx(-100, rel=0.01) and a.positions()["TSLA"] < 0
    assert a.s["trades"][-1]["side"] == "SHORT" and a.s["trades"][-1]["reason"] == "short"
    assert a.cash == pytest.approx(120000, rel=0.001)                   # proceeds in cash, held aside
    assert a.equity() == pytest.approx(100000, rel=0.001)
    assert a.buying_power_used() == pytest.approx(0.5 * 20000, rel=0.01)  # Reg T: 150% = proceeds + 50%
    assert a.borrowed() == 0.0
    a.mark({"TSLA": 200}, "2027-01-14T10:00:00")                         # 10 days later
    assert a.s["costs"]["borrow_fee"] == pytest.approx(20000 * 0.005 * 10 / 360, rel=0.02)
    assert a.s["costs"]["margin_interest"] == 0.0                         # short proceeds aren't a loan
    cash = a.cash
    out = step.payouts(a, {("TSLA", "2027-01-15"): 1.0}, "2027-01-15", "2027-01-15T09:30:00")
    assert out and out[0]["qty"] < 0 and out[0]["amount"] == pytest.approx(-100 * 1.0, rel=0.01)
    assert a.cash == pytest.approx(cash + q * 1.0)
    assert a.s["realized"][-1]["kind"] == "short_payout" and a.s["realized"][-1]["gain"] < 0
    assert not step.payouts(a, {("TSLA", "2027-01-15"): 1.0}, "2027-01-15", "2027-01-15T10:30:00")   # once


def test_short_force_covers_on_maintenance_breach_and_loses_more_than_it_put_in():
    a = _short_account(100.0, -0.9)                                       # 900 shares at $100
    assert a.qty("TSLA") == pytest.approx(-900, rel=0.01)
    assert not a.enforce_margin({"TSLA": 150}, "2027-01-05T10:00:00")     # equity 55k vs 30% of 135k = 40.5k
    fills = a.enforce_margin({"TSLA": 170}, "2027-01-06T10:00:00")        # equity 37k vs 45.9k: margin call
    assert fills and all(f["side"] == "COVER" and f["reason"] == "margin call" for f in fills)
    assert a.s["margin_calls"] == 1
    assert sum(r["gain"] for r in a.s["realized"]) < 0 and all(r["term"] == "ST" for r in a.s["realized"])
    assert replay._stock(a.s, a.s["trades"]) == []


def test_short_requirements_follow_finra_4210():
    assert short_reqs("TSLA", 200) == (0.5, 0.3)
    assert short_reqs("TSLA", 10)[1] == pytest.approx(0.5)                # $5 a share beats 30% under $16.67
    assert short_reqs("TSLA", 4)[1] == pytest.approx(1.0)                 # under $5: 100% (or $2.50 a share)
    assert short_reqs("TSLA", 2)[1] == pytest.approx(1.25)
    assert short_reqs("TQQQ", 50)[1] == pytest.approx(0.9)                # 30% x 3 for a 3x fund


def test_short_cover_books_a_gain_and_replay_adds_up():
    a = _short_account()
    a.mark({"TSLA": 160}, "2027-01-11T10:00:00")
    fills = a.rebalance({}, {"TSLA": 160}, "2027-01-11T10:00:00", 0.01)
    assert [f["side"] for f in fills] == ["COVER"] and fills[0]["reason"] == "cover"
    assert "shorts" not in a.s and a.qty("TSLA") == 0
    r = a.s["realized"][-1]
    assert r["short"] and r["term"] == "ST" and r["gain"] == pytest.approx(100 * 40, rel=0.02)
    assert replay._stock(a.s, a.s["trades"]) == []


def test_long_to_short_and_back_in_one_rebalance():
    a = Account(100000)
    px = {"SPY": 400, "TSLA": 200}
    a.mark(px, "2027-01-04T10:00:00")
    a.rebalance({"TSLA": 0.2, "SPY": 0.5}, px, "2027-01-04T10:00:00", 0.01)
    a.rebalance({"TSLA": -0.2, "SPY": 0.5}, px, "2027-01-05T10:00:00", 0.01)
    assert a.qty("TSLA") == pytest.approx(-100, rel=0.02)
    assert [t["side"] for t in a.s["trades"][-2:]] == ["SELL", "SHORT"]
    a.rebalance({"TSLA": 0.1, "SPY": 0.5}, px, "2027-01-06T10:00:00", 0.01)
    assert a.qty("TSLA") == pytest.approx(50, rel=0.05)
    assert [t["side"] for t in a.s["trades"][-2:]] == ["COVER", "BUY"]
    assert replay._stock(a.s, a.s["trades"]) == []


def test_crypto_and_options_are_never_shorted_and_shorts_share_one_margin_limit():
    a = Account(100000)
    px = {"BTC-USD": 50000, "SPY": 400, "TSLA": 200}
    assert not a.rebalance({"BTC-USD": -0.2}, px, "2027-01-04T10:00:00", 0.01)
    assert not a.open_short("SPY 2027-03-19 C 450", 100, 5.0, "2027-01-04T10:00:00")
    a.rebalance({"SPY": 1.6, "TSLA": -0.8}, px, "2027-01-04T10:00:00", 0.01)   # needs 120%: scaled to 98%
    assert a.buying_power_used(px) <= a.equity(px) * 0.99


def test_short_stop_buys_back_after_a_rise():
    a = _short_account()
    a.mark({"TSLA": 150}, "2027-01-05T10:00:00")                         # new low
    fills = a.check_stops({"TSLA": 180}, 0.15, "2027-01-06T10:00:00")     # 20% above its low
    assert fills and fills[0]["side"] == "COVER" and fills[0]["reason"] == "short stop 15% above its low"
    assert "TSLA" in a.s["stopped"]


# ---------------------------------------------------------------- bought calls and puts
def _opt_panel(days=200):
    return _panel({"NVDA": lambda i: 100 + 20 * np.sin(i / 15), "SPY": lambda i: 400 + i * 0.2, "BIL": 91}, days)


def test_option_recipe_buys_rolls_and_expires_like_moonshot():
    panel = _opt_panel()
    p = {"type": "recipe", "holdings": {"SPY": 0.85}, "option_legs": [{**CALLS, "months": 1}]}
    acct, _ = Sim(panel, p, league_rules()).run(30, 190, 100000, record_trades=True)
    buys = [t for t in acct.s["trades"] if " " in t["sym"] and t["side"] == "BUY"]
    done = [t for t in acct.s["trades"] if " " in t["sym"] and (t["side"] == "EXPIRE" or "expired" in t["reason"])]
    assert len({t["sym"] for t in buys}) >= 4 and len(done) >= 3           # a fresh contract after each expiry
    first = buys[0]
    u, exp, kind, k = opt.parse(first["sym"])
    S = panel.open["NVDA"].iloc[30]
    assert (u, kind) == ("NVDA", "C") and k == opt.round_strike(S * 1.2, S) and exp.weekday() == 4
    assert 28 <= (exp - panel.dates[30].date()).days <= 40
    # Between rolls it is left alone: one buy per contract, no topping up a falling option.
    assert all(sum(1 for b in buys if b["sym"] == s) == 1 for s in {b["sym"] for b in buys})
    assert replay._stock(acct.s, acct.s["trades"]) == []


def test_put_recipe_and_early_roll():
    panel = _opt_panel()
    p = {"type": "recipe", "holdings": {"SPY": 0.9}, "option_legs": [{**CALLS, "kind": "put", "otm": 0.1, "months": 1,
                                                                      "weight": 0.05, "roll": 7}]}
    acct, _ = Sim(panel, p, league_rules()).run(30, 190, 100000, record_trades=True)
    buys = [t for t in acct.s["trades"] if " " in t["sym"] and t["side"] == "BUY"]
    u, exp, kind, k = opt.parse(buys[0]["sym"])
    S = panel.open["NVDA"].iloc[30]
    assert kind == "P" and k == opt.round_strike(S * 0.9, S)
    sold = [t for t in acct.s["trades"] if " " in t["sym"] and t["side"] == "SELL" and t["reason"] == "exit"]
    assert sold and all(0 < (opt.parse(t["sym"])[1] - date.fromisoformat(t["time"][:10])).days <= 7 for t in sold)


def test_options_are_paid_in_cash_never_with_borrowed_money():
    a = Account(100000)
    px = {"SPY": 100.0}
    a.trade("SPY", 1500, 100, "2027-01-04T10:00:00", "entry", slip=0.0)   # $50,000 margin loan
    o = "SPY 2027-03-19 C 120"
    px[o] = 2.0
    a.mark(px, "2027-01-04T10:00:00")
    a.rebalance({"SPY": 1.5, o: 0.1}, px, "2027-01-04T10:00:00", 0.01, options_cash_only=True)
    assert a.qty(o) > 0
    assert any(t["reason"] == "sold to pay for an option in cash" for t in a.s["trades"])
    assert a.cash >= -1.0                                                  # loan repaid first, option bought with cash
    b = Account(100000)                                                     # the bots' broker: unchanged
    b.trade("SPY", 1500, 100, "2027-01-04T10:00:00", "entry", slip=0.0)
    b.mark(px, "2027-01-04T10:00:00")
    b.rebalance({"SPY": 1.5, o: 0.1}, px, "2027-01-04T10:00:00", 0.01)
    assert b.cash < -55000 and not any("option in cash" in t["reason"] for t in b.s["trades"])


# ---------------------------------------------------------------- readback and checks
MIX = {"type": "recipe", "holdings": {"SPY": 1.3, "TSLA": -0.2}, "option_legs": [CALLS], "rebalance": "monthly"}


def test_readback_explains_borrowing_shorts_and_options():
    text = describe_recipe(MIX)
    for words in ("130% SPY", "Sells short: 20% TSLA", "borrows about $40,000", "7.25% a year", "margin call",
                  "can lose more than you put in", "borrow fee", "pays the lender", "calls on NVDA worth 10%",
                  "20% above today's price", "about 2 months out", "expire worthless", "paid in cash"):
        assert words in text, words
    assert "\u2014" not in text
    assert "If everything it owns fell about 56% together" in describe_recipe({"type": "recipe", "holdings": {"SPY": 1.5}})


def test_validation_errors_in_plain_words():
    uni = config.universe()
    assert check_recipe(MIX, uni) == []
    bad = {"type": "recipe", "holdings": {"SPY": 1.9, "BTC-USD": -0.1, "TSLA": -0.6},
           "option_legs": [{**CALLS, "side": "sell"}, {**CALLS, "months": 30}], "orders": []}
    errs = " | ".join(check_recipe(bad, uni))
    for words in ("orders", "crypto can't be sold short", "TSLA: a short can be at most 50%",
                  "selling options is not available yet", "months must be from 0.5 to 12",
                  "two call bets on the same stock", "more than 200% of the account", "as margin"):
        assert words in errs, words
    assert check_recipe({**MIX, "option_legs": [{**CALLS, "under": "BTC-USD"}]}, uni)
    old_rules = {"allow_options": False, "allow_margin": False, "max_gross": 1.0}
    errs = check_recipe(MIX, uni, old_rules)
    assert any("does not allow shorts" in e for e in errs) and any("does not allow options" in e for e in errs)


def test_roster_check_accepts_new_recipes_and_never_names_them(monkeypatch, capsys):
    from arena import roster_check
    good = {"name": "Qxowner A", "goal": None, "params": MIX}
    bad = {"name": "Qxowner B", "goal": None, "params": {"type": "recipe", "holdings": {"SPY": 1.0, "ETH-USD": -0.2},
                                                         "option_legs": [{**CALLS, "under": "NOPE"}]}}
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(json.dumps({"competitors": {"p01": good, "p02": bad}})))
    monkeypatch.delenv("PRIVATE_WORDS", raising=False)
    code = roster_check.main([])
    out = capsys.readouterr().out
    assert code == 1 and "p01:" not in out
    assert "p02: 1 short(s) are crypto" in out and "p02: option #1: its stock or fund is not in config/universe.json" in out
    for secret in ("Qxowner", "ETH", "NOPE", "NVDA", "SPY"):
        assert secret not in out


def test_overlap_counts_shorts_on_the_same_side_only():
    from arena.overlap import overlap
    assert overlap({"SPY": 0.5, "TSLA": -0.2}, {"SPY": 0.3, "TSLA": -0.1}) == pytest.approx(0.4)
    assert overlap({"TSLA": 0.2}, {"TSLA": -0.2}) == 0.0


# ---------------------------------------------------------------- the live tick, end to end
def test_live_tick_trades_margin_shorts_and_options(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import dry_run
    roster = {"competitors": {
        "p01": {"name": "Qxowner A", "goal": None, "params": {"type": "recipe", "holdings": {"SPY": 1.5}}},
        "p02": {"name": "Qxowner B", "goal": None, "params": {"type": "recipe", "holdings": {"QQQ": 1.0, "TSLA": -0.2}}},
        "p03": {"name": "Qxowner C", "goal": None, "params": {"type": "recipe", "holdings": {"SPY": 0.8},
                                                                "option_legs": [CALLS]}}}}
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(json.dumps(roster)))
    reports = dry_run.run(str(tmp_path), days=2)
    for r in reports:
        assert not [w for w in r["warnings"] if "stale" not in w], r["warnings"]
    from arena import store
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    st = {cid: json.loads((tmp_path / "seasons" / "family-practice" / "state" / f"{cid}.json").read_text())
          for cid in ("p01", "p02", "p03")}
    assert Account(state=st["p01"]).borrowed() > 40000
    assert Account(state=st["p02"]).qty("TSLA") < 0
    assert any(" " in k and k.startswith("NVDA ") for k in Account(state=st["p03"]).positions())
    for cid, s in st.items():
        assert replay._stock(s, store.read_jsonl("family-practice", cid, "trades")) == [], cid
    summary = json.loads((tmp_path / "site" / "summary.json").read_text())
    fam = next(s for s in summary["seasons"] if s["id"] == "family-practice")
    p02 = next(c for c in fam["competitors"] if c["id"] == "p02")
    assert any(p.get("short") and p["sym"] == "TSLA" and p["qty"] < 0 for p in p02["positions"])
    assert "Sells short: 20% TSLA" in p02["recipe"]
    p01 = next(c for c in fam["competitors"] if c["id"] == "p01")
    assert p01["borrowed"] > 40000
