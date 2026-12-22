"""The weekly 25% rule (CLAUDE.md "Cadence"), checked against config/strategies_week.json."""
import copy

from arena import config, tuning


def test_settings_within_25_percent_of_this_weeks_snapshot():
    snap = tuning.load_snapshot()
    bad = tuning.violations(config.strategies(), snap)
    assert not bad, ("Settings moved more than 25% this week. Shrink the change, or for a backtested structural "
                     "change run `python -m arena.tuning structural <bot> '<changelog text>'`:\n" + "\n".join(bad))


def test_structural_entries_point_at_a_changelog_line():
    assert not tuning.structural_problems(tuning.load_snapshot(), tuning.CHANGELOG.read_text())


def test_sp500_benchmark_never_changes():
    assert tuning.bots(config.strategies())["sp500"] == tuning.load_snapshot()["settings"]["sp500"]


def _snap(strats, structural=()):
    return {"settings": tuning.bots(strats), "structural": list(structural)}


def test_rule_math():
    base = {"x": {"trailing_stop": 0.12, "top_n": 3, "max_gross": 2.0, "band": 0.0, "mom": [21, 63],
                  "options": {"otm": 0.15}, "lock_in": True, "pool": ["SPY"]}}
    snap = _snap(base)
    ok = copy.deepcopy(base)
    ok["x"].update(trailing_stop=0.15, top_n=4, max_gross=1.5, band=0.01, mom=[26, 78], lock_in=False, pool=["QQQ"])
    ok["x"]["options"]["otm"] = 0.18
    assert tuning.violations(ok, snap) == []
    for change in ({"trailing_stop": 0.16}, {"top_n": 5}, {"max_gross": 1.0}, {"band": 0.05}, {"mom": [30, 63]},
                   {"mom": [21]}, {"options": {"otm": 0.2}}, {"new_setting": 1}):
        bad = copy.deepcopy(base)
        bad["x"].update(change)
        assert tuning.violations(bad, snap), change
    big = copy.deepcopy(base)
    big["x"]["trailing_stop"] = 1.0
    assert tuning.violations(big, _snap(base, [{"bot": "x", "date": "2026-12-25", "changelog": "Steady"}])) == []
    assert tuning.violations({**base, "y": {"top_n": 1}}, snap)   # a new bot is structural too


def test_structural_entry_needs_matching_changelog_line():
    log = "## 2026-12-20\n- 2026-12-25: Steady now waits in gold (backtest: +$900 typical).\n"
    good = {"structural": [{"bot": "steady", "date": "2026-12-25", "changelog": "Steady now waits in gold"}]}
    assert tuning.structural_problems(good, log) == []
    for e in ({"bot": "steady", "date": "2026-12-26", "changelog": "Steady now waits in gold"},
              {"bot": "steady", "date": "2026-12-25", "changelog": "something else"},
              {"bot": "steady", "date": "2026-12-25"}):
        assert tuning.structural_problems({"structural": [e]}, log)
