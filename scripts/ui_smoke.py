"""Website check: open every tab on a phone and a desktop, in light and dark mode, and fail on any error.

    python scripts/ui_smoke.py [out_dir]          # screenshots go to out_dir (default out/ui)

Builds sample data with the dress rehearsal (scripts/dry_run.py), serves dashboard/ locally, and checks that every
tab renders real content with no script errors. Runs in CI on every change.
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
from urllib.parse import urlunsplit
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
TABS = ["board", "bots", "family", "learn", "about"]


# Lightweight accessibility checks on the visible tab (no extra dependency): names for controls, labels for inputs,
# text for images and charts, no skipped heading levels, a page language, and no hijacked tab order.
A11Y = """(sel) => {
  const root = document.querySelector(sel), out = [];
  const vis = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length) && getComputedStyle(e).visibility !== 'hidden';
  const nameOf = e => (e.getAttribute('aria-label') || e.getAttribute('title') || e.textContent || '').trim()
    || (e.getAttribute('aria-labelledby') || '').split(' ').map(i => document.getElementById(i)?.textContent || '').join('').trim();
  if (!document.documentElement.lang) out.push('page has no lang attribute');
  for (const e of root.querySelectorAll('button, a[href], [role=button], [role=tab]'))
    if (vis(e) && !nameOf(e)) out.push(`${e.tagName.toLowerCase()} without a readable name: ${e.outerHTML.slice(0, 80)}`);
  for (const e of root.querySelectorAll('input:not([type=hidden]), select, textarea'))
    if (vis(e) && !(e.labels && e.labels.length) && !e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby'))
      out.push(`unlabeled ${e.tagName.toLowerCase()}: ${e.outerHTML.slice(0, 80)}`);
  for (const e of root.querySelectorAll('img')) if (!e.hasAttribute('alt')) out.push(`image without alt: ${e.outerHTML.slice(0, 80)}`);
  for (const e of root.querySelectorAll('svg')) {
    const big = e.getBoundingClientRect().width > 60;
    if (vis(e) && big && !e.getAttribute('aria-label') && e.getAttribute('aria-hidden') !== 'true' && !e.closest('[aria-hidden=true],[role=img][aria-label]'))
      out.push(`chart without a text description: ${(e.getAttribute('class') || 'svg')}`);
  }
  let last = 1;
  for (const h of root.querySelectorAll('h1,h2,h3,h4,h5,h6')) {
    if (!vis(h)) continue;
    const n = +h.tagName[1];
    if (n > last + 1) out.push(`heading jumps from h${last} to h${n}: ${h.textContent.trim().slice(0, 40)}`);
    last = n;
  }
  for (const e of root.querySelectorAll('[tabindex]')) if (+e.getAttribute('tabindex') > 0) out.push(`positive tabindex: ${e.outerHTML.slice(0, 60)}`);
  return [...new Set(out)].slice(0, 10);
}"""


# Race lanes: the value and its note ("+$1,451 vs S&P") must stay inside the lane. A nowrap note in a narrow column
# spills past the card's edge without making the page scroll, so the sideways-scroll check misses it (Dec 25).
LANE_SPILL = """(sel) => [...document.querySelectorAll(sel + ' .lane')].filter(l => l.offsetParent).flatMap(l => {
  const box = l.getBoundingClientRect();
  return [...l.querySelectorAll('.lane-val, .lane-val small')].filter(e => {
    const r = e.getBoundingClientRect(), w = e.scrollWidth - e.clientWidth;
    return r.right > box.right + 1 || r.left < box.left - 1 || w > 1;
  }).map(() => l.getAttribute('aria-label').split(':')[0].length + '-letter name');
})"""


# Layout (UX review Dec 28, backlog U2): text that runs past the screen's edge, unless it sits in a sideways scroller on
# purpose (chip rows, wide trade tables), and text clipped by overflow: hidden without an ellipsis. Names the element by
# tag, class and its first words (public site text only).
LAYOUT = """(sel) => {
  const root = document.querySelector(sel); if (!root) return [];
  const W = document.documentElement.clientWidth, out = new Set();
  const scroller = e => { for (let p = e.parentElement; p && p !== root; p = p.parentElement) { const o = getComputedStyle(p).overflowX; if (o === "auto" || o === "scroll") return true; } return false; };
  const desc = e => e.tagName.toLowerCase() + (typeof e.className === "string" && e.className ? "." + e.className.trim().split(/\\s+/)[0] : "") + ' "' + (e.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 24) + '"';
  for (const e of root.querySelectorAll("*")) {
    if (!e.offsetParent || e.closest("details:not([open])")) continue;
    if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (r.width && r.right > W + 1 && !scroller(e)) out.add("runs past the screen edge: " + desc(e));
    if ((s.overflowX === "hidden" || s.overflowX === "clip") && s.textOverflow !== "ellipsis" && e.scrollWidth > e.clientWidth + 2)
      out.add("text clipped: " + desc(e));
  }
  return [...out];
}"""


def roster_problems(page, tab: str) -> list[str]:
    """Every bot and player is listed where people look for them (owner, Jan 1: Distortion was missing from the Bots
    tab, the cup and the Bots corner, and Tech Check from the League standings, after they were added). Names come
    from the site's own summary.json, so a new bot or player is checked without editing this test."""
    js = r"""async ([tab]) => {
      const sum = await fetch("data/summary.json").then(r => r.json()).catch(() => ({}));
      const seasons = sum.seasons || [];
      const s1 = seasons.find(s => s.mode === "official"), lg = seasons.find(s => s.mode === "family");
      const bots = s1 ? s1.competitors.filter(c => !c.benchmark && !c.pending).map(c => c.name) : [];
      const players = lg ? lg.competitors.filter(c => !c.benchmark).map(c => c.name) : [];
      const txt = sel => [...document.querySelectorAll(sel)].map(e => e.innerText).join("\n");
      const need = tab === "board" ? [["#cards", bots, "the cup cards"], ["#race", bots, "the race"]]
        : tab === "bots" ? [["#bot-pick", bots, "the bot picker"]]
        : tab === "family" ? [[".lg-stand", players, "the League standings"], [".bots-corner", bots, "the Bots corner"]] : [];
      const out = [];
      for (const [sel, names, where] of need) {
        if (!document.querySelector(sel)) continue;
        const t = txt(sel), miss = names.filter(n => !t.includes(n));
        if (miss.length) out.push(`${where} is missing ${miss.join(", ")}`);
      }
      return out;
    }"""
    return page.evaluate(js, [tab])


