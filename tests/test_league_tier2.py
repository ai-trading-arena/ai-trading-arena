"""League tier 2 (owner, Dec 29): defined-risk vertical spreads and LEAPS on margin (simulation only)."""
from datetime import date

import pytest

from arena import config, options as opt, replay, strategies
from arena.broker import Account
from arena.roster_check import recipe_problems
from arena.strategies import check_recipe, describe_recipe

WHEN = "2027-01-04T10:00:00"
EXP = date(2027, 2, 19)
FEES = config.arena()["fees"]
PER_LEG = (FEES["option_fee_per_contract"] + FEES["option_reg_fee_per_contract"]) / 100   # a share of one contract

# (name, under, long symbol, short symbol, long price, short price, underlying price)
SPREADS = {
    "bull_call": ("NVDA", "NVDA 2027-02-19 C 140", "NVDA 2027-02-19 C 160", 14.0, 5.0, 150.0),
    "bear_put": ("NVDA", "NVDA 2027-02-19 P 160", "NVDA 2027-02-19 P 140", 13.0, 4.0, 150.0),
    "short_put": ("SPY", "SPY 2027-02-19 P 560", "SPY 2027-02-19 P 580", 3.0, 6.0, 600.0),
    "bear_call": ("SPY", "SPY 2027-02-19 C 640", "SPY 2027-02-19 C 620", 2.0, 5.0, 600.0),
}


def _open(kind: str, budget: float = 5000.0, quotes: dict | None = None):
    u, L, S, pl, ps, spot = SPREADS[kind]
    a = Account(100000)
    px = {u: spot, L: pl, S: ps}
    a.mark(px, WHEN)
    if quotes is not None:
        a.quotes_now = quotes
    fills = a.open_spread(f"{u} {L.split()[2]}", L, S, budget, px, WHEN)
    return a, px, fills


@pytest.mark.parametrize("kind", list(SPREADS))
def test_margin_is_the_maximum_loss(kind):
    a, px, fills = _open(kind)
    assert [f["side"] for f in fills] == ["BUY", "SHORT"]
    sp = a.spreads()[0]
    assert sp["type"] == kind and sp["credit"] == (kind in ("short_put", "bear_call"))
    n = opt.spread_numbers(sp)
    assert n["max_loss"] == pytest.approx(5000, abs=1.0)   # fees included in the budget
    # The requirement is the most it can lose from here, in full: no loan value, no borrowing.
    assert a.maint_requirement(px) == pytest.approx(a.buying_power_used(px))
    assert a.maint_requirement(px) <= n["max_loss"] + 1e-6
    assert a.borrowed(px) == 0.0
    # Its maximum loss came out of the money it can spend.
    assert a.free_cash() == pytest.approx(100000 - n["max_loss"], abs=0.5)
    if sp["credit"]:
        assert a.collateral() == pytest.approx(sp["width"] * sp["qty"])
        assert n["max_gain"] == pytest.approx(-sp["net"] * sp["qty"], abs=0.01)
    else:
        assert a.collateral() == 0.0
        assert n["max_gain"] == pytest.approx((sp["width"] - sp["net"]) * sp["qty"], abs=0.01)


@pytest.mark.parametrize("kind", list(SPREADS))
@pytest.mark.parametrize("where", ["below both", "between", "at the upper strike", "above both"])
def test_settlement_at_expiry(kind, where):
    a, px, _ = _open(kind)
    sp = a.spreads()[0]
    lo, hi = sorted((opt.parse(sp["long"])[3], opt.parse(sp["short"])[3]))
    S = {"below both": lo - 10, "between": (lo + hi) / 2, "at the upper strike": hi, "above both": hi + 10}[where]
    cash0, q = a.cash, sp["qty"]
    opt.settle_expired(a, {opt.parse(sp["long"])[0]: S}, EXP, "2027-02-19T10:00:00")
    assert not a.positions() and not a.spreads() and "shorts" not in a.s and a.collateral() == 0.0
    kind_ = opt.parse(sp["long"])[2]
    iv = (lambda K: max(0.0, S - K)) if kind_ == "C" else (lambda K: max(0.0, K - S))
    value = iv(opt.parse(sp["long"])[3]) - iv(opt.parse(sp["short"])[3])   # each leg at intrinsic value, in cash
    legs_itm = sum(iv(opt.parse(x)[3]) > 0.005 for x in (sp["long"], sp["short"]))
    sec = 0.5 if iv(opt.parse(sp["long"])[3]) > 0.005 else 0.0   # an in-the-money bought leg's settlement pays the SEC fee
    assert a.cash == pytest.approx(cash0 + value * q - legs_itm * PER_LEG * q - sec / 2, abs=0.25 + sec)
    pnl = a.cash - 100000
    n = opt.spread_numbers(sp)
    settle_fees = legs_itm * PER_LEG * q + sec   # settling an in-the-money leg pays its per-contract fees
    assert -n["max_loss"] - settle_fees - 0.5 <= pnl <= n["max_gain"] + 0.5


