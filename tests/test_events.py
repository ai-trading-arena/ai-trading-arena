"""Event calendar parsers (scripts/fetch_events.py) on small samples shaped like the real pages."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

FED = """<h4><a id="1">2027 FOMC Meetings</a></h4>
<div class="row fomc-meeting"><div class="fomc-meeting__month col-xs-5"><strong>January</strong></div>
<div class="fomc-meeting__date col-xs-4">26-27</div></div>
<div class="row fomc-meeting"><div class="fomc-meeting__month col-xs-5"><strong>Apr/May</strong></div>
<div class="fomc-meeting__date col-xs-4">30-1*</div></div>
<h4><a>2026 FOMC Meetings</a></h4>
<div class="fomc-meeting__month"><strong>December</strong></div><div class="fomc-meeting__date">8-9</div>"""

ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART;VALUE=DATE:20270113
SUMMARY:Consumer Price Index for December 2026
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20270108
SUMMARY:Employment Situation for December 2026
END:VEVENT
END:VCALENDAR"""


def test_parse_fed_and_cpi():
    import fetch_events as fe
    fed = fe.parse_fed(FED)
    assert [e["date"] for e in fed] == ["2026-12-09", "2027-01-27", "2027-05-01"]
    assert fe.parse_bls_ics(ICS) == [{"date": "2027-01-13", "kind": "cpi", "label": "Inflation report (CPI)"}]
    table = "<tr><td>Dec. 2026</td><td>Jan. 13, 2027</td><td>08:30 AM</td></tr>"
    assert fe.parse_bls_table(table)[0]["date"] == "2027-01-13"


def test_calendar_hosts_are_read_only():
    from arena.safety import SafetyViolation, check_url
    import pytest
    check_url("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")
    with pytest.raises(SafetyViolation):
        check_url("https://www.federalreserve.gov/x/orders")


def test_site_lists_upcoming_events(tmp_path, monkeypatch):
    import json
    from datetime import date, timedelta
    from arena import config, site
    (tmp_path / "data").mkdir()
    d = lambda n: (date.today() + timedelta(days=n)).isoformat()
    (tmp_path / "data" / "events.json").write_text(json.dumps({"events": [
        {"date": d(-3), "kind": "cpi", "label": "old"}, {"date": d(5), "kind": "fed", "label": "Fed rate decision"},
        {"date": d(90), "kind": "cpi", "label": "far"}]}))
    monkeypatch.setattr(config, "ROOT", tmp_path)
    assert [e["label"] for e in site._events()] == ["Fed rate decision"]


def test_contact_only_sent_to_bls(monkeypatch):
    """The SEC contact goes to bls.gov (owner-approved) and nowhere else."""
    import fetch_events as fe
    import requests
    seen = {}

    class R:
        text, status_code, headers = "", 200, {}
        def raise_for_status(self):
            pass
    monkeypatch.setenv("SEC_CONTACT", "contact@example.org")
    monkeypatch.setattr(requests, "get", lambda url, headers, timeout, **kw: seen.__setitem__(url, headers["User-Agent"]) or R())
    fe._get(fe.BLS_ICS)
    fe._get(fe.FED)
    assert "contact@example.org" in seen[fe.BLS_ICS] and "contact@example.org" not in seen[fe.FED]
