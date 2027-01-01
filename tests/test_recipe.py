import json

from arena import config, season
from arena.broker import Account
from arena.strategies import apply_exits, band_for, check_recipe, describe_recipe

import dry_run  # noqa: E402

R = {"type": "recipe", "holdings": {"AAPL": 0.5, "SPY": 0.3}, "rebalance": "monthly", "trailing_stop": 0.15}


def test_valid_recipe_and_readback():
    assert check_recipe(R, config.universe()) == []
    text = describe_recipe(R)
    assert "50% AAPL" in text and "20% cash" in text and "15%" in text
    assert "\u2014" not in text  # no em dashes in user-facing text


def test_recipe_rejects_bad_input():
    bad = {"type": "recipe", "holdings": {"NOPE": 0.7, "SPY": 0.5}, "rebalance": "hourly", "trailing_stop": 0}
    no_margin = {"allow_options": False, "allow_margin": False, "max_gross": 1.0}
    assert len(check_recipe(bad, config.universe(), no_margin)) == 4
    # The League allows borrowing since Dec 24 (owner decision): 120% is fine there, the rest is still wrong.
    assert len(check_recipe(bad, config.universe())) == 3


def test_rebalance_schedule():
    assert band_for(R, "2027-02-01", "2027-01-29") == 0.01   # new month
    assert band_for(R, "2027-02-02", "2027-02-01") == 1.0    # same month: hold
    assert band_for({**R, "rebalance": "never"}, "2027-02-01", "2027-01-29") == 1.0
    assert band_for({"rebalance_band": 0.07}, "2027-02-02", "2027-02-01") == 0.07  # bots unchanged


def test_stopped_holding_stays_out():
    a = Account(100000)
    a.s["stopped"]["AAPL"] = "2027-01-10"
    t = apply_exits(dict(R["holdings"]), a.s, R)
    assert "AAPL" not in t and "SPY" in t
    a.s["stopped"].clear()                      # cooldown over: still out
    assert "AAPL" not in apply_exits(dict(R["holdings"]), a.s, R)


def test_family_league_matches_season_1_and_is_private():
    fam, s1 = season.load("family-league"), season.load("season-1")
    assert (fam["start"], fam["end"], fam["starting_cash"]) == (s1["start"], s1["end"], s1["starting_cash"])
    assert season.is_public(fam) and fam["roster_file"] == "config/league_roster.json" and "roster_secret" not in fam
    # The public file holds only the benchmark: no nicknames, no recipes.
    import json
    raw = json.loads((season.SEASON_DIR / "family-league.json").read_text())
    assert list(raw["competitors"]) == ["sp500"]


ROSTER = {"competitors": {"p01": {"name": "Test Pilot", "goal": None,
          "params": {"type": "recipe", "holdings": {"AAPL": 0.5, "SPY": 0.5}, "rebalance": "monthly", "trailing_stop": 1.0}}}}


def test_private_roster_from_secret(monkeypatch, tmp_path):
    import json
    import pytest
    from arena import site, store
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(json.dumps(ROSTER)))
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    fam = season.load("family-league")
    c = fam["competitors"]["p01"]
    assert c["owner"] == "family" and c.get("color_slot") is None
    assert check_recipe(season.strategy_params(c), config.universe()) == []
    out = site.build({"seasons": [{"id": "family-league", "competitors": {"p01": {}}}], "warnings": []})
    fam = next(s for s in out["seasons"] if s["id"] == "family-league")       # public Family tab (owner, Dec 21)
    p01 = next(c for c in fam["competitors"] if c["id"] == "p01")
    assert p01["name"] == "Test Pilot" and "50% AAPL" in p01["recipe"]       # nickname and plain-English recipe only
    assert "params" not in p01 and "holdings" not in json.dumps(p01)
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(json.dumps({"competitors": {"grandpa": ROSTER["competitors"]["p01"]}})))
    with pytest.raises(ValueError):          # a non-opaque id is refused...
        season.private_roster({"roster_file": "config/league_roster.json"})
    fam = season.load("family-league")       # ...and the season loads without those players rather than crashing
    assert fam.get("roster_error") == "ValueError" and "grandpa" not in fam["competitors"]


