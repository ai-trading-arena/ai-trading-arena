"""P5 (Dec 24): the nightly fetches only the SEC days its daily feed doesn't have yet, plus a Saturday refresh of the
whole window. Hermetic: a stubbed EDGAR (no network) serves made-up Form 4s built from tests/fixtures/insiders."""
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pandas.testing as pdt
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_insiders as fi  # noqa: E402

FORM4 = (ROOT / "tests" / "fixtures" / "insiders" / "form4_test_corp.txt").read_text()
FIRST, LAST = date(2026, 11, 30), date(2026, 12, 18)   # Mon Nov 30 to Fri Dec 18: filing days


def _form4(ticker: str, owner: str, shares: int) -> str:
    return (FORM4.replace(">TSTC<", f">{ticker}<").replace(">0000900010<", f">{owner}<")
            .replace("<value>3000</value>", f"<value>{shares}</value>"))


class FakeEdgar:
    """Daily indexes and Form 4 files. A day's index exists only once that day is over (the nightly runs at
    01:37 UTC, so the day it reads as "yesterday"). `changed` and `down` simulate SEC serving a filing differently
    later (an amendment folded in) and a filing that failed to download one night."""

    def __init__(self):
        self.files, self.index, self.now = {}, {}, None
        self.downloads, self.down, self.changed = 0, set(), {}
        d, n = FIRST, 0
        while d <= LAST:
            if d.weekday() < 5:
                paths = []
                for j in range(3):
                    n += 1
                    path = f"edgar/data/{100 + n}/0000000{n:03d}-26-{j:06d}.txt"
                    self.files[path] = _form4(f"QX{chr(65 + n % 26)}{chr(65 + j)}", f"{900000 + n:010d}", 1000 + 37 * n)
                    paths.append(path)
                self.index[d] = paths
            d += timedelta(days=1)
        # One filing listed on two days' indexes (EDGAR does this now and then): fetched once, on the first day.
        self.index[date(2026, 12, 9)].append(self.index[date(2026, 12, 8)][0])

    def get(self, url, **kw):
        m = re.search(r"form\.(\d{8})\.idx$", url)
        if m:
            d = date(int(m[1][:4]), int(m[1][4:6]), int(m[1][6:]))
            if d not in self.index or d >= self.now:
                return _Resp(404)
            return _Resp(200, "".join(f"4  QX CORP  {100 + i}  {d:%Y-%m-%d}  {p}\n"
                                      for i, p in enumerate(self.index[d])))
        path = url.split("/Archives/", 1)[1]
        self.downloads += 1
        if path in self.down:
            return _Resp(503)
        return _Resp(200, self.changed.get(path, self.files[path]))


class _Resp:
    def __init__(self, status, text=""):
        self.status_code, self.text = status, text


@pytest.fixture
def edgar(tmp_path, monkeypatch):
    sec = FakeEdgar()
    monkeypatch.setattr(fi, "safe_get", sec.get)
    monkeypatch.setattr(fi.time, "sleep", lambda s: None)
    monkeypatch.setenv("SEC_CONTACT", "research@example.com")
    return sec


def _night(sec, monkeypatch, root: Path, today: date, full: bool = False) -> pd.DataFrame:
    """One nightly run in its own folder: fetch, then copy out/recent.csv.gz back as the next night's feed."""
    (root / "data" / "insiders").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(fi, "ROOT", root)
    monkeypatch.setattr(fi, "OUT", root / "out")
    sec.now = today
    fi.main_recent(4, full=full, today=today)
    out = (root / "out" / "recent.csv.gz").read_bytes()
    (root / "data" / "insiders" / "recent.csv.gz").write_bytes(out)
    return pd.read_csv(root / "out" / "recent.csv.gz", dtype=str)


def _nights(first: date, last: date):
    d = first
    while d <= last:
        if d.weekday() in (1, 2, 3, 4, 5):   # the nightly's cron: Tue-Sat, UTC
            yield d
        d += timedelta(days=1)