def test_collateral_reserved_then_released_and_never_spent():
    a, px, _ = _open("short_put", budget=20000)
    held = a.collateral()
    assert held > 20000   # the width x contracts: the player's max loss plus the credit
    # A rebalance asked to buy far more than the free cash can never dip into the collateral.
    px["QQQ"] = 500.0
    a.rebalance({"QQQ": 1.0}, px, "2027-01-05T10:00:00", 0.01)
    assert a.cash >= held - 1e-6 and a.free_cash() >= -1e-6
    assert a.borrowed(px) == 0.0
    # The rebalance never touched either leg.
    assert a.long_qty("SPY 2027-02-19 P 560") > 0 and a.short_qty("SPY 2027-02-19 P 580") > 0
    opt.settle_expired(a, {"SPY": 650.0, "QQQ": 500.0}, EXP, "2027-02-19T10:00:00")
    assert a.collateral() == 0.0 and a.free_cash() == pytest.approx(a.cash)


def test_opens_only_with_a_price_for_every_leg_and_fills_at_ask_and_bid():
    u, L, S, pl, ps, spot = SPREADS["bull_call"]
    a = Account(100000)
    a.mark({u: spot}, WHEN)
    assert a.open_spread("NVDA C", L, S, 5000, {u: spot, L: pl}, WHEN) == []   # no quote for the sold leg
    assert opt.trade_spreads(a, [{"key": "NVDA C", "long": L, "short": S, "weight": 0.05, "hold": False}],
                             {u: spot, S: ps}, WHEN) == []
    assert not a.positions() and not a.spreads()
    a2, _, fills = _open("bull_call", quotes={L: (13.8, 14.2), S: (4.9, 5.1)})
    assert fills[0]["price"] == 14.2 and fills[1]["price"] == 4.9   # buy at the ask, sell at the bid


def test_fees_per_contract_per_leg():
    a, px, fills = _open("bull_call", quotes={"NVDA 2027-02-19 C 140": (13.8, 14.2), "NVDA 2027-02-19 C 160": (4.9, 5.1)})
    buy, sell = fills
    contracts = buy["qty"] / 100
    assert buy["fees"] == pytest.approx(contracts * (FEES["option_fee_per_contract"] + FEES["option_reg_fee_per_contract"]), abs=1e-6)
    sec = sell["qty"] * sell["price"] * FEES["sec_fee_rate"]
    assert sell["fees"] - buy["fees"] == pytest.approx(sec, abs=0.011)   # the sold leg also pays the SEC fee
    # Closing as a unit pays per-contract fees on each leg again.
    n_before = len(a.s["trades"])
    out = a.close_spread(a.spreads()[0], px, "2027-01-06T10:00:00")
    assert [f["side"] for f in out] == ["COVER", "SELL"] and len(a.s["trades"]) == n_before + 2
    assert all(f["fees"] >= contracts * FEES["option_fee_per_contract"] for f in out)
    assert not a.spreads() and not a.positions()


def test_ledger_replays_and_taxes_count_both_legs():
    a, px, _ = _open("short_put")
    opt.settle_expired(a, {"SPY": 570.0}, EXP, "2027-02-19T10:00:00")
    assert replay._stock({**a.s, "start_cash": 100000}, a.s["trades"]) == []
    gains = [r for r in a.s["realized"] if " " in r["sym"]]
    assert len(gains) == 2 and all(r["term"] == "ST" for r in gains)


def test_a_sold_leg_is_never_left_uncovered():
    a, px, _ = _open("bear_call")
    sp = a.spreads()[0]
    a.trade(sp["long"], -a.long_qty(sp["long"]), px[sp["long"]], WHEN, "test", forced=True)   # the cover vanishes
    a.prune_spreads()
    assert a.short_qty(sp["short"]) == 0 and not a.spreads()