def league_player_popup_problems(page) -> list[str]:
    """Clicking a League player opens that player's quick view (their portfolio, not a bot's empty template), and its
    button lands on the player's own card on the League tab (Dec 26: it opened Moonshot's profile)."""
    lanes = page.locator("#tab-family .lane:not(.pending)")
    names = [lanes.nth(i).get_attribute("aria-label").split(":")[0] for i in range(lanes.count())]
    i = next((k for k, n in enumerate(names) if not n.startswith("S&P 500")), None)
    if i is None:
        return []
    out = []
    lanes.nth(i).click()
    page.wait_for_timeout(200)
    dlg = page.locator("#quick")
    text = dlg.inner_text() if dlg.is_visible() else ""
    if "Their portfolio" not in text or names[i] not in text:
        out.append("a League player's popup does not show that player's portfolio")
    btn = dlg.get_by_role("button", name="See their card")
    if not btn.count():
        return out + ["a League player's popup has no 'See their card' button"]
    btn.click()
    page.wait_for_timeout(600)
    if not page.locator("#tab-family").is_visible() or not page.locator("#tab-family .fam-card.hl").count():
        out.append("'See their card' did not land on the player's card on the League tab")
    elif names[i] not in page.locator("#tab-family .fam-card.hl").inner_text():
        out.append("'See their card' highlighted another player's card")
    return out