def test_incremental_nights_give_the_same_feed_as_full_refetches(edgar, tmp_path, monkeypatch):
    full_downloads = inc_downloads = 0
    for today in _nights(date(2026, 12, 1), date(2026, 12, 18)):
        before = edgar.downloads
        full = _night(edgar, monkeypatch, tmp_path / "full", today, full=True)
        full_downloads += edgar.downloads - before
        before = edgar.downloads
        inc = _night(edgar, monkeypatch, tmp_path / "inc", today)
        inc_downloads += edgar.downloads - before
        pdt.assert_frame_equal(inc, full, check_exact=True)      # every night, row for row
    assert len(full) > 30 and full["filed"].nunique() >= 12
    assert full.duplicated(["filed", "ticker", "owner"]).sum() == 0   # the twice-listed filing counts once
    # A week of `--recent 4` nights (Tue-Sat) downloads 2+2+3+4+4 = 15 filing days with full re-fetches and
    # 1+1+1+1+4 = 8 incrementally (one new day a weeknight, the whole window on Saturday).
    assert inc_downloads <= 0.55 * full_downloads


def test_weeknight_skips_days_already_in_the_feed(edgar, tmp_path, monkeypatch):
    _night(edgar, monkeypatch, tmp_path, date(2026, 12, 8))           # Tue: fetches Fri Dec 4 and Mon Dec 7
    before = edgar.downloads
    _night(edgar, monkeypatch, tmp_path, date(2026, 12, 9))           # Wed: Dec 7 is yesterday-but-one now
    assert edgar.downloads - before == len(edgar.index[date(2026, 12, 8)])   # only Tue Dec 8


def test_yesterday_is_fetched_again_even_when_in_the_feed():
    old = pd.DataFrame({"filed": ["2026-12-07", "2026-12-08", "2026-12-09"]})
    have = fi.fetched_days(old, date(2026, 12, 9), 4)
    assert have == {"2026-12-07"}                       # Dec 8 (yesterday) and Dec 9 (today) are always fetched
    assert fi.fetched_days(old, date(2026, 12, 9), 4, full=True) == frozenset()
    assert fi.fetched_days(old, date(2026, 12, 12), 4) == frozenset()   # Saturday: the whole window
    assert fi.fetched_days(None, date(2026, 12, 9), 4) == frozenset()
    assert fi.fetched_days(old, date(2026, 12, 15), 4) == frozenset()   # all three days are outside the window


def test_saturday_refresh_catches_an_amended_and_a_missed_filing(edgar, tmp_path, monkeypatch):
    wed = date(2026, 12, 9)
    amended, missed = edgar.index[wed][0], edgar.index[wed][1]
    edgar.down = {missed}                               # fails on the night it is first read
    for today in _nights(date(2026, 12, 8), date(2026, 12, 10)):
        _night(edgar, monkeypatch, tmp_path, today)
    edgar.down = set()
    edgar.changed[amended] = edgar.files[amended].replace("<value>20.00</value>", "<value>22.00</value>")
    want_value = fi.parse_form4(edgar.changed[amended], wed.isoformat())["value"]
    missed_row = fi.parse_form4(edgar.files[missed], wed.isoformat())

    def row(feed, ticker):
        return feed[(feed["filed"] == wed.isoformat()) & (feed["ticker"] == ticker)]

    fri = _night(edgar, monkeypatch, tmp_path, date(2026, 12, 11))   # Fri: Wednesday is not fetched again
    tk = fi.parse_form4(edgar.files[amended], wed.isoformat())["ticker"]
    assert float(row(fri, tk)["value"].iloc[0]) != want_value
    assert row(fri, missed_row["ticker"]).empty
    sat = _night(edgar, monkeypatch, tmp_path, date(2026, 12, 12))   # Saturday: the whole window again
    assert len(row(sat, tk)) == 1 and float(row(sat, tk)["value"].iloc[0]) == want_value   # replaced, not doubled
    assert len(row(sat, missed_row["ticker"])) == 1
    # And it now equals a feed built with a full re-fetch every night against the same (amended) SEC.
    ref = tmp_path / "ref"
    for today in _nights(date(2026, 12, 8), date(2026, 12, 12)):
        ref_feed = _night(edgar, monkeypatch, ref, today, full=True)
    pdt.assert_frame_equal(sat, ref_feed, check_exact=True)
