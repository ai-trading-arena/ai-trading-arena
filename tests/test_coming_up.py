"""L12 (Dec 28): earnings dates for the League's holdings plus Fed and CPI days in the next week."""
import json
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fetch_earnings as fe  # noqa: E402

from arena import site  # noqa: E402

TODAY = date(2027, 1, 4)


def test_next_date_reads_the_calendar_shapes_yfinance_returns():
    assert fe.next_date({"Earnings Date": [date(2027, 1, 7), date(2027, 1, 11)]}, TODAY) == date(2027, 1, 7)
    assert fe.next_date({"Earnings Date": [datetime(2027, 2, 1, 16)]}, TODAY) == date(2027, 2, 1)
    assert fe.next_date({"Earnings Date": "2027-01-20"}, TODAY) == date(2027, 1, 20)
    assert fe.next_date({"Earnings Date": [date(2026, 12, 1)]}, TODAY) is None   # already passed
    assert fe.next_date(None, TODAY) is None and fe.next_date({"x": 1}, TODAY) is None


def test_build_keeps_a_still_future_old_date_when_a_lookup_fails():
    def get(s):
        if s == "QXA":
            return {"Earnings Date": [date(2027, 1, 8)]}
        raise ConnectionError("down")
    out, problems = fe.build(["QXA", "QXB", "QXC"], {"QXB": "2027-01-15", "QXC": "2026-12-30"}, TODAY, get=get)
    assert out == {"QXA": "2027-01-08", "QXB": "2027-01-15"}   # QXC's old date has passed, so it is dropped
    assert any(p.startswith("QXB") for p in problems) and any(p.startswith("QXC") for p in problems)


def test_coming_up_lists_each_players_reporting_holdings_and_the_market_days(tmp_path, monkeypatch):
    (tmp_path / "earnings.json").write_text(json.dumps({"earnings": {"COST": "2027-01-07", "MSFT": "2027-01-27", "KO": "2027-01-05"}}))
    (tmp_path / "events.json").write_text(json.dumps({"events": [{"date": "2027-01-06", "kind": "cpi", "label": "Inflation report (CPI)"},
                                                                  {"date": "2027-01-27", "kind": "fed", "label": "Fed rate decision"}]}))
    monkeypatch.setattr(site, "EARNINGS_FILE", tmp_path / "earnings.json")
    monkeypatch.setattr(site, "EVENTS_FILE", tmp_path / "events.json")
    comps = [{"id": "p01", "owner": "family", "started": True, "positions": [{"sym": "COST", "weight": 0.1}, {"sym": "KO", "weight": 0.005},
                                                                            {"sym": "MSFT", "weight": 0.3}]},
             {"id": "p02", "owner": "family", "started": True, "positions": [{"sym": "SPY", "weight": 1.0}]},
             {"id": "steady", "owner": "claude", "started": True, "positions": [{"sym": "COST", "weight": 0.5}]}]
    out = site.coming_up(comps, today="2027-01-04")
    assert out["players"] == {"p01": [{"date": "2027-01-07", "kind": "earnings", "sym": "COST", "weight": 0.1}]}   # KO under 1%, MSFT too far
    assert [e["kind"] for e in out["market"]] == ["cpi"] and out["from"] == "2027-01-04" and out["to"] == "2027-01-11"


def test_coming_up_is_quiet_without_the_files(tmp_path, monkeypatch):
    monkeypatch.setattr(site, "EARNINGS_FILE", tmp_path / "none.json")
    monkeypatch.setattr(site, "EVENTS_FILE", tmp_path / "none2.json")
    assert site.coming_up([{"id": "p01", "owner": "family", "started": True, "positions": [{"sym": "COST", "weight": 0.5}]}],
                          today="2027-01-04") == {"from": "2027-01-04", "to": "2027-01-11", "market": [], "players": {}}
