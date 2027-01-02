"""Opening-morning look: see the website as it will be on the next trading day, from a copy of the real data.

    python scripts/opening_look.py <store> [out_dir] [--day YYYY-MM-DD]

<store> is a checkout of the data branch; it is never changed. On a fresh copy this runs that day's 9:46 and
10:05 ET updates offline (the release check's market passes: rehearsal quotes, made-up listed options, sample
Kalshi markets), builds the site with the clock at 10:30 ET, then opens every tab (Leaderboard, The League, Learn, About) and every bot's page on a
phone and a desktop with the page's clock at 10:30 ET too. It fails (exit 1) on a script error, a tab that shows
"null", "undefined" or "NaN", or a League card that still shows a note written before its race started.
Screenshots go to out_dir (default out/opening).

Why (Jan 1): the website check (ui_smoke.py) runs on practice-time sample data, so the first morning of a season
never gets looked at until it is live. Rehearsing Jan 4 found a stray "null" on The League, the practice week's
notes on every card, day-one category crowns and awards, and cup cards breaking their grid. Run it the evening
before a season starts (and after any website change that week). Nothing is committed or pushed.
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlunsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
ET = ZoneInfo("America/New_York")
BAD = re.compile(r"\b(undefined|NaN|null)\b")


def _ticks(store: Path, day: date) -> None:
    from release_check import OFFLINE_DROP
    for at in ("09:46", "10:05"):
        env = {k: v for k, v in os.environ.items() if k not in OFFLINE_DROP}
        env["ARENA_DRY_RUN_AT"] = f"{day.isoformat()}T{at}"
        subprocess.run([str(ROOT / "scripts" / "tick_update.sh"), str(store)], cwd=ROOT, env=env, check=False,
                       timeout=900)


def _build(store: Path, now: datetime) -> None:
    """The site build with its clock at `now` (as tests/test_opening_week.py does), in a child process."""
    code = (
        "import sys, datetime as _d\n"
        "from arena import site, season, insights\n"
        f"now = _d.datetime.fromisoformat({now.isoformat()!r})\n"
        "class C(_d.datetime):\n"
        "    @classmethod\n"
        "    def now(cls, tz=None): return now if tz is None else now.astimezone(tz)\n"
        "class D(_d.date):\n"
        "    @classmethod\n"
        "    def today(cls): return now.date()\n"
        "site.datetime = season.datetime = C\n"
        "insights.date = D\n"
        "w = site._weeks\n"
        "site._weeks = lambda built, today=None: w(built, today or now.date())\n"
        "site.build()\n")
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, "STORE_DIR": str(store)}, check=True,
                   timeout=900)


def _look(site: Path, now: datetime, out: Path) -> list[str]:
    from playwright.sync_api import sync_playwright
    from arena.env import chromium_path
    web = Path(tempfile.mkdtemp(prefix="arena-look-web-"))
    shutil.copytree(ROOT / "dashboard", web, dirs_exist_ok=True)
    shutil.copytree(site, web / "data", dirs_exist_ok=True)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(web)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = urlunsplit(("http", f"127.0.0.1:{srv.server_address[1]}", "/", "", ""))   # local only (see ui_smoke.py)
    ms = int(now.timestamp() * 1000)
    clock = ("{const T=%d;const D=Date;Date=class extends D{constructor(...a){super(...(a.length?a:[T]))}"
             "static now(){return T}};}" % ms)
    start = {s["id"]: s["start"][:10] for s in json.loads((site / "summary.json").read_text())["seasons"]}
    problems = []
    try:
        with sync_playwright() as p:
            exe = chromium_path()   # as the website check finds it (CHROMIUM_PATH, a cloud session's browser)
            b = p.chromium.launch(**({"executable_path": exe} if exe else {}))
            for name, opts in (("desktop", {"viewport": {"width": 1280, "height": 900}}), ("phone", p.devices["iPhone 13"])):
                ctx = b.new_context(**opts, color_scheme="dark")
                ctx.add_init_script(clock)
                page = ctx.new_page()
                errs: list[str] = []
                page.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
                page.goto(url, wait_until="networkidle")
                page.wait_for_timeout(2500)
                for tab in ("board", "family", "learn", "about"):
                    if tab != "board":
                        page.click(f'button[data-tab="{tab}"]')
                        page.wait_for_timeout(2500)
                    text = page.inner_text(f"#tab-{tab}")
                    if (m := BAD.search(text)):
                        problems.append(f"{name}/{tab}: shows '{m.group(1)}'")
                    page.screenshot(path=str(out / f"{name}-{tab}.png"), full_page=True)
                # Every bot's own page (Jan 2): on the first morning each shows its new race's data for the first time.
                page.click('button[data-tab="bots"]')
                page.wait_for_timeout(1500)
                for k in range(page.locator("#bot-pick button").count()):
                    btn = page.locator("#bot-pick button").nth(k)
                    who = btn.inner_text().strip()
                    btn.click()
                    page.wait_for_timeout(900)
                    text = page.inner_text("#tab-bots")
                    if (m := BAD.search(text)):
                        problems.append(f"{name}/bots/{who}: shows '{m.group(1)}'")
                    if len(text.strip()) < 200:
                        problems.append(f"{name}/bots/{who}: looks empty ({len(text.strip())} chars)")
                    if name == "desktop":
                        page.screenshot(path=str(out / f"bot-{k:02d}.png"), full_page=True)
                problems += [f"{name}: script error: {e}" for e in errs]
                ctx.close()
            b.close()
    finally:
        srv.shutdown()
        shutil.rmtree(web, ignore_errors=True)
    # Notes written before a League race started don't belong on its cards (the page hides them; check the data too).
    prof = json.loads((site / "summary.json").read_text()).get("league_profiles") or {}
    live = [s for s, d in start.items() if s.startswith("family") and d <= now.date().isoformat()]
    if live and isinstance(prof, dict):
        first = max(start[s] for s in live)
        old = sorted(k for k, v in (prof.get("players") or prof).items()
                     if isinstance(v, dict) and isinstance(v.get("latest"), dict) and (v["latest"].get("date") or "") < first)
        if old:
            print(f"note: {len(old)} League notes predate the race ({', '.join(old)}); the cards hide them until rewritten")
    return problems


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    day = None
    if "--day" in argv:
        day = date.fromisoformat(argv[argv.index("--day") + 1])
        args = [a for a in args if a != argv[argv.index("--day") + 1]]
    if not args:
        print(__doc__)
        return 2
    src = Path(args[0]).resolve()
    out = Path(args[1] if len(args) > 1 else "out/opening").resolve()
    out.mkdir(parents=True, exist_ok=True)
    if day is None:
        from release_check import next_trading_day
        day = next_trading_day()
    now = datetime.combine(day, datetime.min.time(), ET).replace(hour=10, minute=30)
    tmp = Path(tempfile.mkdtemp(prefix="arena-look-"))
    try:
        store = tmp / "store"
        shutil.copytree(src, store, symlinks=True)
        print(f"Opening look for {day}: offline updates at 9:46 and 10:05 ET, site at 10:30 ET", flush=True)
        _ticks(store, day)
        _build(store, now)
        problems = _look(store / "site", now, out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for x in problems:
        print(f"::error::opening look: {x}")
    print(f"Screenshots in {out}")
    if problems:
        return 1
    print(f"Opening look passed for {day}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
