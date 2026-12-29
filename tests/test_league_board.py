"""The League board (owner, Dec 29): standings with places moved since the previous close, commentary pools, category
crowns, the safety-net watch and each player's recipe change. Nicknames here are artificial tokens."""
import json

from arena import site
from arena.broker import Account

DAYS = ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-28"]   # Dec 25 is a holiday


def player(cid, name, vals, **kw):
    daily = [[d, v, v] for d, v in zip(DAYS, vals)]
    return {"id": cid, "name": name, "owner": "family", "started": True, "after_tax": vals[-1],
            "return_pct": vals[-1] / 100000 - 1, "daily": daily, "positions": [], "n_trades": 5, "max_dd": -0.01, **kw}


def comps():
    sp = {"id": "sp500", "name": "S&P 500", "benchmark": True, "started": True, "after_tax": 100500, "return_pct": 0.005,
          "daily": [[d, v, v] for d, v in zip(DAYS, [100000, 100100, 100200, 100300, 100300, 100500])]}
    return [sp,
            player("p01", "Qx Alpha", [100000, 100500, 101000, 100800, 100800, 102000], max_dd=-0.002, n_trades=3,
                   positions=[{"sym": "NVDA", "weight": 0.5, "cost": 1000, "unrealized": 250}]),
            player("p02", "Qx Beta", [100000, 101000, 101500, 101200, 101200, 101000], max_dd=-0.02, n_trades=9,
                   positions=[{"sym": "AAPL", "weight": 0.5, "cost": 1000, "unrealized": 50}]),
            player("p03", "Qx Gamma", [100000, 99000, 98500, 99500, 99500, 100400], max_dd=-0.015, n_trades=3)]


def test_standings_moves_and_lead_change():
    b = site.league_board(comps(), 100000)
    assert [r["id"] for r in b["table"]] == ["p01", "p02", "p03"]
    # The previous close is Dec 24 (the holiday is not a close): p02 led then, p01 leads now.
    assert b["prev"] == "2026-12-24" and b["asof"] == "2026-12-28"
    assert {r["id"]: r["move"] for r in b["table"]} == {"p01": 1, "p02": -1, "p03": 0}
    assert b["gap"] == 1000 and b["lead_n"] == 1
    assert any("Lead change" in x for x in b["lines"][0]) and all("Qx Alpha" in x for x in b["lines"][0])
    # The climber line is skipped when it is the new leader (the lead change already says it); the faller is there.
    flat = [x for pool in b["lines"] for x in pool]
    assert not any("climbed" in x for x in flat) and any("Qx Beta" in x and "#2" in x for x in flat)
    # vs the S&P 500 in dollars, over the same days
    assert {r["id"]: r["vs_sp"] for r in b["table"]}["p01"] == 1500


def test_crowns_from_the_numbers_and_ties_share():
    cats = {c["key"]: c for c in site.league_board(comps(), 100000)["cats"]}
    assert cats["picker"]["ids"] == ["p01"] and "+25.0%" in cats["picker"]["text"]
    assert cats["steady"]["ids"] == ["p01"]
    assert cats["swing"]["ids"] == ["p01"] and cats["swing"]["text"] == "+1.2% on Dec 28"   # 100,800 to 102,000
    assert cats["twin"]["ids"] == ["p03"]           # $100 from the S&P 500
    assert cats["diamond"]["ids"] == ["p01", "p03"]  # tied on 3 trades: both wear the crown
    assert cats["comeback"]["ids"] == ["p03"]
    assert "improved" not in cats   # a week back is Dec 21, when everyone was still level: no ranks to climb from
    c = comps()
    c[1]["daily"][0][2], c[2]["daily"][0][2], c[3]["daily"][0][2] = 99800, 99900, 100200   # Dec 21: p03, p02, p01
    cats = {c["key"]: c for c in site.league_board(c, 100000)["cats"]}
    assert cats["improved"]["ids"] == ["p01"] and cats["improved"]["text"] == "up 2 places"


def test_streak_line_and_no_em_dashes():
    c = comps()
    c[1] = player("p01", "Qx Alpha", [100000, 100100, 100200, 100300, 100300, 100400])
    c[2] = player("p02", "Qx Beta", [100000, 99000, 99100, 99200, 99200, 99300])
    c[3] = player("p03", "Qx Gamma", [100000, 98000, 98100, 98200, 98200, 98300])
    b = site.league_board(c, 100000)
    assert b["lead_n"] == 5   # led every close since the first day (ties at 100,000 broken the same way)
    assert any("5 closes" in x for x in b["lines"][0])
    assert "—" not in json.dumps(b, ensure_ascii=False) and all("—" not in x for p in site._POOLS.values() for x in p)


def test_newcomers_have_no_move_and_no_drop_crowns():
    c = comps()
    c.append(player("p04", "Qx Delta", [100000], daily=[["2026-12-28", 100000, 100000]], max_dd=0.0))
    c[-1]["daily"] = [["2026-12-28", 100000, 100000]]
    b = site.league_board(c, 100000)
    assert {r["id"]: r["move"] for r in b["table"]}["p04"] is None
    assert "p04" not in {c["key"]: c for c in b["cats"]}["steady"]["ids"]


