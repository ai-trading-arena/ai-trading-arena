"""Market event calendar for the nightly job: Fed rate decisions (federalreserve.gov) and US inflation reports
(CPI, bls.gov). Writes data/events.json:

    {"updated": "...", "events": [{"date": "2027-01-27", "kind": "fed", "label": "Fed rate decision"}, ...],
     "problems": [...]}

Public, read-only pages; nothing here decides trades. If a source fails, its old events are kept and the problem
is listed, so a bad night never empties the calendar. Runs in Actions (these hosts aren't reachable from Claude's
sandbox). PROBE=true prints what it parsed without writing.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arena.safety import check_url  # noqa: E402

OUT = ROOT / "data" / "events.json"
FED = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
BLS_ICS = "https://www.bls.gov/schedule/news_release/bls.ics"
BLS_CPI = "https://www.bls.gov/schedule/news_release/cpi.htm"
UA = {"User-Agent": "Mozilla/5.0 (compatible; ai-trading-arena-calendar/1.0)", "Accept": "text/html,text/calendar,*/*"}
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
PROBE = os.environ.get("PROBE", "") == "true"


def _get(url: str) -> str:
    import requests
    headers = dict(UA)
    contact = os.environ.get("SEC_CONTACT", "").strip()
    if contact and "bls.gov" in url:
        # bls.gov refuses automated requests without a contact; the owner allowed reusing the SEC contact (Dec 21).
        headers["User-Agent"] = f"ai-trading-arena calendar {contact}"
    r = requests.get(check_url(url), headers=headers, timeout=30)
    r.raise_for_status()
    return r.text


def parse_fed(page: str) -> list[dict]:
    """Decision day (the last day) of each scheduled FOMC meeting, from the yearly panels of the calendar page."""
    out = []
    parts = re.split(r"(\d{4})\s+FOMC\s+Meetings", page)
    for k in range(1, len(parts) - 1, 2):
        year, body = int(parts[k]), parts[k + 1]
        months = re.findall(r'fomc-meeting__month[^>]*>\s*(?:<[^>]+>\s*)*([A-Za-z/]+)', body)
        days = re.findall(r'fomc-meeting__date[^>]*>\s*(?:<[^>]+>\s*)*([\d]+(?:\s*[-\u2013]\s*\d+)?)', body)
        for mo, dy in zip(months, days):
            last_month = mo.split("/")[-1].strip().lower()
            m = MONTHS.get(last_month) or next((v for n, v in MONTHS.items() if n.startswith(last_month[:3])), None)
            d = int(re.split(r"[-\u2013]", dy)[-1])
            if m:
                try:
                    out.append({"date": date(year, m, d).isoformat(), "kind": "fed", "label": "Fed rate decision"})
                except ValueError:
                    pass
    return sorted({e["date"]: e for e in out}.values(), key=lambda e: e["date"])


def parse_bls_ics(text: str) -> list[dict]:
    out = []
    for ev in text.split("BEGIN:VEVENT")[1:]:
        summ = re.search(r"SUMMARY[^:]*:(.*)", ev)
        start = re.search(r"DTSTART[^:]*:(\d{8})", ev)
        if summ and start and "consumer price index" in summ.group(1).lower():
            d = datetime.strptime(start.group(1), "%Y%m%d").date()
            out.append({"date": d.isoformat(), "kind": "cpi", "label": "Inflation report (CPI)"})
    return out


def parse_bls_table(page: str) -> list[dict]:
    """Fallback: the CPI release schedule table ("Jan. 13, 2027")."""
    out = []
    for mo, dy, yr in re.findall(r"<td[^>]*>\s*([A-Z][a-z]{2,8})\.?\s+(\d{1,2}),\s+(\d{4})\s*</td>", html.unescape(page)):
        m = next((v for n, v in MONTHS.items() if n.startswith(mo.lower()[:3])), None)
        if m:
            out.append({"date": date(int(yr), m, int(dy)).isoformat(), "kind": "cpi", "label": "Inflation report (CPI)"})
    return out


def main() -> None:
    old = json.loads(OUT.read_text()) if OUT.exists() else {"events": []}
    got, problems = {}, []
    try:
        got["fed"] = parse_fed(_get(FED))
    except Exception as e:
        problems.append(f"fed: {type(e).__name__}")
    # Both BLS sources, merged: the calendar feed covers about a year, the CPI schedule page also lists next year's.
    cpi = {}
    for name, url, parse in (("cpi ics", BLS_ICS, parse_bls_ics), ("cpi table", BLS_CPI, parse_bls_table)):
        try:
            cpi.update({e["date"]: e for e in parse(_get(url))})
        except Exception as e:
            problems.append(f"{name}: {type(e).__name__}")
    got["cpi"] = sorted(cpi.values(), key=lambda e: e["date"])
    for kind in ("fed", "cpi"):
        if not got.get(kind):
            problems.append(f"{kind}: nothing parsed, kept the old dates")
            got[kind] = [e for e in old["events"] if e["kind"] == kind]
    events = sorted(got["fed"] + got["cpi"], key=lambda e: (e["date"], e["kind"]))
    res = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "events": events, "problems": problems}
    upcoming = [e for e in events if e["date"] >= date.today().isoformat()][:6]
    print(f"{len(got['fed'])} Fed decisions, {len(got['cpi'])} CPI reports; next: {upcoming}; problems: {problems}")
    if not PROBE and events:
        OUT.write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