def test_claude_pick_validates_and_falls_back():
    from datetime import date, timedelta
    from arena import claude_pick
    p = config.strategies()["claude"]
    pick = claude_pick.load()
    assert claude_pick.problems(pick, p) == []
    as_of = date.fromisoformat(pick["as_of"])
    assert claude_pick.targets(p, as_of) == pick["targets"]
    assert claude_pick.fresh(p, as_of + timedelta(days=30)) is None   # stale: the tick holds what it has
    assert claude_pick.targets(p, as_of + timedelta(days=30)) == {"SPY": 0.99}   # first-day fallback only
    assert claude_pick.problems({"targets": {"NOPE": 0.5, "SPY": 0.9}, "reasoning": "x"}, p)


def test_malformed_claude_pick_falls_back_instead_of_crashing(monkeypatch):
    """A null or text weight used to raise TypeError, and the tick calls targets() outside any try, so every tick
    crashed. Now it is reported as a problem and the bot holds what it has, like a missing or stale pick."""
    from datetime import date
    from arena import claude_pick
    p = config.strategies()["claude"]
    good = claude_pick.load()
    for bad_targets in ({**good["targets"], "SPY": None}, {**good["targets"], "SPY": "0.3"}, ["SPY"],
                        {**good["targets"], "SPY": float("nan")}, {**good["targets"], "SPY": True}):
        pick = {**good, "targets": bad_targets}
        assert claude_pick.problems(pick, p), bad_targets
        monkeypatch.setattr(claude_pick, "load", lambda pick=pick: pick)
        assert claude_pick.fresh(p, date.fromisoformat(good["as_of"])) is None
        assert claude_pick.targets(p, date.fromisoformat(good["as_of"])) == {"SPY": 0.99}
    for broken in ([], {**good, "as_of": None}, {**good, "as_of": "soon"}):
        monkeypatch.setattr(claude_pick, "load", lambda b=broken: b)
        assert claude_pick.fresh(p) is None
        assert claude_pick.targets(p) == {"SPY": 0.99}


def test_bank_the_goal_keeps_trading_the_extra():
    from arena.strategies import apply_lock_in
    p = {"lock_in": True, "lock_in_buffer": 1.0}
    tgt = {"QQQ": 0.6, "SMH": 0.6}
    assert apply_lock_in(tgt, 100_000, 125_000, p, 100_000) == tgt            # not there yet: unchanged
    out = apply_lock_in(tgt, 150_000, 125_000, p, 160_000)
    assert abs(out["BIL"] - 125_000 / 160_000) < 1e-9                       # goal parked in T-bills
    assert abs(out["QQQ"] - 0.6 * (0.99 - 125_000 / 160_000)) < 1e-9          # extra keeps the strategy's mix


def test_every_competitor_has_a_charter_and_overlap_math():
    import json
    from arena.overlap import overlap
    charters = json.loads((config.CONFIG_DIR / "charters.json").read_text())
    s1 = season.load("season-1")
    for cid in s1["competitors"]:
        assert cid in charters, f"{cid} needs a charter"
    families = [c["family"] for k, c in charters.items() if not k.startswith("_")]
    assert len(families) == len(set(families))   # every bot has its own strategy family
    assert overlap({"SPY": 0.5, "BIL": 0.5}, {"SPY": 0.3, "BIL": 0.7}) == 0.3


def test_rule_bot_settings_inside_written_limits():
    S = config.strategies()
    lim = S["_limits"]
    for bot in ("moonshot", "aggressive", "steady", "cautious"):
        for k, (lo, hi) in ((k, v) for k, v in lim.items() if isinstance(v, list)):
            if k in S[bot]:
                assert lo <= S[bot][k] <= hi, f"{bot}.{k}={S[bot][k]} outside {lo} to {hi}"


def test_family_monthly_change_waits_for_effective_date(monkeypatch):
    import json
    old = {"type": "recipe", "holdings": {"SPY": 1.0}}
    new = {"type": "recipe", "holdings": {"AAPL": 0.5, "SPY": 0.5}}
    for eff, expect in (("2099-02-01", old), ("2000-02-01", new)):
        roster = {"competitors": {"p01": {"name": "Test Pilot", "params": dict(old), "next": {"effective": eff, "params": new}}}}
        monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(json.dumps(roster)))
        assert season.load("family-league")["competitors"]["p01"]["params"] == expect