def test_board_needs_two_players():
    assert site.league_board(comps()[:2], 100000) is None


def test_stop_watch_long_and_short():
    a = Account(100000)
    a.trade("AAPL", 10, 100.0, "2026-12-21T10:00:00-05:00", "entry")
    a.s["last_prices"]["AAPL"] = 90.0
    w = site.stop_watch(a, {"trailing_stop": 0.15, "stop_basis": "purchase"})
    assert w["sym"] == "AAPL" and abs(w["gap"] - (90 / (a.s["lots"]["AAPL"][0]["cost"] * 0.85) - 1)) < 1e-3
    assert site.stop_watch(a, {"trailing_stop": 1.0}) is None


def test_recipe_change_and_since(tmp_path, monkeypatch):
    roster = {"competitors": {"p01": {"name": "Qx Alpha", "params": {"type": "recipe", "holdings": {"SPY": 1.0}},
                                      "next": {"effective": "2026-12-23", "params": {"type": "recipe", "holdings": {"QQQ": 1.0}}}}}}
    f = tmp_path / "league.json"
    f.write_text(json.dumps(roster))
    monkeypatch.setenv("ARENA_ROSTER_FILE", str(f))
    ch = site.recipe_change({"roster_file": "config/league_roster.json"}, "p01")
    assert ch["effective"] == "2026-12-23" and ("Nasdaq" in ch["words"] or "QQQ" in ch["words"])
    assert ch["was"] and ch["n"] == 1
    assert site.recipe_change({"roster_file": "config/league_roster.json"}, "p02") is None
    c = comps()
    c[1]["change"] = ch
    row = site.league_board(c, 100000)["changes"]["p01"]
    # since the Dec 22 close (the last before the change day): 102,000 / 100,500; the S&P 500 100,500 / 100,100
    assert row["since"] == round(102000 / 100500 - 1, 4) and row["sp"] == round(100500 / 100100 - 1, 4)


def test_a_failing_site_piece_warns_and_is_left_out(monkeypatch):
    """site._guarded (Dec 29 cleanup): odd data in one piece warns and returns None instead of stopping the tick."""
    from arena import site, tickctx
    warned = []
    monkeypatch.setattr(tickctx, "warn", warned.append)
    assert site._guarded("the thing could not be built ({e})", lambda: {}["missing"]) is None
    assert warned == ["the thing could not be built (KeyError)"]
    assert site._guarded("never used ({e})", lambda a, b: a + b, 2, 3) == 5 and len(warned) == 1


def test_league_profiles_are_sent_once():
    """site.share_profiles (Dec 29): one copy per player; a season-specific profile that differs stays on the player."""
    from arena import site
    p1, p2 = {"emblem": "Q", "tagline": "x"}, {"emblem": "R"}
    seasons = [{"competitors": [{"id": "p01", "owner": "family", "profile": dict(p1)}, {"id": "moonshot", "owner": "claude", "profile": {"a": 1}}]},
               {"competitors": [{"id": "p01", "owner": "family", "profile": dict(p1)}, {"id": "p02", "owner": "family", "profile": dict(p2)}]}]
    shared = site.share_profiles(seasons)
    assert shared == {"p01": p1, "p02": p2}
    assert all("profile" not in c for s in seasons for c in s["competitors"] if c["owner"] == "family")
    assert seasons[0]["competitors"][1]["profile"] == {"a": 1}   # bots keep theirs
    seasons = [{"competitors": [{"id": "p01", "owner": "family", "profile": dict(p1)}]},
               {"competitors": [{"id": "p01", "owner": "family", "profile": dict(p2)}]}]
    site.share_profiles(seasons)
    assert "profile" not in seasons[0]["competitors"][0] and seasons[1]["competitors"][0]["profile"] == p2


def test_a_late_joiner_is_new_on_its_first_close_then_gets_an_arrow():
    """Dec 29 check: five players who first traded Dec 28 showed "new" that evening (no earlier close to compare), and
    an arrow from the next close on. Pinned here so neither half regresses."""
    late = lambda vals: [[d, v, v] for d, v in zip(DAYS[-len(vals):], vals)]   # noqa: E731
    base = comps()
    joiner = player("p04", "Qx Delta", [101500], daily=late([101500]))
    b = site.league_board([*base, joiner], 100000)
    row = next(r for r in b["table"] if r["id"] == "p04")
    assert row["move"] is None                                   # first close: shown as "new"
    def next_close(c, gain=0):   # one more trading-day close, Dec 29
        v = c["after_tax"] + gain
        return dict(c, after_tax=v, daily=[*c["daily"], ["2026-12-29", v, v]])
    more = [next_close(c, 300 if c["id"] == "p04" else 0) for c in [*base, joiner]]
    b2 = site.league_board(more, 100000)
    row2 = next(r for r in b2["table"] if r["id"] == "p04")
    assert row2["move"] is not None                              # second close: an arrow (or 0, no move)
