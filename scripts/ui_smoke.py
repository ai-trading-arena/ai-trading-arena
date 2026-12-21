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
TABS = ["board", "bots", "family", "predictions", "learn", "about"]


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
                        wide = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                        if wide > 2:
                            problems.append(f"{name}/{scheme}/{season or 'default'}/{tab}: page scrolls sideways by {wide}px")
                        if len(text.strip()) < 80 or bad:
                            problems.append(f"{name}/{scheme}/{season or 'default'}/{tab}: looks empty or broken"
                                            + (f" (shows '{bad.group(1)}')" if bad else f" ({len(text)} chars)"))
                        if season:
                            page.screenshot(path=str(out / f"{name}-{scheme}-{tab}.png"), full_page=(name == "desktop"))
                problems += [f"{name}/{scheme}: script error: {e}" for e in errs]
                ctx.close()
        b.close()
    srv.shutdown()
    print("\n".join(problems) or f"website check passed: {len(TABS)} tabs x phone/desktop x light/dark")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