def test_purchase_stop_parks_in_spy_until_next_rebalance():
    from arena.broker import Account
    from arena.strategies import apply_exits, park_proceeds
    p = {"type": "recipe", "holdings": {"AAPL": 0.5, "SPY": 0.5}, "rebalance": "monthly", "trailing_stop": 0.15,
         "stop_basis": "purchase", "park_in": "SPY"}
    a = Account(100_000)
    a.trade("AAPL", 500, 100.0, "2027-01-04T10:00:00")
    a.trade("SPY", 100, 500.0, "2027-01-04T10:00:00")
    a.s["peaks"]["AAPL"] = 130.0                     # it ran up first: a trailing stop would sell at 110.5
    assert not a.check_stops({"AAPL": 90.0, "SPY": 500.0}, 0.15, "2027-01-12T10:00:00", basis="purchase")   # only -10% vs purchase
    fills = a.check_stops({"AAPL": 84.0, "SPY": 500.0}, 0.15, "2027-01-13T10:00:00", basis="purchase", skip=("SPY",))
    assert fills and a.qty("AAPL") == 0
    park_proceeds(a, fills, p, {"SPY": 500.0}, "2027-01-13T10:00:00")
    assert a.qty("SPY") > 150                         # the money went into SPY
    jan = apply_exits(dict(p["holdings"]), a.s, p, "2027-01-14")
    assert "AAPL" not in jan and abs(jan["SPY"] - 1.0) < 1e-9
    feb = apply_exits(dict(p["holdings"]), a.s, p, "2027-02-01")
    assert feb == p["holdings"]                       # back to the recipe at the monthly rebalance


def test_multi_asset_engine_holds_only_uptrends_and_respects_leverage():
    import numpy as np
    import pandas as pd
    from arena.data import Panel
    from arena.strategies import multi_asset_targets
    idx = pd.bdate_range("2024-01-01", periods=260)
    up = np.linspace(100, 160, 260) * (1 + 0.01 * np.sin(np.arange(260)))
    down = np.linspace(100, 60, 260) * (1 + 0.01 * np.cos(np.arange(260)))
    close = pd.DataFrame({"SPY": up, "TLT": down, "BIL": np.full(260, 100.0)}, index=idx)
    panel = Panel(open=close, high=close, low=close, close=close, volume=close * 0 + 1e6)
    t = multi_asset_targets(panel, {"signal": "sma", "assets": ["SPY", "TLT"], "trend_sma": 150, "vol_target": 0.45, "max_gross": 1.95})
    last = t[-1]
    assert "TLT" not in last and last["SPY"] <= 1.95 + 1e-9
    assert sum(v for k, v in last.items() if k != "BIL") <= 1.95 + 1e-9


def test_swing_engine_buys_oversold_uptrend_and_sells_on_bounce():
    import numpy as np
    import pandas as pd
    from arena.data import Panel
    from arena.strategies import swing_targets
    idx = pd.bdate_range("2023-01-02", periods=260)
    px = np.linspace(50, 100, 260)
    px[250:252] = px[249] * np.array([0.93, 0.86])      # sharp 2-day drop in an uptrend
    px[252:] = px[249] * 1.02                             # bounce
    close = pd.DataFrame({"TQQQ": px, "QQQ": np.full(260, 400.0)}, index=idx)
    panel = Panel(open=close, high=close, low=close, close=close, volume=close * 0 + 1e6)
    t = swing_targets(panel, {"pool": ["TQQQ"], "entry_rsi": 10, "exit_rsi": 70, "exit_sma": 5, "trend_sma": 200, "slots": 1, "max_hold": 10, "idle": "QQQ", "max_gross": 1.0})
    assert "TQQQ" not in t[249] and "TQQQ" in t[251]      # buys after the drop
    assert "TQQQ" not in t[253] and t[253].get("QQQ")     # sold on the bounce, back to waiting in QQQ


def test_options_bought_once_held_and_rolled():
    from collections import Counter
    from arena.backtest import Sim
    from arena.data import load_panel
    p = {**config.strategies()["moonshot"], "type": "options_momentum",
         "options": {"premium_frac": 0.15, "otm": 0.0, "dte": 30, "roll_dte": 7, "underlyings": ["TQQQ", "NVDA", "SOXL", "TECL"]}}
    panel = load_panel()
    sim = Sim(panel, p)
    i = list(sim.day).index("2023-03-01")
    acct, curve = sim.run(i, i + 62, 100_000, record_trades=True)
    buys = Counter(t["sym"] for t in acct.s["trades"] if " " in t["sym"] and t["side"] == "BUY")
    assert buys and max(buys.values()) == 1          # each option bought once, never topped up daily
    assert len(buys) >= 2                             # rolled into a new option before expiry
    assert min(c[1] for c in curve) > 0


