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


def fake_rivals(site: Path) -> None:
    """Fake rival scoreboards (artificial team names only), served by the local test server under fake/<team>/.
    Qxteam started with us and names one bot differently (mapped back with "slots") plus a bot only it has; Zyteam
    started two days earlier (so the page compares from the common start, read from its bots' curves) and lacks one
    of our bots. Wvteam's address is an outside host, which the test answers with 404 (the "couldn't reach" path)."""
    reh = next(x for x in json.loads((site / "data" / "summary.json").read_text())["seasons"] if x["id"] == "rehearsal")
    bots = [c for c in reh["competitors"] if not c.get("pending")]
    for k, (team, start) in enumerate((("qxteam", reh["start"]), ("zyteam", "2026-12-19T09:30:00-05:00"))):
        comps, root = [], site / "fake" / team / "data"
        (root / "rehearsal").mkdir(parents=True, exist_ok=True)
        for j, c in enumerate(bots[: len(bots) - k]):
            r = 0.0 if c.get("benchmark") else round(((j * 7 + k * 5) % 11 - 5) / 300, 4)
            cid = "rocket" if (team, c["id"]) == ("qxteam", "moonshot") else c["id"]
            comps.append({"id": cid, "name": f"{team[:2].title()} {c['name']}"[:40], "benchmark": bool(c.get("benchmark")),
                          "after_tax": round(100000 * (1 + r), 2), "return_pct": str(r) if j == 2 else r,   # a string: read from after_tax
                          "detail": f"rehearsal/{cid}.json", "started": True})
            curve = [["2026-12-19T16:00:00-05:00", 100000, 100000], ["2026-12-20T16:00:00-05:00", 101000, 101000],
                     ["2026-12-22T16:00:00-05:00", 0, comps[-1]["after_tax"]]]
            (root / "rehearsal" / f"{cid}.json").write_text(json.dumps({"curve": curve}))
        if team == "qxteam":
            comps.append({"id": "qxonly", "name": "Qx Lonely", "after_tax": 100500, "return_pct": 0.005, "started": True})
        (root / "summary.json").write_text(json.dumps({"generated": reh["start"], "seasons": [
            {"id": "rehearsal", "mode": "rehearsal", "start": start, "starting_cash": 100000, "competitors": comps},
            {"id": "season-1", "mode": "official", "competitors": [{"id": "x", "name": "Not yet", "started": False}]}]}))


# Rivals panel scenarios: (rivals list, team score rule, text that must show, CSS selector that must exist).
RIVAL_CASES = {
    "one": (["Qxteam"], "average", "Bot vs bot", ".vs .rope"),
    "three": (["Qxteam", "Zyteam"], "average", "Only on Team", ".pod .p3"),
    "one-down": (["Qxteam", "Wvteam"], "average", "Couldn't reach Team Wvteam", ".vs .rope"),
    "three-down": (["Qxteam", "Zyteam", "Wvteam"], "best", "Couldn't reach Team Wvteam", ".pod .p3"),
}


DOWN = urlunsplit(("https", "wvteam.github.io", "/arena/", "", ""))   # an outside host: the test answers it with 404


def rivals_problems(page, site: Path, url: str, tag: str, out: Path) -> list[str]:
    """Load the Leaderboard with each set of fake rivals and check the Rivals panel."""
    f = site / "data" / "summary.json"
    original, problems = f.read_text(), []
    try:
        for case, (names, rule, must, sel) in RIVAL_CASES.items():
            summ = json.loads(original)
            summ["rivals"] = [{"name": n, "scoreboard_url": f"{url}fake/{n.lower()}/" if n != "Wvteam" else DOWN, **({"slots": {"rocket": "moonshot"}} if n == "Qxteam" else {})} for n in names]
            summ["rivals_rule"] = rule
            f.write_text(json.dumps(summ))
            page.goto(url)
            page.wait_for_function("() => { const r = document.querySelector('#rivals'); return r && !/Loading/.test(r.innerText) && r.innerText.length > 40; }", timeout=8000)
            page.wait_for_timeout(300)
            text = page.inner_text("#rivals")
            where = f"{tag}/rivals-{case}"
            if must not in text or not page.locator(f"#rivals {sel}").count():
                problems.append(f"{where}: expected '{must}' and {sel}")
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
                teams = set(page.eval_on_selector_all("#rivals tbody tr td:nth-child(3)", "es => es.map(e => e.innerText.trim())"))
                if teams != {"Zyteam"}:
                    problems.append(f"{where}: team filter shows {sorted(teams)}")
            page.locator("#rivals-wrap").screenshot(path=str(out / f"rivals-{case}-{tag.replace('/', '-')}.png"))
    finally:
        f.write_text(original)
    return problems


def build_site(tmp: Path) -> Path:
    import dry_run
    store = tmp / "store"
    dry_run.run(str(store), days=2)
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
    fake_rivals(site)
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=str(site))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = urlunsplit(("http", f"{srv.server_address[0]}:{srv.server_address[1]}", "/", "", ""))   # local test server only
    problems = []
    with sync_playwright() as p:
        exe = os.environ.get("CHROMIUM_PATH")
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
                        if len(text.strip()) < 80 or bad:
                            problems.append(f"{name}/{scheme}/{season or 'default'}/{tab}: looks empty or broken"
                                            + (f" (shows '{bad.group(1)}')" if bad else f" ({len(text)} chars)"))
                        if season:
                            page.screenshot(path=str(out / f"{name}-{scheme}-{tab}.png"), full_page=(name == "desktop"))
                        if tab == "family" and not season:
                            problems += [f"{name}/{scheme}/family: {x}" for x in league_replay_problems(page)]
                problems += rivals_problems(page, site, url, f"{name}/{scheme}", out)
                problems += [f"{name}/{scheme}: script error: {e}" for e in errs]
                ctx.close()
        b.close()
    srv.shutdown()
    print("\n".join(problems) or f"website check passed: {len(TABS)} tabs x phone/desktop x light/dark")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