def test_margin_call_closes_spreads_as_units():
    a, px, _ = _open("bull_call")
    a.s["cash"] = -1000.0   # an account that somehow owes more than it has
    a.enforce_margin(px, "2027-01-05T10:00:00")
    assert not a.spreads() and not any(" " in k for k in a.positions())


# ---------------------------------------------------------------- LEAPS on margin
LEAPS = "MSFT 2028-01-21 C 500"


def test_leaps_on_margin_75_percent_and_maintenance_call():
    a = Account(100000)
    px = {"SPY": 600.0, LEAPS: 50.0}
    a.mark(px, WHEN)
    a.s["leaps_margin"] = True
    assert a.reqs(LEAPS, WHEN) == (0.75, 0.75)
    assert a.reqs("MSFT 2027-03-19 C 500", WHEN) == (1.0, 1.0)   # 9 months or less: no loan value
    a.rebalance({LEAPS: 1.3}, px, WHEN, 0.01, options_cash_only=True)   # more than the cash: a quarter on margin
    lv = a.long_qty(LEAPS) * 50.0
    assert lv == pytest.approx(130000, rel=0.02)
    assert 0 < a.borrowed(px) <= 0.25 * lv   # the LEAPS loan: at most a quarter of its cost
    assert a.maint_requirement(px) == pytest.approx(lv * 0.75)
    # Without the LEAPS setting the same option is paid in cash only.
    b = Account(100000)
    b.mark(px, WHEN)
    b.rebalance({LEAPS: 1.3}, px, WHEN, 0.01, options_cash_only=True)
    assert b.long_qty(LEAPS) * 50.0 <= 100000 and b.borrowed(px) == 0.0
    # Margin interest accrues on the loan at the usual rate.
    loan = a.borrowed(px)
    a.mark(px, "2027-01-14T10:00:00")
    assert a.s["costs"]["margin_interest"] == pytest.approx(loan * config.arena()["margin"]["annual_rate"] * 10 / 360, rel=1e-6)
    # A fall that leaves the loan above what the account can carry: a margin call sells.
    crash = {"SPY": 300.0, LEAPS: 30.0}   # the loan is now over a quarter of the LEAPS' value
    calls = a.s["margin_calls"]
    a.enforce_margin(crash, "2027-02-01T10:00:00")
    assert a.s["margin_calls"] == calls + 1 and a.equity(crash) >= a.maint_requirement(crash) - 1


def test_leaps_requirement_turns_100_percent_inside_nine_months():
    a = Account(100000)
    a.s["leaps_margin"] = True
    assert a.leaps_ok(LEAPS, "2027-04-01") and not a.leaps_ok(LEAPS, "2027-05-01")


# ---------------------------------------------------------------- recipes: validation, readback, switch-on date
UNI = config.universe()
RR = {"type": "recipe", "holdings": {"SPY": 0.5}, "rebalance": "monthly", "option_legs": [
    {"under": "NVDA", "kind": "call", "otm": 0.0, "months": 2, "weight": 0.05},
    {"under": "NVDA", "kind": "call", "side": "sell", "otm": 0.10, "months": 2},
    {"under": "QQQ", "kind": "put", "side": "sell", "otm": 0.03, "months": 1},
    {"under": "QQQ", "kind": "put", "otm": 0.08, "months": 1, "weight": 0.05},
    {"under": "QQQ", "kind": "call", "otm": 0.05, "months": 1, "weight": 0.03},
    {"under": "MSFT", "kind": "call", "otm": 0.1, "months": 12, "weight": 0.2, "margin": True}]}


def test_tier2_recipe_passes_and_reads_back_in_plain_words():
    assert check_recipe(RR, UNI, on="2027-01-04") == []
    text = describe_recipe(RR)
    for words in ("Bull call spread on NVDA", "Short put spread on QQQ", "defined-risk risk reversal",
                  "held aside in cash, as collateral", "The most it can lose is what it pays, set at 5% of the account",
                  "LEAPS (more than 9 months to go)", "borrow up to a quarter of their cost", "settled in cash"):
        assert words in text, words
    assert "\u2014" not in text   # no em dashes in what players read


