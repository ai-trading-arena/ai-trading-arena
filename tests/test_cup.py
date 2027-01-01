"""The rivals' 10-point cup (arena/cup.py), on made-up teams."""
from arena import cup


def bot(i, bucket, at, dd=-0.04, bench=False):
    return {"id": i, "name": i, "bucket": bucket, "at": at, "max_dd": dd, "benchmark": bench}


def team(name, bots, sp=103000.0):
    return {"name": name, "starting_cash": 100000.0, "bots": bots + [bot("sp500", None, sp, bench=True)]}


def test_cup_points_and_leader():
    a = team("Qxa", [bot("m1", "moonshot", 180000), bot("r1", "real_money", 106000, -0.03),
                     bot("x1", "active_alpha", 110000), bot("x2", "active_alpha", 104000)])
    b = team("Qxb", [bot("m2", "moonshot", 90000), bot("r2", "real_money", 108000, -0.10),
                     bot("x3", "active_alpha", 120000), bot("x4", "active_alpha", 101000), bot("x5", "active_alpha", 99000)])
    out = cup.score([a, b])
    by = {c["key"]: c for c in out["cups"]}
    assert by["moonshot"]["winners"][0]["team"] == "Qxa"
    # r1: 6% / max(5%, 3%) = 1.2 beats r2: 8% / 10% = 0.8
    assert by["real_money"]["winners"][0]["bot"] == "r1"
    assert by["active_alpha"]["winners"][0]["bot"] == "x3"
    # Entered bots only (best 2 per bucket): Qxa 106k, 110k, 104k all beat 103k (share 1.0, average 106.7k);
    # Qxb 108k, 120k, 101k: 2 of 3 (average 109.7k). Share bonus to Qxa, average bonus to Qxb.
    assert by["bonus_share"]["winners"] == [{"team": "Qxa"}] and by["bonus_average"]["winners"] == [{"team": "Qxb"}]
    assert out["points"] == {"Qxa": 2 + 3 + 1, "Qxb": 3 + 1}
    assert out["leader"] == "Qxa"


def test_no_real_money_winner_ties_and_depth():
    a = team("Qxa", [bot("r1", "real_money", 102000), bot("x1", "active_alpha", 110000)])
    b = team("Qxb", [bot("r2", "real_money", 101000), bot("x2", "active_alpha", 110000)])
    out = cup.score([a, b])
    by = {c["key"]: c for c in out["cups"]}
    assert by["real_money"]["winners"] == [] and any("not awarded" in n for n in out["notes"])
    assert out["points"] == {"Qxa": 1.5, "Qxb": 1.5}                      # Active Alpha tie: split
    assert "bonus_share" not in by and any("at least 3" in n for n in out["notes"])   # neither has 3 non-Moonshot bots


def test_only_best_two_per_bucket_count_and_missing_drawdown():
    a = team("Qxa", [bot(f"x{i}", "active_alpha", 100000 + i * 1000) for i in range(4)] + [bot("r1", "real_money", 109000, None)])
    out = cup.score([a])
    assert any("no daily curve" in n for n in out["notes"])
    assert cup._entered(a, "active_alpha")[0]["id"] == "x3" and len(cup._entered(a, "active_alpha")) == 2


def test_prediction_cup_only_with_two_teams_else_rolls_into_moonshot():
    a = team("Qxa", [bot("m1", "moonshot", 120000), bot("p1", "prediction", 150000)])
    b = team("Qxb", [bot("m2", "moonshot", 130000)])
    out = cup.score([a, b])
    by = {c["key"]: c for c in out["cups"]}
    assert "prediction" not in by and out["out_of"] == 10
    assert by["moonshot"]["winners"][0]["bot"] == "p1"                     # rolled in, and the best Moonshot entry
    b["bots"].append(bot("p2", "prediction", 140000))
    out = cup.score([a, b])
    by = {c["key"]: c for c in out["cups"]}
    assert out["out_of"] == 11 and by["prediction"]["winners"][0]["bot"] == "p1"
    assert by["moonshot"]["winners"][0]["bot"] == "m2"                      # prediction bots no longer count there


