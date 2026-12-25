"""Opening day, Jan 4 2027, rehearsed with a fake clock: practice runs end with final results, Season 1 and The
League open with fresh accounts, everyone trades after 9:45 (Crystal Ball after 10:00), and Moonshot buys a fresh
option 15% above the day's price (not an old pick)."""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402


def _first(path: Path) -> dict:
    line = path.read_text().splitlines()[0]
    return json.loads(line)


def test_opening_day_switchover(tmp_path, monkeypatch):
    import dry_run
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(dry_run.SAMPLE_LEAGUE))
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 31, 10, 0), datetime(2027, 1, 3, 23, 59, 30),
                                      datetime(2027, 1, 4, 9, 35), datetime(2027, 1, 4, 9, 50), datetime(2027, 1, 4, 10, 5)])
    from arena import options, season
    st = lambda sid, cid: json.loads((tmp_path / "seasons" / sid / "state" / f"{cid}.json").read_text())
    for sid in ("rehearsal", "family-practice"):
        for cid in season.competitors(season.load(sid)):
            assert st(sid, cid).get("final"), f"{sid}/{cid} has no final result"
    for sid in ("season-1", "family-league"):
        for cid in season.competitors(season.load(sid)):
            first = _first(tmp_path / "seasons" / sid / "ledger" / cid / "trades.jsonl")["time"]
            assert first >= ("2027-01-04T10:00" if cid == "crystal" else "2027-01-04T09:45"), (sid, cid, first)
    moon = st("season-1", "moonshot")
    opt = next(k for k in moon["lots"] if " " in k)
    u, exp, kind, k = options.parse(opt)
    assert abs(k / moon["last_prices"][u] - 1.15) < 0.05 and str(exp) >= "2027-02-01"
    # Jan 5: the practice run is finished, so its final results carry awards.
    from arena import calendar as cal, site

    class Jan5(datetime):
        @classmethod
        def now(cls, tz=None):
            t = datetime(2027, 1, 5, 10, 0, tzinfo=cal.ET)
            return t if tz is None else t.astimezone(tz)
    monkeypatch.setattr(site, "datetime", Jan5)
    site.build(None)
    summary = json.loads((tmp_path / "site" / "summary.json").read_text())
    practice = next(x for x in summary["seasons"] if x["id"] == "rehearsal")
    names = {a["award"] for a in practice["awards"]}
    assert practice["status"] == "finished" and {"Most patient", "Closest to the S&P 500"} <= names
    assert all(a["name"] and a["detail"] for a in practice["awards"])
    s1 = next(x for x in summary["seasons"] if x["id"] == "season-1")
    assert s1["status"] == "live" and "awards" not in s1
    # Award race (Dec 22): the same awards while the season runs, worded for now, not "all season".
    race = {a["award"]: a for a in s1["award_race"]}
    assert "Most patient" in race and "so far" in race["Most patient"]["detail"]
    assert all(a["name"] and a["detail"] and "finished" not in a["detail"] for a in s1["award_race"])
    assert not any("award_race" in x for x in summary["seasons"] if x["mode"] == "combined")
