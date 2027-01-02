"""Display-only additions of Dec 22: Claude's Pick diary (P-20261222-1), Moonshot's options bet line
(P-20261222-2) and the coin-flip odds on the Learn card (P-20261222-3)."""
import random
from datetime import datetime

import pytest

from arena import calendar as cal, coinflip, insights
from arena.strategies import apply_bold_sizing, bold_fraction

P = {"options": {"premium_frac": 0.5, "bold": {"ref": 4.0, "power": 0.5, "min": 0.1, "max": 0.8}}}
OPT = "QXA 2027-02-05 C 150"


# ---------------------------------------------------------------- the diary

def _pick():
    return {"as_of": "2027-01-05", "reasoning": "Newest.", "targets": {"SPY": 0.6, "BIL": 0.2},
            "history": [{"as_of": "2026-12-30", "reasoning": "Before the race.", "targets": {"SPY": 1.0}},
                        {"as_of": "2027-01-01", "reasoning": "First night.", "targets": {"SPY": 0.5, "QQQ": 0.5}},
                        {"as_of": "2027-01-04", "reasoning": "Second night.", "targets": {"SPY": 0.5, "QQQ": 0.0}},
                        {"as_of": "2027-01-05", "reasoning": "Older copy of tonight.", "targets": {"SPY": 1.0}}]}


EQ = [{"t": "2027-01-04T09:45:00-05:00", "after_tax": 100_100.0},     # the race starts Mon Jan 4
      {"t": "2027-01-04T16:00:00-05:00", "after_tax": 101_000.0},
      {"t": "2027-01-04T21:00:00-05:00", "after_tax": 101_200.0},     # evening mark: the next day's base
      {"t": "2027-01-05T12:00:00-05:00", "after_tax": 100_000.0},
      {"t": "2027-01-05T16:00:00-05:00", "after_tax": 99_176.0}]
SP = [{"t": "2027-01-04T16:00:00-05:00", "after_tax": 100_500.0}, {"t": "2027-01-05T16:00:00-05:00", "after_tax": 100_299.0}]


def test_diary_is_newest_first_with_next_day_results_and_skips_picks_before_the_race():
    now = datetime(2027, 1, 5, 18, 0, tzinfo=cal.ET)
    d = insights.pick_diary(_pick(), EQ, 100_000.0, SP, now=now)
    assert [r["d"] for r in d] == ["2027-01-05", "2027-01-04", "2027-01-01"]     # Dec 30's pick traded before the race
    newest, mon, fri = d
    assert newest["why"] == "Newest." and newest["w"] == {"SPY": 0.6, "BIL": 0.2}  # the current pick wins a tie
    assert newest["day"] == "2027-01-06" and newest["chg"] is None and newest["sp"] is None   # not known yet
    assert mon["day"] == "2027-01-05" and mon["w"] == {"SPY": 0.5}                 # zero weights left out
    assert mon["chg"] == round(99_176 / 101_200 - 1, 5) and mon["sp"] == round(100_299 / 100_500 - 1, 5)
    assert fri["day"] == "2027-01-04" and fri["chg"] == round(101_000 / 100_000 - 1, 5)  # first day: from the start


def test_diary_day_is_not_known_until_the_close():
    during = datetime(2027, 1, 5, 12, 30, tzinfo=cal.ET)
    assert insights.day_move(EQ, datetime(2027, 1, 5).date(), 100_000.0, during) is None
    assert insights.pick_diary({"as_of": "2027-01-04", "reasoning": "x", "targets": {"SPY": 1}}, EQ, 100_000.0,
                               now=during)[0]["chg"] is None


def test_site_puts_the_diary_in_claudes_own_file(tmp_path, monkeypatch):
    from arena import claude_pick, site, store
    monkeypatch.setattr(claude_pick, "load", _pick)
    monkeypatch.setattr(store, "read_jsonl", lambda sid, cid, kind: SP if cid == "sp500" else [])
    season = {"id": "s", "competitors": {"claude": {"strategy": "claude"}, "sp500": {"strategy": "sp500", "benchmark": True}}}
    rows = site._pick_diary(season, EQ, 100_000.0)
    assert rows and rows[0]["d"] == "2027-01-05" and "sp" in rows[0]


# ---------------------------------------------------------------- Moonshot's options bet

def test_bet_uses_the_trading_formula_at_the_value_before_each_buy():
    trades = [{"time": "2027-01-04T09:45:00-05:00", "sym": OPT, "side": "BUY", "qty": 1000, "price": 60.0},
              {"time": "2027-01-04T09:45:00-05:00", "sym": "QXB", "side": "BUY", "qty": 10, "price": 5.0},
              {"time": "2027-02-01T09:45:00-05:00", "sym": OPT, "side": "SELL", "qty": 1000, "price": 1.0},
              {"time": "2027-02-01T09:45:00-05:00", "sym": "QXA 2027-03-05 C 150", "side": "BUY", "qty": 100, "price": 400.0}]
    eq = [{"t": "2027-01-04T09:45:00-05:00", "after_tax": 99_000.0, "equity": 99_500.0},
          {"t": "2027-01-29T16:00:00-05:00", "after_tax": 400_000.0, "equity": 410_000.0}]
    bets = insights.option_bets(P, trades, eq, 100_000.0, 1_000_000)
    assert [t["sym"] for t, _, _ in bets] == [OPT, "QXA 2027-03-05 C 150"]
    (_, f1, s1), (_, f2, s2) = bets
    assert f1 == round(bold_fraction(P["options"], 100_000.0, 1_000_000), 4) == 0.75   # first buy: the starting cash
    assert s1 == 0.6                                                                    # it spent $60,000 of $100,000
    assert f2 == round(bold_fraction(P["options"], 400_000.0, 1_000_000), 4)           # after-tax value before the roll
    assert s2 == round(40_000 / 410_000, 4)