def league_replay_problems(page) -> list[str]:
    """The League race replays the League's own days: rewound to its first day, the players show that day's values,
    not a flat $100,000 each (which is what reading the bots' season instead of the League's looked like)."""
    sel = "#tab-family .replay input"
    if not page.locator(sel).count():
        return []
    page.eval_on_selector(sel, "e => { e.value = 0; e.dispatchEvent(new Event('input')); }")
    labels = page.eval_on_selector_all("#tab-family .lane:not(.pending)", "es => es.map(e => e.getAttribute('aria-label'))")
    page.eval_on_selector(sel, "e => { e.value = e.max; e.dispatchEvent(new Event('input')); }")
    players = [x for x in labels if not x.startswith("S&P 500")]
    if players and all(x.endswith(": $100,000 after tax") for x in players):
        return ["League replay shows every player at $100,000 on its first day (wrong season's dates)"]
    return []


def fake_rivals(site: Path) -> dict:
    """Fake rival teams (artificial names only), built the way the workflows build data/rivals.json: each fake
    scoreboard goes through arena.rivals.sanitize and fair_start, only the network fetch is skipped.
    Qxteam started with us and names one bot differently (mapped back with "slots") plus a bot only it has, and one
    return arrives as a string; Zyteam started two days earlier (so the page compares from the common start) and
    lacks one of our bots. Wvteam is unreachable."""
    from arena import rivals
    reh = next(x for x in json.loads((site / "data" / "summary.json").read_text())["seasons"] if x["id"] == "rehearsal")
    bots = [c for c in reh["competitors"] if not c.get("pending")]
    teams, curves = {}, {}
    for k, (team, start) in enumerate((("Qxteam", reh["start"]), ("Zyteam", "2026-12-19T09:30:00-05:00"))):
        comps = []
        for j, c in enumerate(bots[: len(bots) - k]):
            r = 0.0 if c.get("benchmark") else round(((j * 7 + k * 5) % 11 - 5) / 300, 4)
            cid = "rocket" if (team, c["id"]) == ("Qxteam", "moonshot") else c["id"]
            comps.append({"id": cid, "name": f"{team[:2]} {c['name']}"[:40], "benchmark": bool(c.get("benchmark")),
                          "after_tax": round(100000 * (1 + r), 2), "return_pct": str(r) if j == 2 else r,
                          "detail": f"rehearsal/{cid}.json", "started": True})
            curves[f"{team}/rehearsal/{cid}.json"] = {"curve": [["2026-12-19T16:00:00-05:00", 100000, 100000],
                ["2026-12-20T16:00:00-05:00", 101000, 101000], ["2026-12-22T16:00:00-05:00", 0, comps[-1]["after_tax"]]]}
        if team == "Qxteam":
            comps.append({"id": "qxonly", "name": "Qx Lonely", "after_tax": 100500, "return_pct": 0.005, "started": True})
        t = rivals.sanitize({"seasons": [{"id": "rehearsal", "mode": "rehearsal", "start": start, "starting_cash": 100000, "competitors": comps}]},
                            {"rocket": "moonshot"} if team == "Qxteam" else None, official=False)
        t.update(name=team, fetched_at=reh["start"], _base=team + "/", _host="")
        teams[team] = t
    rivals.fair_start(list(teams.values()), reh["start"][:10], get=lambda u, host: curves[u])
    for t in teams.values():
        t.pop("_base"), t.pop("_host")
        for b in t["bots"]:
            b.pop("detail", None)
    # A team whose Season 1 has started while ours shows the practice run: named plainly, never "fair start".
    teams["Sxteam"] = {**json.loads(json.dumps(teams["Qxteam"])), "name": "Sxteam", "official": True, "start": "2026-12-19"}
    # Not sanitized (as if a bad file got through): the page must still cope, never crash or show Infinity.
    teams["Hostile"] = {"name": "Hostile", "start": "2026-12-21", "starting_cash": 100000, "bots": [
        {"id": "__proto__", "name": "Hx Proto", "r": 0.01, "at": 101000}, {"id": "constructor", "name": "Hx Ctor", "r": 0.02, "at": 102000},
        {"id": "toString", "slot": "__proto__", "name": "Hx Str", "r": 0.03, "at": 103000}, {"id": "bad id!", "name": "Hx Bad", "r": 0.5},
        {"id": "huge", "name": "Hx Huge", "r": 1e300}, {"id": "word", "name": "Hx Word", "r": "0.1"}]}
    teams["Broke"] = {"name": "Broke", "start": "2026-12-21", "starting_cash": 0, "bots": [{"id": "steady", "name": "Bk Steady", "r": 0.1, "at": 5}]}
    return teams


