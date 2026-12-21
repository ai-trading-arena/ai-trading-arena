"""Season freeze and season-rule enforcement (architecture review, Dec 21).

The money rules (fees, margin, tax, each season's rules, cash, scoring and dates) must not change during a live
season unless the owner approves it with `python -m arena.freeze --approve 'reason'`. These tests never edit the
real config: they copy it to a temp folder and point arena.config at the copy.
"""
import json
import shutil
from datetime import date

import pytest

from arena import config, freeze
from arena.step import apply_season_rules


def test_live_seasons_match_their_approved_settings():
    bad = freeze.problems(date.today())
    assert not bad, "\n".join(bad)


@pytest.fixture
def cfg_copy(tmp_path, monkeypatch):
    shutil.copytree(config.CONFIG_DIR, tmp_path / "config")
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "config")
    return tmp_path / "config"


def _edit(path, fn):
    d = json.loads(path.read_text())
    fn(d)
    path.write_text(json.dumps(d, indent=2))


def test_fee_change_during_practice_run_fails(cfg_copy):
    assert freeze.problems(date(2026, 12, 22)) == []
    _edit(cfg_copy / "arena.json", lambda d: d["fees"].__setitem__("option_fee_per_contract", 0.0))
    bad = freeze.problems(date(2026, 12, 22))
    assert {b.split(":")[0] for b in bad} == {"rehearsal", "family-practice"}   # Season 1 and The League not live yet
    assert all("python -m arena.freeze --approve 'reason'" in b for b in bad)


def test_doc_text_is_not_part_of_the_freeze(cfg_copy):
    _edit(cfg_copy / "arena.json", lambda d: d["fees"].__setitem__("_doc", "reworded"))
    assert freeze.problems(date(2026, 12, 22)) == []


def test_season_rule_change_and_upcoming_window(cfg_copy):
    _edit(cfg_copy / "seasons" / "season-1.json", lambda d: d["rules"].__setitem__("max_gross", 3.0))
    assert freeze.problems(date(2026, 12, 22)) == []          # 13 days before Jan 4: not enforced yet
    bad = freeze.problems(date(2026, 12, 29))                 # within a week of the opening bell
    assert len(bad) == 1 and bad[0].startswith("season-1:") and "seasons/season-1.json" in bad[0]
    assert freeze.problems(date(2027, 4, 10)) == []           # season over


def test_approve_records_reason_and_clears(cfg_copy):
    _edit(cfg_copy / "arena.json", lambda d: d["margin"].__setitem__("annual_rate", 0.08))
    assert freeze.problems(date(2026, 12, 22))
    freeze.approve("owner approved new margin rate", today=date(2026, 12, 22))
    assert freeze.problems(date(2026, 12, 22)) == []
    rec = json.loads((cfg_copy / "frozen.json").read_text())["seasons"]["rehearsal"]
    assert rec["approved"] == "2026-12-22" and rec["reason"] == "owner approved new margin rate"
    with pytest.raises(ValueError):
        freeze.approve("  ")


def test_missing_fingerprint_fails(cfg_copy):
    (cfg_copy / "frozen.json").unlink()
    assert len(freeze.problems(date(2026, 12, 22))) == 2


# ---------------------------------------------------------------- season rules enforced in step.decide

OPT = "NUGT 2027-01-22 C 122"


def test_no_rules_changes_nothing():
    tgt = {"SPY": 1.5, OPT: 0.5, "BTC-USD": 0.3, "_roll": True}
    assert apply_season_rules(tgt, None) == tgt
    assert apply_season_rules(tgt, {"allow_options": True, "allow_crypto": True, "allow_margin": True, "max_gross": 3.0}) == tgt


def test_options_and_crypto_dropped_when_banned():
    crypto = next(s for s, v in config.universe().items() if v["class"] == "crypto")
    tgt = {"SPY": 0.5, OPT: 0.2, crypto: 0.2, "_roll": False}
    out = apply_season_rules(tgt, {"allow_options": False})
    assert OPT not in out and out[crypto] == 0.2 and out["_roll"] is False
    out = apply_season_rules(tgt, {"allow_crypto": False})
    assert crypto not in out and out[OPT] == 0.2
    assert apply_season_rules(tgt, {"allow_options": False, "allow_crypto": False}) == {"SPY": 0.5, "_roll": False}


def test_gross_capped():
    out = apply_season_rules({"SPY": 1.5, "QQQ": 1.5}, {"allow_margin": True, "max_gross": 2.0})
    assert out == pytest.approx({"SPY": 1.0, "QQQ": 1.0})
    out = apply_season_rules({"SPY": 1.2, "QQQ": 0.3}, {"allow_margin": False, "max_gross": 2.0})
    assert sum(out.values()) == pytest.approx(1.0) and out["SPY"] == pytest.approx(0.8)
    assert apply_season_rules({"SPY": 0.6, "QQQ": 0.4}, {"allow_margin": False, "max_gross": 1.0}) == {"SPY": 0.6, "QQQ": 0.4}


def test_decide_enforces_rules_on_trades():
    from arena import step
    from arena.broker import Account
    px = {"SPY": 500.0, "QQQ": 400.0}

    def gross(rules):
        acct = Account(100_000)
        step.decide(acct, {"SPY": 1.2, "QQQ": 0.8}, px, px, "2026-12-22T10:00:00", "2026-12-22", {"type": "momentum"},
                    None, {}, 0.0, rules)
        return sum(acct.market_value(px).values()) / acct.equity(px)

    assert gross(None) > 1.5                                                    # no rules: borrows on margin
    assert gross({"allow_margin": False, "max_gross": 2.0}) == pytest.approx(1.0, abs=0.005)   # fees aside
    assert gross({"allow_margin": True, "max_gross": 1.5}) == pytest.approx(1.5, abs=0.01)
