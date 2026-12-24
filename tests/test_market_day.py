"""The Leaderboard's market-hours banner data (P-20261224-1): summary.market_day from the trading calendar."""
from datetime import datetime
from zoneinfo import ZoneInfo

from arena import calendar as cal
from arena.site import market_day

ET = ZoneInfo("America/New_York")


def at(y, mo, d, h=11, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=ET)


def test_holiday_christmas():
    m = market_day(at(2026, 12, 25))
    assert m["today"] == {"date": "2026-12-25", "status": "holiday", "name": "Christmas"}
    assert m["next_open"] == "2026-12-28T09:30-05:00"   # Friday holiday, then the weekend
    assert m["closed"]["2026-12-25"] == "Christmas" and m["closed"]["2027-01-01"] == "New Year's Day"


def test_weekend():
    m = market_day(at(2026, 12, 26))
    assert m["today"]["status"] == "weekend"
    assert m["next_open"] == "2026-12-28T09:30-05:00"
    # A Monday holiday pushes the next open to Tuesday (Martin Luther King Jr. Day).
    m = market_day(at(2027, 1, 16))
    assert m["next_open"] == "2027-01-19T09:30-05:00"
    assert m["closed"]["2027-01-18"] == "Martin Luther King Jr. Day"


def test_half_days():
    for d in ((2026, 12, 24), (2026, 11, 27)):
        m = market_day(at(*d))
        assert m["today"]["status"] == "half" and m["today"]["close"] == "13:00"
        assert m["half"][m["today"]["date"]] == "13:00"
    assert market_day(at(2026, 11, 27))["closed"] == {"2026-12-25": "Christmas"}


def test_normal_day():
    m = market_day(at(2026, 12, 22, 8))
    assert m["today"] == {"date": "2026-12-22", "status": "open"}
    assert m["next_open"] == "2026-12-22T09:30-05:00"   # before the bell: today's open
    assert market_day(at(2026, 12, 22, 10))["next_open"] == "2026-12-23T09:30-05:00"


def test_new_york_date_not_utc():
    # 11 PM in New York on Christmas Eve is already Dec 25 in UTC: the banner goes by New York's date.
    m = market_day(datetime(2026, 12, 25, 4, 0, tzinfo=ZoneInfo("UTC")))
    assert m["today"]["date"] == "2026-12-24"


def test_every_holiday_has_a_plain_name():
    assert cal.HOLIDAYS == set(cal.HOLIDAY_NAMES)
    assert all(n and "\u2014" not in n for n in cal.HOLIDAY_NAMES.values())
    for d in cal.HOLIDAYS:
        assert datetime.fromisoformat(d).weekday() < 5