# Rivals panel scenarios: (teams, team score rule, text that must show, CSS selector that must exist).
RIVAL_CASES = {
    "one": (["Qxteam"], "average", "Bot vs bot", ".vs .rope"),
    "three": (["Qxteam", "Zyteam"], "average", "Only on ", ".pod .p3"),
    "one-down": (["Qxteam", "Wvteam"], "average", "Couldn't reach Wvteam", ".vs .rope"),
    "three-down": (["Qxteam", "Zyteam", "Wvteam"], "best", "Couldn't reach Wvteam", ".pod .p3"),
    "mismatch": (["Zyteam", "Sxteam"], "total", "Not the same run", ".pod .p3"),
    "hostile": (["Hostile", "Broke"], "average", "Broke's scoreboard isn't in a shape", ".vs .rope"),
}


def rivals_problems(page, site: Path, url: str, tag: str, out: Path, teams: dict) -> list[str]:
    """Load the Leaderboard with each set of fake rivals and check the Rivals panel."""
    f, rf = site / "data" / "summary.json", site / "data" / "rivals.json"
    original, original_r, problems = f.read_text(), rf.read_text(), []
    try:
        for case, (names, rule, must, sel) in RIVAL_CASES.items():
            summ = json.loads(original)
            summ["rivals"], summ["rivals_rule"] = [{"name": n} for n in names], rule
            f.write_text(json.dumps(summ))
            rf.write_text(json.dumps({"rule": rule, "teams": [teams.get(n, {"name": n, "error": "down"}) for n in names]}))
            page.goto(url)
            page.wait_for_function("() => { const r = document.querySelector('#rivals'); return r && !/Loading/.test(r.innerText) && r.innerText.length > 40; }", timeout=8000)
            page.wait_for_timeout(300)
            page.eval_on_selector_all("#rivals details.rv-more", "ds => ds.forEach(d => (d.open = true))")   # folded since Dec 29
            text = page.inner_text("#rivals")
            where = f"{tag}/rivals-{case}"
            if must not in text or not page.locator(f"#rivals {sel}").count():
                problems.append(f"{where}: expected '{must}' and {sel}")
            if case == "mismatch" and "Fair start" in text:
                problems.append(f"{where}: a fair start across different runs")
            if case == "three" and "Fair start" not in text:
                problems.append(f"{where}: no fair-start line although Zyteam started earlier")
            bad = re.search(r"\b(undefined|NaN|null|Infinity)\b", text)
            if bad:
                problems.append(f"{where}: shows '{bad.group(1)}'")
            for issue in page.evaluate(A11Y, "#rivals-wrap"):
                problems.append(f"{where}: accessibility: {issue}")
            if page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") > 2:
                problems.append(f"{where}: page scrolls sideways")
            if case == "three":   # the team filter on the combined table
                page.click("#rivals .table-view summary")
                page.click("#rivals .table-view .pill:has-text('Zyteam')")
                shown = set(page.eval_on_selector_all("#rivals tbody tr td:nth-child(3)", "es => es.map(e => e.innerText.trim())"))
                if shown != {"Zyteam"}:
                    problems.append(f"{where}: team filter shows {sorted(shown)}")
            full = page.eval_on_selector("#rivals", "e => e.textContent")   # includes the closed combined table
            if case == "hostile" and ("Hx Proto" not in full or "Hx Ctor" not in full or any(x in full for x in ("Hx Huge", "Hx Bad", "Hx Word", "Bk Steady"))):
                problems.append(f"{where}: odd ids must still show and bad numbers or ids must be dropped")
            page.locator("#rivals-wrap").screenshot(path=str(out / f"rivals-{case}-{tag.replace('/', '-')}.png"))
    finally:
        f.write_text(original)
        rf.write_text(original_r)
    return problems


