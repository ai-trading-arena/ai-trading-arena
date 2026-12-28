"""League practice report cards (owner approved, Control room P-20261226-3): numbers per player id, never a nickname."""
import json

from arena import report_card


def pt(t, v):
    return [t, v, v]


def test_card_numbers(tmp_path):
    sp = {"curve": [pt("2026-12-21T10:00:00-05:00", 100000), pt("2026-12-24T12:00:00-05:00", 101000),
                    pt("2026-12-28T15:00:00-05:00", 102000)]}
    d = {"curve": [pt("2026-12-24T12:30:00-05:00", 100000), pt("2026-12-24T23:00:00-05:00", 100500),
                   pt("2026-12-28T10:00:00-05:00", 99000), pt("2026-12-28T16:00:00-05:00", 99800)],
         "trades": [{"time": "2026-12-24T12:30:00-05:00", "sym": "SPY", "reason": "entry"},
                    {"time": "2026-12-28T10:00:00-05:00", "sym": "QQQ", "reason": "trailing stop 15%"},
                    {"time": "2026-12-28T10:00:00-05:00", "sym": "SPY", "reason": "rebalance"},
                    {"time": "2026-12-28T10:01:00-05:00", "sym": "GLD", "reason": "rebalance"}]}
    c = report_card.card(d, sp)
    assert c["first_day"] == "2026-12-24" and c["days"] == 2 and c["after_tax"] == 99800
    assert c["best_day"] == {"date": "2026-12-24", "dollars": 500.0, "pct": 0.005}
    assert c["worst_day"]["date"] == "2026-12-28" and c["worst_day"]["dollars"] == -700.0
    assert c["sp500_same_days"] == round(100000 * 102000 / 101000, 2)   # the S&P 500 from the player's own first day
    assert c["vs_sp500"] == round(99800 - 100000 * 102000 / 101000, 2)
    assert c["stops_fired"] == 1 and c["stopped"] == ["QQQ"] and c["rebalances"] == 1


def test_flat_player_has_no_best_or_worst_day(tmp_path):
    folder = tmp_path / "family-practice"
    folder.mkdir()
    (folder / "sp500.json").write_text(json.dumps({"curve": [pt("2026-12-25T10:00:00-05:00", 100000)]}))
    (folder / "p06.json").write_text(json.dumps({"curve": [pt("2026-12-25T10:00:00-05:00", 100000)], "trades": []}))
    (folder / "notes.json").write_text("{}")                     # not a player file: ignored
    out = report_card.build(tmp_path)
    assert list(out) == ["p06"] and out["p06"]["best_day"] is None and out["p06"]["worst_day"] is None