def test_bold_fraction_is_what_the_trading_step_applies():
    for value in (20_000, 100_000, 300_000, 700_000, 950_000):
        out = apply_bold_sizing({"QXA": 0.5, OPT: 0.5, "_roll": True}, value, 1_000_000, P)
        assert out[OPT] == pytest.approx(bold_fraction(P["options"], value, 1_000_000))


def test_bet_words_far_middle_near_and_the_spending_cut():
    far = insights.bet_words(0.75, 1_000_000, 0.1, short=True)
    assert far == "Options bet: 75% of its money (far from the goal, so it bets big)."
    assert "sized to how far it is from the goal" in insights.bet_words(0.3, 1_000_000, 0.1, short=True)
    assert "close to the goal" in insights.bet_words(0.1, 1_000_000, 0.1, short=True)
    long = insights.bet_words(0.75, 1_000_000, 0.1)
    assert long == ("Options bet: 75% of its money, because it's far from its $1,000,000 goal; "
                    "the bet shrinks as it gets closer, never under 10%.")
    assert "It spent 60%" in insights.bet_words(0.75, 1_000_000, 0.1, short=True, spent=0.6)
    assert "spent" not in insights.bet_words(0.75, 1_000_000, 0.1, spent=0.74)
    assert "\u2014" not in long + far


def test_moonshot_insight_line_carries_the_bet(monkeypatch):
    from datetime import date
    monkeypatch.setattr(insights, "_today_et", lambda: date(2027, 1, 5))
    monkeypatch.setattr(insights, "_momentum_lines", lambda p, label: [])
    st = {"cash": 0.0, "lots": {OPT: [{"qty": 1000, "cost": 60.0}]}, "last_prices": {"QXA": 100.0, OPT: 50.0}}
    trades = [{"time": "2027-01-04T09:45:00-05:00", "sym": OPT, "side": "BUY", "qty": 1000, "price": 60.0}]
    line = insights._bet_line(P, st, 1_000_000, insights.option_bets(P, trades, [], 100_000.0, 1_000_000))
    assert line.startswith("Options bet: 75% of its money when it bought this option on Jan 4, because it's far")
    lines = insights._moonshot(P, st, {OPT: 1000}, line)
    assert lines[0].endswith(line)
    none = insights._bet_line(P, {"cash": 900_000.0, "lots": {}, "last_prices": {}}, 1_000_000, [])
    assert none.startswith("Next options bet: 10% of its money")


# ---------------------------------------------------------------- the coin-flip odds

def test_fair_coin_gives_start_over_goal_for_any_plan():
    assert coinflip.timid_odds(0.5) == pytest.approx(0.1)
    assert coinflip.bold_odds(0.5) == pytest.approx(0.1, abs=1e-9)
    assert coinflip.odds(0.5, lambda x: 1) == pytest.approx(0.1, abs=1e-6)
    assert coinflip.fair_flips() == 900


def test_unfair_coin_timid_formula_matches_the_solver_and_bold_wins():
    for p in (0.45, 0.48):
        assert coinflip.odds(p, lambda x: 1) == pytest.approx(coinflip.timid_odds(p), rel=1e-6)
        assert coinflip.bold_odds(p) > 100 * coinflip.timid_odds(p)
    L = coinflip.lesson()
    assert L["timid"] == pytest.approx(0.00041, abs=5e-6) and L["bold"] == pytest.approx(0.086, abs=5e-4)
    # Bold play from $10 at 48%: 10 -> 20 -> 40 -> 80, then 80 -> 100 or 60, 60 -> 100 or 20. Solve that chain by hand.
    p, q = 0.48, 0.52
    # f20 = p*f40, f40 = p*f80, f80 = p + q*f60, f60 = p + q*f20
    f20 = p ** 3 * (1 + q) / (1 - p * p * q * q)
    assert coinflip.bold_odds(p) == pytest.approx(p * f20, rel=1e-9)


def test_simulation_agrees_with_the_exact_bold_odds():
    rng, wins, n = random.Random(7), 0, 40_000
    for _ in range(n):
        x = 10
        while 0 < x < 100:
            s = min(x, 100 - x)
            x += s if rng.random() < 0.48 else -s
        wins += x >= 100
    assert wins / n == pytest.approx(coinflip.bold_odds(0.48), abs=0.006)


def test_option_bought_before_bold_play_is_described_by_its_old_fixed_share():
    """Moonshot's Dec 21 option was bought under the old fixed 60% share; bold sizing began Dec 22. The page must
    say what it spent and why, not a bold-play share it wasn't using."""
    from arena import insights
    p = {"options": {"premium_frac": 0.6, "bold": {"ref": 4.0, "power": 0.5, "min": 0.1, "max": 0.8}}}
    trades = [{"time": "2026-12-21T09:52:00-05:00", "side": "buy", "sym": "QX 2027-01-08 C 146", "qty": 600, "price": 100.05}]
    bets = insights.option_bets(p, trades, [], 100000.0, 1_000_000)
    assert bets and bets[0][0].get("_pre_bold") and abs(bets[0][2] - 0.6003) < 1e-3
    line = insights.pre_bold_words(bets[0][2])
    assert "60%" in line and "before bold play started on Dec 22" in line and "borrowed" not in line
    later = insights.option_bets(p, [{**trades[0], "time": "2026-12-23T09:52:00-05:00"}], [], 100000.0, 1_000_000)
    assert not later[0][0].get("_pre_bold")