# Crystal Ball's bet timeline draws its day lines at New York midnights and labels them with the New York date, so a
# viewer east of UTC (Berlin, Tokyo) sees the same days as everyone else (review L5, Dec 23).
TIMELINE_DAYS = """async () => {
  const m = await import('/js/insights.js'), out = [];
  const start = '2099-01-05T03:00:00Z', end = '2099-01-07T20:00:00Z';
  const box = m.betTimeline([{ start, end, stake: 100, status: 'won', gain: 50, q: 'Qxtown high above 40F?', side: 'yes' }]);
  const bar = box.querySelector('.tl-row line'), lo = Date.parse(start), hi = Date.parse(end);
  const x1 = +bar.getAttribute('x1'), x2 = +bar.getAttribute('x2');
  const lines = [...box.querySelectorAll('line.tl-day')], labels = [...box.querySelectorAll('text.pay-axis')].map(t => t.textContent);
  if (labels.join() !== 'Jan 5,Jan 6,Jan 7') out.push('day labels ' + labels.join(' / ') + ' (want Jan 5 / Jan 6 / Jan 7)');
  lines.forEach((l, i) => {
    const t = lo + (+l.getAttribute('x1') - x1) / (x2 - x1) * (hi - lo);
    const hm = new Date(t).toLocaleTimeString('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit' });
    if (hm !== '00:00') out.push(`day line ${i + 1} is at ${hm} New York time, not midnight`);
  });
  return out;
}"""


def timeline_day_problems(browser, url: str) -> list[str]:
    out = []
    for tz in ("Europe/Berlin", "Asia/Tokyo", "America/Los_Angeles"):
        ctx = browser.new_context(timezone_id=tz)
        page = ctx.new_page()
        page.route(lambda u: not u.startswith(url), lambda r: r.fulfill(status=404, body="not available in tests"))
        page.goto(url)
        out += [f"bet timeline in {tz}: {x}" for x in page.evaluate(TIMELINE_DAYS)]
        ctx.close()
    return out


# The market-hours banner (P-20261224-1), decided in the browser from the calendar dates: visitors in any time zone
# get New York's day. A hand-made calendar, so the check doesn't depend on today's date.
MARKET_CAL = {"until": "2027-01-20", "closed": {"2026-12-25": "Christmas", "2027-01-01": "New Year's Day",
                                                "2027-01-18": "Martin Luther King Jr. Day"}, "half": {"2026-12-24": "13:00"}}
MARKET_CASES = (
    ("2026-12-25T17:00:00Z", "Stock market closed today (Christmas). Crystal Ball and crypto still trade."),
    ("2026-12-26T17:00:00Z", "Stock market closed for the weekend. It opens Monday at 9:30 AM ET. Crystal Ball and crypto still trade."),
    ("2027-01-16T17:00:00Z", "Stock market closed for the weekend. It opens Tuesday at 9:30 AM ET. Crystal Ball and crypto still trade."),
    ("2026-12-24T15:00:00Z", "Half day: the stock market closes at 1 PM ET today."),
    ("2026-12-24T19:30:00Z", "Half day: the stock market closed at 1 PM ET today. Crystal Ball and crypto still trade."),
    ("2026-12-25T04:00:00Z", "Half day: the stock market closed at 1 PM ET today. Crystal Ball and crypto still trade."),
    ("2026-12-28T15:00:00Z", ""),
    ("2027-02-06T17:00:00Z", ""),   # past the calendar's end: say nothing
)


# Crystal Ball on a closed stock-market day (P-20261226-2): its biggest settled bet of that New York day, never one
# from another day (the 23:55 ET settle is Dec 26 in UTC but Dec 25 in New York; the Dec 24 one is a day early).
CB_MOVES = [
    {"time": "2026-12-25T10:05:00-05:00", "side": "settle", "sym": "Qx wins", "gain": 3200.0, "bot": "crystal"},
    {"time": "2026-12-25T23:55:00-05:00", "side": "settle", "sym": "Qy wins by over 5.5 points?", "gain": -13889.26, "bot": "crystal"},
    {"time": "2026-12-24T12:00:00-05:00", "side": "settle", "sym": "Qz wins", "gain": 50000.0, "bot": "crystal"},
    {"time": "2026-12-25T11:00:00-05:00", "side": "buy", "sym": "Qw wins", "bot": "crystal"},
]
CB_CASES = (
    ("2026-12-25T17:00:00Z", "Markets closed today; Crystal Ball's bets on games still settle. Biggest today: lost $13,889 on \"Qy wins by over 5.5 points?\"."),
    ("2026-12-26T17:00:00Z", "Markets closed today; Crystal Ball's bets on games still settle."),
    ("2026-12-24T15:00:00Z", ""),   # half day: the market is open
    ("2026-12-28T15:00:00Z", ""),
)


