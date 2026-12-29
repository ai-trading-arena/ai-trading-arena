"""Rivalry rule (config/rivals.json "public_delay"): the public site shows our cup bots' holdings and trades as of
an earlier close, while values and returns stay live; house bots, League players and the S&P 500 are never delayed."""
import json
from datetime import datetime

import pytest

from arena import calendar as cal
from arena import public_delay, site, store
from arena.broker import Account

SID = "qxs"
DAY1, DAY2 = "2026-12-28T10:00:00-05:00", "2026-12-29T10:00:00-05:00"


class Dec29(datetime):
    """The site's clock: Tuesday Dec 29, 2026, 11 AM in New York (so the cutoff is Monday Dec 28)."""
    @classmethod
    def now(cls, tz=None):
        t = datetime(2026, 12, 29, 11, 0, tzinfo=cal.ET)
        return t if tz is None else t.astimezone(tz)


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    monkeypatch.setattr(site, "datetime", Dec29)
    monkeypatch.setattr(public_delay, "_close_on", lambda s, cut: {"SPY": 600.0, "QQQ": 500.0}.get(s))
    return tmp_path


def _bot(cid: str, owner: str = "claude", strategy: str = "steady") -> dict:
    """Day 1 buys SPY; day 2 sells half of it and buys QQQ (the moves a rival must not see until day 3)."""
    a = Account(cash=100_000)
    a.trade("SPY", 100, 600.0, DAY1, "entry", slip=0.0)
    store.append(SID, cid, "equity", [{"t": "2026-12-28T16:00:00-05:00", "equity": round(a.equity({"SPY": 600.0}), 2),
                                        "after_tax": round(a.equity({"SPY": 600.0}), 2), "cash": round(a.cash, 2), "tax": 0}])
    store.append(SID, cid, "holdings", [{"d": "2026-12-28", "w": {"SPY": 0.6}}])
    n = len(a.s["trades"])
    a.trade("SPY", -50, 610.0, DAY2, "rebalance", slip=0.0)
    a.trade("QQQ", 40, 500.0, DAY2, "entry", slip=0.0)
    a.s["last_prices"] = {"SPY": 612.0, "QQQ": 505.0}
    a.s["last_targets"] = {"SPY": 0.3, "QQQ": 0.2}
    store.append(SID, cid, "trades", a.s["trades"])
    store.append(SID, cid, "holdings", [{"d": "2026-12-29", "w": {"SPY": 0.3, "QQQ": 0.2}}])
    store.append(SID, cid, "equity", [{"t": "2026-12-29T10:15:00-05:00", "equity": round(a.equity(), 2),
                                        "after_tax": round(a.equity(), 2), "cash": round(a.cash, 2), "tax": 0}])
    store.save_state(SID, cid, a.s)
    assert len(a.s["trades"]) == n + 2
    return {"name": cid.title(), "owner": owner, "strategy": strategy}


def _season(comps: dict) -> dict:
    return {"id": SID, "mode": "rehearsal", "starting_cash": 100_000, "competitors": comps}


def _rule(monkeypatch, bots=("qxcup",)):
    monkeypatch.setattr(public_delay, "settings", lambda cfg=None: {"bots": frozenset(bots), "days": 1})


def test_settings_are_off_unless_set():
    assert public_delay.settings({}) is None
    assert public_delay.settings({"public_delay": {"bots": "cup", "days": 0}}) is None
    assert public_delay.settings({"public_delay": {"bots": "cup", "days": 9}}) is None
    assert public_delay.settings({"public_delay": {"bots": [], "days": 1}}) is None
    cup = public_delay.settings({"buckets": {"qxa": "moonshot", "qxb": "real_money"}, "public_delay": {"bots": "cup", "days": 1}})
    assert cup == {"bots": frozenset({"qxa", "qxb"}), "days": 1}
    assert public_delay.settings({"public_delay": {"bots": ["qxa"], "days": 2}}) == {"bots": frozenset({"qxa"}), "days": 2}


def test_the_checked_in_rule_names_exactly_the_cup_bots():
    from arena import config
    cfg = config.doc("rivals.json")
    rule = public_delay.settings(cfg)
    assert rule and rule["bots"] == frozenset(cfg["buckets"])
    assert not {"cautious", "whale", "sp500"} & rule["bots"]


def test_cutoff_is_the_previous_trading_day_in_new_york():
    at = lambda *a: datetime(*a, tzinfo=cal.ET)
    assert public_delay.cutoff(1, at(2026, 12, 29, 11, 0)) == "2026-12-28"
    assert public_delay.cutoff(1, at(2026, 12, 29, 23, 30)) == "2026-12-28"       # the evening too
    assert public_delay.cutoff(1, at(2027, 1, 4, 9, 45)) == "2026-12-31"          # over New Year's Day and a weekend
    assert public_delay.cutoff(1, at(2027, 1, 2, 12, 0)) == "2026-12-31"          # Saturday: Thursday's close
    assert public_delay.cutoff(2, at(2026, 12, 29, 11, 0)) == "2026-12-24"        # Christmas skipped