def test_switch_on_date(monkeypatch):
    assert strategies.tier2_from() == "2027-01-04"   # owner, Dec 29: "I approve jan 2"
    errs = check_recipe(RR, UNI, on="2027-01-02")
    assert errs == ["selling options (spreads) and LEAPS on margin are available from Jan 4"]
    monkeypatch.setattr(strategies, "TIER2_FROM", "2027-02-01")   # the one line to move
    assert check_recipe(RR, UNI, on="2027-01-04") == ["selling options (spreads) and LEAPS on margin are available from Feb 1"]
    assert check_recipe(RR, UNI, on="2027-02-01") == []
    assert not strategies.tier2_on(date(2027, 1, 29)) and strategies.tier2_on("2027-02-01")
    tier1 = {**RR, "option_legs": [RR["option_legs"][4]]}
    assert check_recipe(tier1, UNI, on="2027-01-04") == []   # tier 1 is unaffected


def test_engine_trades_no_spreads_before_the_switch_on_date():
    a = Account(100000)
    prices = {"NVDA": 150.0, "QQQ": 500.0, "MSFT": 450.0, "SPY": 600.0}
    off = opt.recipe_options({"SPY": 0.5}, a, prices, date(2027, 1, 4), RR["option_legs"], tier2=False)
    assert "_spreads" not in off and "_leaps" not in off
    assert not any(" " in k and k.startswith("NVDA") for k in off)   # neither leg of the spread is bought alone
    on = opt.recipe_options({"SPY": 0.5}, a, prices, date(2027, 1, 4), RR["option_legs"])
    kinds = {opt.spread_type(opt.parse(p["long"])[2], opt.parse(p["long"])[3], opt.parse(p["short"])[3])[0]
             for p in on["_spreads"]}
    assert kinds == {"bull_call", "short_put"} and on["_leaps"] is True


@pytest.mark.parametrize("legs, words", [
    ([{"under": "NVDA", "kind": "call", "side": "sell", "otm": 0.1, "months": 2}], "naked, is not allowed"),
    ([{"under": "NVDA", "kind": "put", "otm": 0.1, "months": 2, "weight": 0.1},
      {"under": "NVDA", "kind": "call", "side": "sell", "otm": 0.1, "months": 2}], "naked, is not allowed"),
    ([{"under": "NVDA", "kind": "call", "otm": 0.0, "months": 2, "weight": 0.1},
      {"under": "AAPL", "kind": "call", "side": "sell", "otm": 0.1, "months": 2}], "naked, is not allowed"),
    ([{"under": "NVDA", "kind": "call", "otm": 0.0, "months": 2, "weight": 0.1},
      {"under": "NVDA", "kind": "call", "side": "sell", "otm": 0.1, "months": 3}], "must end on the same date"),
    ([{"under": "NVDA", "kind": "call", "otm": 0.0, "months": 2, "weight": 0.1},
      {"under": "NVDA", "kind": "call", "side": "sell", "otm": 0.1, "months": 2, "weight": 0.1}], "a sold leg has no weight"),
    ([{"under": "NVDA", "kind": "call", "otm": 0.05, "months": 2, "weight": 0.1},
      {"under": "NVDA", "kind": "call", "side": "sell", "otm": 0.05, "months": 2}], "at least 2% apart"),
    ([{"under": "NVDA", "kind": "call", "otm": 0.1, "months": 6, "weight": 0.1, "margin": True}], "only LEAPS"),
    ([{"under": "NVDA", "kind": "call", "otm": 0.0, "months": 2, "weight": 0.1, "side": "short"}], 'side must be "buy" or "sell"'),
])
def test_refuses_naked_or_mismatched_sold_legs(legs, words, tmp_path):
    p = {"type": "recipe", "holdings": {"SPY": 0.5}, "option_legs": legs}
    errs = " | ".join(check_recipe(p, UNI, on="2027-01-04"))
    assert words in errs, errs
    # The roster check refuses it too, in words with no symbol (its logs are public).
    rules = {"allow_options": True, "allow_crypto": True, "allow_margin": True, "allow_short": True, "max_gross": 2.0}
    probs = recipe_problems(p, UNI, rules, config.HISTORY_DIR, on="2027-01-04")
    assert probs and not any(s in " ".join(probs) for s in ("NVDA", "AAPL"))