# The header's live light (js/leaderboard.js liveLight, Dec 30): (visitor clock, lateBy's answer, wanted text).
LIVE_CASES = [("2027-01-05T15:10:00Z", None, "Live · updated 5 min ago"),
              ("2027-01-05T22:05:00Z", None, "Market closed · updated 7 hr ago"),
              ("2027-01-05T20:05:00Z", "5 hours", "Updates late · last 5 hr ago"),
              ("2027-01-18T15:10:00Z", None, "Market closed · updated 5 min ago"),      # a market holiday
              ("2027-04-05T15:10:00Z", None, "Between races · updated 90 days ago")]


def market_day_problems(browser, url: str) -> list[str]:
    out = []
    for tz in ("Asia/Tokyo", "America/Los_Angeles"):
        ctx = browser.new_context(timezone_id=tz)
        page = ctx.new_page()
        page.route(lambda u: not u.startswith(url), lambda r: r.fulfill(status=404, body="not available in tests"))
        page.goto(url)
        got = page.evaluate("""async ([cal, cases]) => {
            const m = await import("./js/leaderboard.js");
            return cases.map(([t]) => m.marketDayText(cal, new Date(t)));
        }""", [MARKET_CAL, [list(c) for c in MARKET_CASES]])
        out += [f"market banner in {tz} at {t}: got {g!r}, wanted {w!r}" for (t, w), g in zip(MARKET_CASES, got) if g != w]
        got = page.evaluate("""async ([cal, moves, cases]) => {
            const m = await import("./js/leaderboard.js");
            return cases.map(([t]) => m.crystalClosedLine(cal, moves, new Date(t)));
        }""", [MARKET_CAL, CB_MOVES, [list(c) for c in CB_CASES]])
        out += [f"Crystal Ball closed-day line in {tz} at {t}: got {g!r}, wanted {w!r}" for (t, w), g in zip(CB_CASES, got) if g != w]
        got = page.evaluate("""async (cases) => {
            const m = await import("./js/leaderboard.js");
            const sum = { tick: { time: "2027-01-05T10:05:00-05:00" }, market_day: { closed: { "2027-01-18": "Martin Luther King Jr. Day" } },
                          seasons: [{ mode: "official", start: "2027-01-04T09:30:00-05:00", end: "2027-04-02T16:00:00-04:00" }] };
            return cases.map(([t, late]) => m.liveLight(t.startsWith("2027-01-18") ? { ...sum, tick: { time: "2027-01-18T10:05:00-05:00" } } : sum, late, new Date(t)).text);
        }""", [list(c) for c in LIVE_CASES])
        out += [f"live light in {tz} at {c[0]}: got {g!r}, wanted {c[2]!r}" for c, g in zip(LIVE_CASES, got) if g != c[2]]
        ctx.close()
    return out


