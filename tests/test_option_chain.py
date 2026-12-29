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


def test_live_settles_on_expiry_day_only_after_the_open():
    """The live tick runs overnight: an option expiring Friday must not be cashed out at 00:11 Friday on after-hours
    prices. The backtest (no clock time) still settles at the open of the expiry day."""
    from datetime import datetime
    from arena import options as o
    from arena.calendar import ET

    class Acct:
        def __init__(self):
            self.done = []

        def positions(self):
            return {"NUGT 2027-01-22 C 100": 100.0, "BIL": 10.0}

        def expire(self, sym, intrinsic, when):
            self.done.append((sym, intrinsic))
            return {"sym": sym}

    under, fri = {"NUGT": 110.0}, date(2027, 1, 22)
    for now, settles in [(datetime(2027, 1, 22, 0, 11, tzinfo=ET), False), (datetime(2027, 1, 22, 9, 29, tzinfo=ET), False),
                         (datetime(2027, 1, 22, 9, 30, tzinfo=ET), True), (datetime(2027, 1, 22, 17, 0, tzinfo=ET), True),
                         (datetime(2027, 1, 23, 0, 11, tzinfo=ET), True), (datetime(2027, 1, 21, 15, 0, tzinfo=ET), False)]:
        a = Acct()
        o.settle_expired(a, under, now.date(), now.isoformat(), now=now)
        assert bool(a.done) == settles, now
    a = Acct()
    o.settle_expired(a, under, fri, "2027-01-22T09:30:00")   # backtest: settles on the expiry day
    assert a.done == [("NUGT 2027-01-22 C 100", 10.0)]


def test_a_far_pick_finds_the_nearest_monthly_expiry():
    """Months out only monthly expiries are listed: a 4-month pick can be 14 days from the nearest (Dec 29: a League
    player's calls stayed on unlisted Fridays, and the account never made its first decision)."""
    from arena import options as o
    today, pick = date(2026, 12, 29), "SMH 2027-04-30 C 405"
    chain = {"SMH 2027-04-16 C 400": (60.0, 62.0), "SMH 2027-04-16 C 405": (0.0, 0.0), "SMH 2027-06-18 C 405": (66.0, 68.0)}
    assert o.snap_to_listed({pick: 0.1}, chain, set(), today) == {"SMH 2027-04-16 C 400": 0.1}   # quoted beats unquoted
    assert o.snap_to_listed({pick: 0.1}, {"SMH 2027-06-18 C 405": (66.0, 68.0)}, set(), today) == {pick: 0.1}   # too far
    near = {**chain, "SMH 2027-05-07 C 410": (58.0, 60.0)}
    assert o.snap_to_listed({pick: 0.1}, near, set(), today) == {"SMH 2027-05-07 C 410": 0.1}   # within 10 days comes first
    assert o.snap_days(date(2027, 1, 29), today) == o.SNAP_DAYS   # a 1-month pick keeps the 10-day limit
    # a pick that is listed but has no usable quote moves to a quoted neighbour; with none it stays
    dead = {pick: (0.0, 0.0)}
    assert o.snap_to_listed({pick: 0.1}, {**dead, **chain}, set(), today) == {"SMH 2027-04-16 C 400": 0.1}
    assert o.snap_to_listed({pick: 0.1}, dead, set(), today) == {pick: 0.1}
    sp = [{"long": pick, "short": "SMH 2027-04-30 C 450"}]
    c2 = {"SMH 2027-04-16 C 405": (60.0, 62.0), "SMH 2027-04-16 C 450": (30.0, 31.0)}
    assert o.snap_spreads(sp, c2, today) == [{"long": "SMH 2027-04-16 C 405", "short": "SMH 2027-04-16 C 450"}]


def test_live_recipe_calls_get_real_quotes_from_monthly_listings(monkeypatch):
    """The live path for a 4-month recipe call: only monthly contracts are listed that far out, and the chain fetch asks
    for expiries near the pick only (QQQ's daily expiries filled the page cap before reaching April)."""
    from datetime import datetime, timedelta
    from types import SimpleNamespace

    import pandas as pd

    from arena import live, options as o
    from arena.broker import Account
    from arena.calendar import ET
    asked = []

    def monthly_only(under, first, last, spot, kind="C"):
        asked.append((first, last))
        return {o.make_symbol(under, e, kind, k): (50.0, 51.0) for e in (date(2027, 1, 15), date(2027, 4, 16), date(2027, 5, 21))
                for k in range(300, 700, 5) if first <= e <= last}

    monkeypatch.setattr(live, "option_chain", monthly_only)
    monkeypatch.setattr(live, "_strategy_targets", lambda *a, **k: {"BIL": 0.9})
    px = {"QQQ": 677.0, "BIL": 91.0}
    panel = SimpleNamespace(vol=lambda: pd.DataFrame([{"QQQ": 0.2, "BIL": 0.01}]))
    t = live.Tick(datetime(2026, 12, 29, 11, 0, tzinfo=ET), True, panel, px, dict(px), {"warnings": []})
    p = {"type": "recipe", "holdings": {"BIL": 0.9}, "rebalance": "never",
         "option_legs": [{"under": "QQQ", "kind": "call", "otm": -0.1, "months": 4, "weight": 0.1, "roll": "expiry"}]}
    _, tradable, tgt = live.option_context(t, {"id": "qx"}, "p99", Account(100000.0), p)
    assert tgt["QQQ 2027-04-16 C 610"] == 0.1 and tradable["QQQ 2027-04-16 C 610"] == 50.5
    assert asked and all(first > date(2027, 3, 1) and last - first < timedelta(days=60) for first, last in asked)
