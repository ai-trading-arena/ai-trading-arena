"""Website check: open every tab on a phone and a desktop, in light and dark mode, and fail on any error.

    python scripts/ui_smoke.py [out_dir]          # screenshots go to out_dir (default out/ui)

Builds sample data with the dress rehearsal (scripts/dry_run.py), serves dashboard/ locally, and checks that every
tab renders real content with no script errors. Runs in CI on every change.
"""
from __future__ import annotations

import functools
import http.server
import os
import re
import shutil
import sys
import tempfile
import threading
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
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=str(site))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    from urllib.parse import urlunsplit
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
                problems += [f"{name}/{scheme}: script error: {e}" for e in errs]
                ctx.close()
        problems += timeline_day_problems(b, url)
        b.close()
    srv.shutdown()
    print("\n".join(problems) or f"website check passed: {len(TABS)} tabs x phone/desktop x light/dark")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
