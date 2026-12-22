"""Latest moves feed (rethought Dec 22): a bot that trades all day can't push the others out of the summary."""
import json
from datetime import datetime, timedelta

from arena import site


def _write(store, sid, cid, trades):
    d = store / "seasons" / sid / "ledger" / cid
    d.mkdir(parents=True, exist_ok=True)
    (d / "trades.jsonl").write_text("".join(json.dumps(t) + "\n" for t in trades))


def _season(ids, sid="s"):
    return {"id": sid, "competitors": [{"id": c, "started": True} for c in ids] + [{"id": "later", "started": False}]}


def _t(when, **kw):
    return {"time": when.isoformat(), "side": "buy", "sym": "SPY", "qty": 1.123456789, "price": 600.0, "fees": 0.5,
            "ref": 599.9, "reason": "entry", **kw}


def test_busy_bot_cannot_crowd_out_the_others(tmp_path, monkeypatch):
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    t0 = datetime(2026, 12, 21, 10, 0).astimezone()
    _write(tmp_path, "s", "busy", [_t(t0 + timedelta(minutes=i), sym="KXQ-1:no", title="Will it snow?", reason="bold play")
                                   for i in range(100)])
    _write(tmp_path, "s", "quiet", [_t(t0 - timedelta(hours=1))])
    rows = site._moves([_season(["busy", "quiet"])], per_bot=15)["s"]
    assert sum(r["bot"] == "busy" for r in rows) == 15
    assert [r["bot"] for r in rows].count("quiet") == 1          # still there, though older than every busy move
    assert rows == sorted(rows, key=lambda r: r["time"], reverse=True)
    bet = rows[0]
    assert bet["sym"] == "Will it snow?" and bet["bet"] == "no"  # the side it took, for "bet NO on ..."
    assert "fees" not in bet and "ref" not in bet and "title" not in bet
    quiet = next(r for r in rows if r["bot"] == "quiet")
    assert quiet["qty"] == 1.12346 and "bet" not in quiet


def test_old_moves_drop_out_and_the_season_total_is_shared(tmp_path, monkeypatch):
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    now = datetime(2026, 12, 22, 10, 0).astimezone()
    _write(tmp_path, "s", "a", [_t(now)])
    _write(tmp_path, "s", "old", [_t(now - timedelta(days=30))])
    assert [r["bot"] for r in site._moves([_season(["a", "old"])], days=14)["s"]] == ["a"]
    ids = [f"b{i}" for i in range(10)]
    for cid in ids:
        _write(tmp_path, "t", cid, [_t(now - timedelta(minutes=i)) for i in range(30)])
    rows = site._moves([_season(ids, "t")], per_bot=15, total=120)["t"]
    assert len(rows) == 120 and all(sum(r["bot"] == c for r in rows) == 12 for c in ids)
    assert site._moves([_season([], "empty")])["empty"] == []