def test_card_lines(monkeypatch):
    from arena import site
    a, px, _ = _open("short_put")
    a.mark({"SPY 2027-02-19 C 620": 4.0}, WHEN)
    a.s["lots"]["SPY 2027-02-19 C 620"] = [{"qty": 100.0, "cost": 4.0, "date": WHEN[:10]}]   # a long call too
    out = site.tier2_summary(a)
    line = out["spreads"][0]["text"]
    assert line.startswith("Short put spread on SPY, 560/580, Feb 19: most it can lose $5,000, most it can make $")
    assert "of its cash held aside as collateral" in line
    assert out["risk_reversal"] and "risk reversal" in out["risk_reversal"][0]
    b = Account(100000)
    b.s["leaps_margin"] = True
    b.mark({LEAPS: 50.0, "SPY": 600.0}, WHEN)
    b.s["lots"][LEAPS] = [{"qty": 400.0, "cost": 50.0, "date": WHEN[:10]}]
    b.s["cash"] = -5000.0   # $20,000 of LEAPS with a $5,000 loan
    assert "LEAPS call on MSFT, 500, Jan 21, 2028: worth $20,000, $5,000 of it on margin" in site.tier2_summary(b)["leaps"][0]["text"]
    assert site.tier2_summary(Account(100000)) == {}


# ---------------------------------------------------------------- the live tick, end to end (offline)
SPREADER = {"competitors": {
    "p01": {"name": "Qxowner A", "goal": None, "params": {"type": "recipe", "holdings": {"SPY": 0.5}, "option_legs": [
        {"under": "NVDA", "kind": "call", "otm": 0.0, "months": 1, "weight": 0.1},
        {"under": "NVDA", "kind": "call", "side": "sell", "otm": 0.1, "months": 1}]}},
    "p02": {"name": "Qxowner B", "goal": None, "params": {"type": "recipe", "holdings": {"QQQ": 0.5}, "option_legs": [
        {"under": "QQQ", "kind": "put", "side": "sell", "otm": 0.03, "months": 1},
        {"under": "QQQ", "kind": "put", "otm": 0.08, "months": 1, "weight": 0.1},
        {"under": "QQQ", "kind": "call", "otm": 0.05, "months": 1, "weight": 0.05}]}}}}


def _live_states(tmp_path, monkeypatch, tier2_from="2026-12-21"):
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import dry_run
    from arena import live
    monkeypatch.setattr(strategies, "TIER2_FROM", tier2_from)
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(json.dumps(SPREADER)))
    dry_run.run(str(tmp_path), days=1, monkeypatch=monkeypatch)
    return {cid: Account(state=json.loads((tmp_path / "seasons" / "family-practice" / "state" / f"{cid}.json").read_text()))
            for cid in ("p01", "p02")}


def test_live_tick_opens_spreads_on_real_quotes(tmp_path, monkeypatch):
    from arena import store
    st = _live_states(tmp_path, monkeypatch)
    assert {sp["type"] for sp in st["p01"].spreads()} == {"bull_call"}
    assert {sp["type"] for sp in st["p02"].spreads()} == {"short_put"}
    assert st["p02"].cash >= st["p02"].collateral() > 0
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    for cid, a in st.items():
        rows = store.read_jsonl("family-practice", cid, "trades")
        assert replay._stock(a.s, rows) == [], cid
        legs = [r for r in rows if " " in r["sym"]]
        assert all(r["price"] > 0 for r in legs)


def test_live_tick_trades_no_spread_before_the_switch_on_date(tmp_path, monkeypatch):
    st = _live_states(tmp_path, monkeypatch, tier2_from="2027-01-04")
    assert not st["p01"].spreads() and not st["p02"].spreads()
    assert not any(" " in k and k.startswith("NVDA") for k in st["p01"].positions())


def test_live_tick_needs_a_real_quote_for_every_leg(tmp_path, monkeypatch):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import dry_run
    from arena import live

    def no_high_calls(under, exp_from, exp_to, spot, kind="C"):   # the sold call has no quote anywhere near it
        return {k: v for k, v in dry_run.listed_chain(under, exp_from, exp_to, spot, kind).items()
                if not (kind == "C" and opt.parse(k)[3] > spot * 1.03)}
    real = dry_run.offline_fakes
    monkeypatch.setattr(dry_run, "offline_fakes", lambda *a, **k: {**real(*a, **k), (live, "option_chain"): no_high_calls})
    st = _live_states(tmp_path, monkeypatch)
    assert not st["p01"].spreads() and not any(" " in k for k in st["p01"].positions())
    assert st["p02"].spreads()   # the put spread had its quotes