def test_moonshot_leaves_margin_headroom():
    from arena.broker import margin_reqs
    from arena.data import load_panel
    from arena.strategies import target_series
    p = config.strategies()["moonshot"]
    cap = p["options"]["max_margin_use"]
    for t in target_series(load_panel(), p)[-300:]:
        used = sum(w * margin_reqs(k)[0] for k, w in t.items() if not k.startswith("_"))
        assert used <= cap + 1e-6


def test_recipe_verdict_names_the_tradeoff():
    from arena.recipe import verdict
    rows = {"recipe": {"median": 110000, "p10": 82000, "p90": 135000},
            "S&P 500": {"median": 103000, "p10": 95000}, "Nasdaq": {"median": 104000, "p10": 93000},
            "Gold": {"median": 102000, "p10": 94000}}
    v = verdict(rows)
    assert "beat all three" in v and "bad quarter" in v
    rows["recipe"].update(median=101000, p10=96000)
    v = verdict(rows)
    assert "simply owning Nasdaq did better" in v and "gentler" not in v


def test_league_overlap_flags_near_copies():
    from arena.recipe import similar_players
    roster = {"A": {"QQQ": 0.5, "SPY": 0.5}, "B": {"GLD": 1.0}}
    hits = similar_players({"QQQ": 0.6, "SPY": 0.3, "BIL": 0.1}, roster)
    assert hits == [("A", 0.8)]
    assert similar_players({"BTC-USD": 1.0}, roster) == []


def test_readback_uses_plain_names():
    from arena.recipe import plain_names
    assert plain_names("40% DIS, 10% BTC-USD") == "40% Disney (DIS), 10% Bitcoin (BTC-USD)"


def test_new_account_buys_a_fresh_option_not_the_old_pick():
    from datetime import date
    from arena.broker import Account
    from arena.options import align_with_held, parse
    o = {"otm": 0.15, "dte": 30}
    old = {"SPY": 0.4, "NUGT 2027-01-08 C 146": 0.5, "_roll": False}       # picked weeks ago when NUGT was ~127
    t = align_with_held(old, Account(100_000), {"NUGT": 105.0}, date(2026, 12, 21), o)
    opt = [k for k in t if " " in k]
    u, exp, kind, k = parse(opt[0])
    assert u == "NUGT" and 118 <= k <= 124 and exp >= date(2027, 1, 20) and t["_roll"] is True and t[opt[0]] == 0.5


def test_recipe_reads_roster_and_recipe_from_files(tmp_path, monkeypatch, capsys):
    """Family text goes in a file, never into a shell command: a quote in a nickname can't break out (review, Dec 22)."""
    from arena import recipe
    seen = {}
    monkeypatch.setattr(recipe, "report", lambda p: seen.setdefault("p", p) and {"readback": "ok", "problems": []})
    roster = tmp_path / "roster.json"
    roster.write_text(json.dumps({"Ma's \"Wild\" Pick'; rm -rf /": {"QQQ": 0.5, "SPY": 0.5}}))
    rec = tmp_path / "recipe.json"
    rec.write_text(json.dumps({"type": "recipe", "holdings": {"QQQ": 0.6, "SPY": 0.4}}))
    recipe.main(["--json-file", str(rec), "--roster-file", str(roster)])
    out = capsys.readouterr().out
    assert seen["p"]["holdings"] == {"QQQ": 0.6, "SPY": 0.4}
    assert "SIMILAR: Ma's \"Wild\" Pick'; rm -rf / overlaps 90%" in out and "READBACK: ok" in out
    recipe.main(["--json", rec.read_text(), "--roster", roster.read_text()])   # the inline form still works
    assert "overlaps 90%" in capsys.readouterr().out


def test_a_holding_with_weeks_of_history_gives_a_note_not_a_crash(monkeypatch):
    """Jan 1: a stock listed in late 2026 (ANT) left no whole three-month window and the backtest crashed."""
    import copy
    from arena import recipe
    from arena.data import load_panel
    panel = copy.copy(load_panel())     # a copy: the cached panel other tests use stays untouched
    panel.close = panel.close.copy()
    young = panel.close["QQQ"].copy()
    young[young.index < panel.dates[-20]] = float("nan")
    panel.close["QQQ"] = young          # pretend QQQ only started trading 20 days ago
    monkeypatch.setattr(recipe, "load_panel", lambda *a, **k: panel)
    r = recipe.report({"type": "recipe", "holdings": {"QQQ": 0.5, "SPY": 0.5}, "rebalance": "never"})
    assert "backtest" not in r and "Not enough history" in r["note"] and "QQQ" in r["note"]