def test_a_cup_bot_shows_yesterdays_holdings_and_trades_but_live_value(world, monkeypatch):
    _rule(monkeypatch)
    comp = _bot("qxcup")
    live = Account(state=store.load_state(SID, "qxcup"))
    s, d = site._competitor(_season({"qxcup": comp}), "qxcup", comp)
    assert s["public_delay"]["as_of"] == "2026-12-28" and "(rivalry rule)" in s["public_delay"]["text"]
    assert "—" not in s["public_delay"]["text"]
    pos = {p["sym"]: p for p in s["positions"]}
    assert set(pos) == {"SPY"} and pos["SPY"]["qty"] == 100 and pos["SPY"]["price"] == 600.0
    assert pos["SPY"]["cost"] == 60_000.0 and pos["SPY"]["unrealized"] == 0.0     # the day-1 lot, back whole
    assert s["cash"] == 40_000.0 and s["n_trades"] == 3                         # a count names nothing: live
    assert s["last_targets"] == {"SPY": 0.6}                                    # the day-1 mix, not today's targets
    assert s["equity"] == round(live.equity(), 2)                                # values stay live
    assert s["return_pct"] == round(s["after_tax"] / 100_000 - 1, 4)
    assert [t["time"] for t in d["trades"]] == [DAY1]
    assert all(h["d"] <= "2026-12-28" for h in d["holdings"]) and d["realized"] == []
    assert len(d["curve"]) == 2                                                   # the value chart is live
    text = json.dumps(d.get("insights") or {})
    assert "QQQ" not in text


def test_house_bots_and_the_rule_turned_off_stay_live(world, monkeypatch):
    _rule(monkeypatch)
    comp = _bot("qxhouse")
    s, d = site._competitor(_season({"qxhouse": comp}), "qxhouse", comp)
    assert "public_delay" not in s and {p["sym"] for p in s["positions"]} == {"SPY", "QQQ"}
    assert len(d["trades"]) == 3
    fam = {**_bot("qxcup", owner="family"), "params": {"type": "buy_hold", "holdings": {"SPY": 0.5, "QQQ": 0.5}}}   # League: never delayed
    s, _ = site._competitor(_season({"qxcup": fam}), "qxcup", fam)
    assert "public_delay" not in s and {p["sym"] for p in s["positions"]} == {"SPY", "QQQ"}
    monkeypatch.setattr(public_delay, "settings", lambda cfg=None: None)
    comp = {"name": "Qxcup", "owner": "claude", "strategy": "steady"}
    s, d = site._competitor(_season({"qxcup": comp}), "qxcup", comp)
    assert "public_delay" not in s and s["n_trades"] == 3 and s["last_targets"] == {"SPY": 0.3, "QQQ": 0.2}


def test_moves_feed_holds_back_a_delayed_bot(world, monkeypatch):
    _rule(monkeypatch)
    for cid in ("qxcup", "qxhouse"):
        _bot(cid)
    built = [{"id": SID, "competitors": [{"id": "qxcup", "started": True, "public_delay": public_delay.note("2026-12-28")},
                                         {"id": "qxhouse", "started": True}]}]
    rows = site._moves(built)[SID]
    assert {r["time"] for r in rows if r["bot"] == "qxcup"} == {DAY1}
    assert sum(r["bot"] == "qxhouse" for r in rows) == 3


def test_a_dress_rehearsal_dated_ahead_counts_back_from_its_own_ticks(world, monkeypatch):
    _rule(monkeypatch)
    comp = {"name": "Qxcup", "owner": "claude", "strategy": "steady"}
    later = [{"t": "2027-01-05T10:00:00-05:00"}]
    assert site._delay_cut("qxcup", comp, later) == "2027-01-04"
    assert site._delay_cut("qxcup", comp, [{"t": "2026-12-01T10:00:00-05:00"}]) == "2026-12-28"   # the clock is later
    assert site._delay_cut("qxhouse", comp, later) is None


def test_crystal_ball_bets_are_shown_as_of_the_cutoff():
    st = {"kind": "event", "cash": 500.0, "start_cash": 1000.0, "realized": [{"sym": "QXA:yes", "gain": 40.0, "date": "2026-12-29"}],
          "positions": {"QXB:no": {"qty": 100, "cost": 41.0, "title": "Qx question B", "side": "no", "close_time": None}},
          "last_prices": {"QXA:yes": 1.0, "QXB:no": 0.45}, "trades": [], "scan": {"date": "2026-12-29", "examples": {}}}
    trades = [{"time": DAY1, "side": "buy", "sym": "QXA:yes", "qty": 100, "price": 0.6, "fees": 0.0, "title": "Qx question A"},
              {"time": "2026-12-29T08:00:00-05:00", "side": "settle", "sym": "QXA:yes", "qty": 100, "price": 1.0, "fees": 0.0,
               "gain": 40.0, "title": "Qx question A"},
              {"time": DAY2, "side": "buy", "sym": "QXB:no", "qty": 100, "price": 0.4, "fees": 1.0, "title": "Qx question B"}]
    eq = [{"t": "2026-12-28T16:00:00-05:00", "equity": 1000.0, "cash": 940.0}]
    out = public_delay.event_state(st, trades, eq, "2026-12-28", 1000.0)
    assert set(out["positions"]) == {"QXA:yes"}                      # today's bet hidden, yesterday's open bet back
    assert out["positions"]["QXA:yes"]["qty"] == 100 and abs(out["positions"]["QXA:yes"]["cost"] - 60.0) < 1e-9
    assert out["last_prices"]["QXA:yes"] == pytest.approx(0.6)       # not today's result
    assert out["cash"] == 940.0 and out["realized"] == [] and "scan" not in out


def test_claudes_pick_shows_only_plans_already_traded():
    pk = {"as_of": "2026-12-28", "targets": {"QQQ": 0.5}, "reasoning": "new",
          "history": [{"as_of": "2026-12-25", "targets": {"SPY": 0.4}, "reasoning": "old"},
                      {"as_of": "2026-12-27", "targets": {"SPY": 0.6}, "reasoning": "mid"}]}
    got = public_delay.pick_until(pk, "2026-12-28")
    assert got["as_of"] == "2026-12-27" and got["targets"] == {"SPY": 0.6} and got["reasoning"] == "mid"
    assert [h["as_of"] for h in got["history"]] == ["2026-12-25"]
    assert public_delay.pick_until(pk, "2026-12-20") is None
