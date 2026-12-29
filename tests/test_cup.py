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
    assert any("no drawdown" in n for n in out["notes"])
    assert cup._entered(a, "active_alpha")[0]["id"] == "x3" and len(cup._entered(a, "active_alpha")) == 2