def test_real_money_in_a_down_market_ranks_by_return():
    a = team("Qxa", [bot("r1", "real_money", 98000, -0.02)], sp=90000)     # -2%: ranked by return
    b = team("Qxb", [bot("r2", "real_money", 95000, -0.01)], sp=90000)     # -5%
    c = team("Qxc", [bot("r3", "real_money", 100500, -0.20)], sp=90000)    # +0.5% / 20% = 0.025: positive beats any negative
    by = {x["key"]: x for x in cup.score([a, b, c])["cups"]}
    assert by["real_money"]["winners"][0]["bot"] == "r3"
    by = {x["key"]: x for x in cup.score([a, b])["cups"]}
    assert by["real_money"]["winners"][0]["bot"] == "r1"


def test_tie_breaker_average_then_real_money():
    a = team("Qxa", [bot("x1", "active_alpha", 110000), bot("r1", "real_money", 104000, -0.02), bot("x2", "active_alpha", 104000)])
    b = team("Qxb", [bot("x3", "active_alpha", 110000), bot("r2", "real_money", 104000, -0.08), bot("x4", "active_alpha", 104000)])
    out = cup.score([a, b])
    assert out["points"]["Qxa"] == 1.5 + 3 + 0.5 + 0.5 and out["points"]["Qxb"] == 1.5 + 0.5 + 0.5
    assert out["leader"] == "Qxa"


def test_page_fields_show_each_team_without_changing_the_score():
    a = team("Qxa", [bot("m1", "moonshot", 180000), bot("r1", "real_money", 102000, -0.03),
                     bot("r2", "real_money", 106000, -0.20), bot("x1", "active_alpha", 110000)])
    b = {"name": "Qxb", "starting_cash": 100000.0, "bots": [bot("z1", None, 150000)]}   # no buckets declared
    out = cup.score([a, b])
    assert out["points"] == {"Qxa": 2 + 3 + 3 + 1 + 1, "Qxb": 0}
    assert out["teams"] == ["Qxa", "Qxb"] and out["declared"] == ["Qxa"] and out["sp"] == {"Qxa": 103000.0, "Qxb": None}
    by = {c["key"]: c for c in out["cups"]}
    # r1 has the higher score but trails the S&P 500, so the eligible r2 shows first
    rm = by["real_money"]["entries"]
    assert [e["team"] for e in rm] == ["Qxa"] and [x["bot"] for x in rm[0]["bots"]] == ["r2", "r1"]
    assert rm[0]["bots"][0]["eligible"] and not rm[0]["bots"][1]["eligible"] and rm[0]["bots"][0]["score"] == 0.3
    assert by["moonshot"]["entries"][0]["bots"][0] == {"bot": "m1", "at": 180000, "r": 0.8, "beats_sp": True}
    assert out["depth"]["Qxa"]["n"] == 3 and abs(out["depth"]["Qxa"]["average"] - 106000) < 1e-6
    assert by["bonus_share"]["entries"] == [{"team": "Qxa", "n": 3, "value": 2 / 3}]


def test_cup_entry_declares_our_roster_and_fill_model():
    from arena import rivals
    e = rivals.cup_entry()
    assert e["team"] == "Opus Capital" and e["season"] == "season-1"
    assert e["roster"] == {"moonshot": "moonshot", "crypto_breakout": "moonshot", "bluechip": "real_money", "claude": "real_money",
                           "aggressive": "active_alpha", "distortion": "active_alpha", "crystal": "prediction"}
    assert sum(b == "prediction" for b in e["roster"].values()) <= 1
    assert all(sum(b == k for b in e["roster"].values()) <= 2 for k in ("moonshot", "real_money", "active_alpha"))
    assert set(e["fill_model"]) == {"stocks_etfs_crypto", "options", "prediction_markets"}