def status_file(store: Path) -> None:
    """The tick's self-check output (site/status.json) for the sample store, as scripts/tick_status.sh writes it."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from arena import monitor
    old = os.environ.get("STORE_DIR")
    os.environ["STORE_DIR"] = str(store)
    try:
        monitor.write_status(store, monitor.status())
    finally:
        if old is None:
            os.environ.pop("STORE_DIR", None)
        else:
            os.environ["STORE_DIR"] = old


def preview_problems(page, where: str, out: Path, full: bool) -> list[str]:
    """The Season 1 preview (P-20261225-2): linked from the Leaderboard until the opening bell (by this machine's
    clock), and always from About; every bot and the S&P 500 with a goal line, a chance line and the no-promises line."""
    problems = []
    page.click('[data-tab="board"]')
    page.wait_for_timeout(300)
    before = page.evaluate("() => { const s = document.querySelector('#preview-cta'); return s ? !s.hidden : null; }")
    upcoming = page.evaluate("async () => { const r = await fetch('data/summary.json'); const j = await r.json();"
                             " const s = j.seasons.find(x => x.mode === 'official'); return !!s && Date.now() < new Date(s.start); }")
    if before is None or before != upcoming:
        problems.append(f"{where}/preview: the Leaderboard link should show exactly until Season 1 starts (shown={before}, upcoming={upcoming})")
    for how in (["#preview-cta a"] if before else []) + ['#tab-about a[href="#preview"]']:
        if how.startswith("#tab-about"):
            page.click('[data-tab="about"]')
            page.wait_for_timeout(300)
        page.click(how)
        page.wait_for_timeout(700)
        text = page.inner_text("#tab-preview") if page.is_visible("#tab-preview") else ""
        bad = re.search(r"\b(undefined|NaN|null)\b", text)
        need = ["Moonshot", "Harmony", "Crystal Ball", "S&P 500", "Goal:", "Chance:", "aren't a promise", "pretend money"]
        miss = [w for w in need if w not in text]
        if len(text.strip()) < 400 or bad or miss:
            problems.append(f"{where}/preview via {how}: looks empty or broken"
                            + (f" (shows '{bad.group(1)}')" if bad else f" (missing {miss})" if miss else f" ({len(text)} chars)"))
        if "\u2014" in text:
            problems.append(f"{where}/preview: has an em dash")
    problems += [f"{where}/preview: accessibility: {x}" for x in page.evaluate(A11Y, "#tab-preview")]
    problems += [f"{where}/preview: layout: {x}" for x in page.evaluate(LAYOUT, "#tab-preview")]
    wide = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    if wide > 2:
        problems.append(f"{where}/preview: page scrolls sideways by {wide}px")
    page.screenshot(path=str(out / f"{where.replace('/', '-')}-preview.png"), full_page=full)
    page.click('#tab-preview a[href="#about"]')
    page.wait_for_timeout(300)
    if not page.is_visible("#tab-about"):
        problems.append(f"{where}/preview: 'Back to About' did not go back")
    return problems


def build_site(tmp: Path) -> Path:
    import dry_run
    store = tmp / "store"
    dry_run.run(str(store), days=2)
    status_file(store)
    site = tmp / "site"
    shutil.copytree(ROOT / "dashboard", site)
    shutil.copytree(store / "site", site / "data")
    return site


def main(out_dir: str = "out/ui") -> int:
    from playwright.sync_api import sync_playwright
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    site = build_site(tmp)
    teams = fake_rivals(site)
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=str(site))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = urlunsplit(("http", f"{srv.server_address[0]}:{srv.server_address[1]}", "/", "", ""))   # local test server only
    problems = []
    with sync_playwright() as p:
        from arena.env import chromium_path
        exe = chromium_path()   # CHROMIUM_PATH, else a cloud session's preinstalled browser; Actions uses its own
        b = p.chromium.launch(**({"executable_path": exe} if exe else {}))
        for name, opts in (("phone", {**p.devices["iPhone 14"]}), ("desktop", {"viewport": {"width": 1280, "height": 900}})):
            for scheme in ("light", "dark"):
                ctx = b.new_context(**opts, color_scheme=scheme)
                page = ctx.new_page()
                # Hermetic: only the local test server answers. Outside sites (a rival's scoreboard) get a clean 404,
                # which also exercises the "couldn't load" path.
                page.route(lambda u: not u.startswith(url), lambda r: r.fulfill(status=404, body="not available in tests"))
                errs = []
                page.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
                page.on("console", lambda m, errs=errs: errs.append(m.text) if m.type == "error" and not (
                    m.text.startswith("Failed to load resource") and not (m.location or {}).get("url", url).startswith(url)) else None)
                page.goto(url)
                page.wait_for_timeout(900)
                # The default season first (what visitors see; bots may not have started), then the practice run.
                for season in (None, "rehearsal"):
                    if season:
                        page.click('[data-tab="board"]')
                        page.wait_for_timeout(300)
                        btn = page.locator("#season-switch button", has_text="Practice run")
                        if btn.count():
                            btn.first.click()
                        page.wait_for_timeout(600)
                    for tab in TABS:
                        page.click(f'[data-tab="{tab}"]')
                        page.wait_for_timeout(700)
                        text = page.inner_text(f"#tab-{tab}")
                        bad = re.search(r"\b(undefined|NaN|null)\b", text)
                        for issue in page.evaluate(A11Y, f"#tab-{tab}"):
                            problems.append(f"{name}/{scheme}/{season or 'default'}/{tab}: accessibility: {issue}")
                        wide = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                        if wide > 2:
                            problems.append(f"{name}/{scheme}/{season or 'default'}/{tab}: page scrolls sideways by {wide}px")
                        for x in page.evaluate(LAYOUT, f"#tab-{tab}"):
                            problems.append(f"{name}/{scheme}/{season or 'default'}/{tab}: layout: {x}")
                        for who in page.evaluate(LANE_SPILL, f"#tab-{tab}"):
                            problems.append(f"{name}/{scheme}/{season or 'default'}/{tab}: a race lane's value or note pokes out of its lane ({who})")
                        if len(text.strip()) < 80 or bad:
                            problems.append(f"{name}/{scheme}/{season or 'default'}/{tab}: looks empty or broken"
                                            + (f" (shows '{bad.group(1)}')" if bad else f" ({len(text)} chars)"))
                        if season:
                            page.screenshot(path=str(out / f"{name}-{scheme}-{tab}.png"), full_page=(name == "desktop"))
                        if not season:
                            problems += [f"{name}/{scheme}/{tab}: {x}" for x in roster_problems(page, tab)]
                        if tab == "family" and not season:
                            problems += [f"{name}/{scheme}/family: {x}" for x in league_replay_problems(page)]
                            problems += [f"{name}/{scheme}/family: {x}" for x in league_player_popup_problems(page)]
                # The System status line (About tab): filled from data/status.json, never left at "Checking...".
                page.click('[data-tab="about"]')
                line = page.inner_text("#system-status")
                if line.strip() in ("", "Checking...") or not re.search(r"checked|System status", line):
                    problems.append(f"{name}/{scheme}/about: system status line not filled ({line[:60]!r})")
                # The practice wrap-up (P-20261223-1): no tab button of its own, opened from About by its link.
                page.click('[data-tab="about"]')
                page.click('#tab-about a[href="#practice"]')
                page.wait_for_timeout(700)
                text = page.inner_text("#tab-practice") if page.is_visible("#tab-practice") else ""
                bad = re.search(r"\b(undefined|NaN|null)\b", text)
                if len(text.strip()) < 200 or bad or "Bugs practice caught" not in text:
                    problems.append(f"{name}/{scheme}/practice wrap-up: looks empty or broken"
                                    + (f" (shows '{bad.group(1)}')" if bad else f" ({len(text)} chars)"))
                problems += [f"{name}/{scheme}/practice wrap-up: accessibility: {x}" for x in page.evaluate(A11Y, "#tab-practice")]
                problems += [f"{name}/{scheme}/practice wrap-up: layout: {x}" for x in page.evaluate(LAYOUT, "#tab-practice")]
                page.screenshot(path=str(out / f"{name}-{scheme}-practice.png"), full_page=(name == "desktop"))
                page.click('#tab-practice a[href="#about"]')
                page.wait_for_timeout(300)
                if not page.is_visible("#tab-about"):
                    problems.append(f"{name}/{scheme}/practice wrap-up: 'Back to About' did not go back")
                problems += preview_problems(page, f"{name}/{scheme}", out, name == "desktop")
                problems += rivals_problems(page, site, url, f"{name}/{scheme}", out, teams)
                problems += [f"{name}/{scheme}: script error: {e}" for e in errs]
                ctx.close()
        problems += timeline_day_problems(b, url)
        problems += market_day_problems(b, url)
        b.close()
    srv.shutdown()
    print("\n".join(problems) or f"website check passed: {len(TABS)} tabs x phone/desktop x light/dark")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
