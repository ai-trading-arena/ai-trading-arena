"""Real listed option contracts in the live tick: OCC codes, snapping a model pick to a listed contract, and
market prices only from sane two-sided quotes."""
from datetime import date


def test_occ_round_trip():
    from arena import options as o
    s = o.make_symbol("NUGT", date(2027, 1, 22), "C", 122)
    assert o.occ(s) == "NUGT270122C00122000" and o.from_occ("NUGT270122C00122000") == s
    assert o.from_occ("TQQQ270219C00062500") == "TQQQ 2027-02-19 C 62.5"


def test_snap_and_price():
    from arena import options as o
    chain = {"NUGT 2027-01-15 C 120": (7.9, 8.3), "NUGT 2027-01-22 C 125": (7.0, 7.4), "NUGT 2027-01-22 C 150": (0.0, 0.4),
             "SOXL 2027-01-22 C 60": (1, 1.1)}
    t = o.snap_to_listed({"NUGT 2027-01-22 C 122": 0.5, "BIL": 0.5, "_roll": True}, chain, held=set())
    assert "NUGT 2027-01-22 C 120" not in t and ("NUGT 2027-01-15 C 120" in t or "NUGT 2027-01-22 C 125" in t)
    assert t["BIL"] == 0.5 and t["_roll"] is True
    held = {"NUGT 2027-01-22 C 122"}
    assert o.snap_to_listed({"NUGT 2027-01-22 C 122": 0.5}, chain, held) == {"NUGT 2027-01-22 C 122": 0.5}
    px = o.market_prices(chain, chain)
    assert abs(px["NUGT 2027-01-22 C 125"] - 7.2) < 1e-9 and "NUGT 2027-01-22 C 150" not in px


def test_no_keys_means_no_chain(monkeypatch):
    from arena import data
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    assert data.option_chain("NUGT", date(2027, 1, 1), date(2027, 2, 1), 100.0) == {}
