"""Before/after proof for a change that must not alter the website (skill arena-safe-change, Dec 29).

    python scripts/site_snapshot.py take <dir> [--store <data-branch copy>]   # build the site with today's code, record it
    python scripts/site_snapshot.py compare <before dir> <after dir>          # exit 1 if anything differs

`take` builds the site from a copy of the data branch (default: a fresh `git archive origin/data`) with the code in this
checkout, then records, with a frozen clock (2026-12-29T06:00Z by default, SNAP_CLOCK to change):
  - shots/: all 5 tabs at phone (390) and desktop (1280), light and dark, full page (20 PNGs);
  - json/: every site JSON file (summary, per-bot files, rivals...);
  - tables.json: the exact HTML of every table on every tab with folded sections opened;
  - errors.json: page errors seen while rendering.
`compare` reports pixel differences (count and box), JSON differences (ignoring build timestamps) and table HTML
differences. A shot differing by SNAP_NOISE_PX pixels or fewer (default 300: dotted underlines shift between runs)
is reported but doesn't fail; set SNAP_NOISE_PX=0 to be strict. Needs Playwright's Chromium (preinstalled in Claude's sandbox).
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlunsplit

ROOT = Path(__file__).resolve().parents[1]
TABS = ["board", "bots", "family", "learn", "about"]
VIEWS = ((390, "light"), (390, "dark"), (1280, "light"), (1280, "dark"))
VOLATILE = {"generated", "built", "fetched_at", "updated_at", "now", "as_of"}


def _clock_script() -> str:
    t = os.environ.get("SNAP_CLOCK", "2026-12-29T06:00:00Z")
    return (f"const __T=new Date('{t}').getTime();const __D=Date;"
            "Date=class extends __D{constructor(...a){super(...(a.length?a:[__T]))}static now(){return __T}};")


def _store_copy(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(ROOT), "fetch", "-q", "origin", "data"], check=True)
    arch = subprocess.run(["git", "-C", str(ROOT), "archive", "origin/data"], check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=arch, check=True)
    return dest


def _serve(site: Path):
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(site)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def take(out: Path, store: Path | None) -> None:
    from playwright.sync_api import sync_playwright
    shutil.rmtree(out, ignore_errors=True)
    (out / "shots").mkdir(parents=True)
    work = Path(tempfile.mkdtemp(prefix="snap-"))
    src = store or _store_copy(work / "src")
    shutil.copytree(src, work / "store", dirs_exist_ok=True)
    env = {**os.environ, "STORE_DIR": str(work / "store")}
    env.pop("ARENA_ROSTER_FILE", None)
    r = subprocess.run([sys.executable, "-m", "arena.site"], cwd=ROOT, env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit("site build failed:\n" + r.stderr[-2000:])
    shutil.copytree(work / "store" / "site", out / "json")
    site = work / "web"
    shutil.copytree(ROOT / "dashboard", site)
    shutil.copytree(work / "store" / "site", site / "data")
    srv = _serve(site)
    url = urlunsplit(("http", f"{srv.server_address[0]}:{srv.server_address[1]}", "/", "", ""))   # local test server only
    errors, tables = [], {}
    exe = "/opt/pw-browsers/chromium"
    with sync_playwright() as p:
        b = p.chromium.launch(**({"executable_path": exe} if Path(exe).exists() else {}))
        for w, scheme in VIEWS:
            pg = b.new_page(viewport={"width": w, "height": 900}, color_scheme=scheme, device_scale_factor=1)
            pg.add_init_script(_clock_script())
            pg.route(lambda u: "127.0.0.1" not in u, lambda rt: rt.abort())
            pg.on("pageerror", lambda e: errors.append(str(e)[:300]))
            pg.goto(url)
            pg.wait_for_timeout(2000)
            for t in TABS:
                pg.click(f'[data-tab="{t}"]')
                pg.wait_for_timeout(1800)
                pg.screenshot(path=str(out / "shots" / f"{t}-{w}-{scheme}.png"), full_page=True)
                if (w, scheme) == (1280, "light"):
                    pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
                    pg.wait_for_timeout(500)
                    tables[t] = pg.evaluate("[...document.querySelectorAll('table')].map(x=>(x.closest('.scroll')||x).outerHTML)")
            pg.close()
        b.close()
    (out / "tables.json").write_text(json.dumps(tables))
    (out / "errors.json").write_text(json.dumps(sorted(set(errors))))
    print(f"snapshot in {out}: {len(list((out / 'shots').glob('*.png')))} shots, page errors: {sorted(set(errors)) or 'none'}")


def _clean(v):
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items() if k not in VOLATILE}
    if isinstance(v, list):
        return [_clean(x) for x in v]
    return v


NOISE_PX = int(os.environ.get("SNAP_NOISE_PX", "300"))   # rendering jitter seen run to run (dotted underlines)


def compare(a: Path, b: Path) -> int:
    from PIL import Image, ImageChops
    bad = noise = 0
    for f in sorted((a / "shots").glob("*.png")):
        g = b / "shots" / f.name
        if not g.exists():
            print("missing shot:", f.name); bad += 1; continue
        x, y = Image.open(f).convert("RGB"), Image.open(g).convert("RGB")
        if x.size != y.size:
            print(f"{f.name}: size {x.size} -> {y.size}"); bad += 1; continue
        box = ImageChops.difference(x, y).getbbox()
        if box:
            n = sum(1 for px in ImageChops.difference(x, y).get_flattened_data() if px != (0, 0, 0))
            if n <= NOISE_PX:
                print(f"{f.name}: {n} px differ in {box} (within the {NOISE_PX} px noise allowance; look if unsure)"); noise += 1
            else:
                print(f"{f.name}: {n} px differ in {box}"); bad += 1
    for f in sorted((a / "json").rglob("*.json")):
        g = b / "json" / f.relative_to(a / "json")
        if not g.exists():
            print("missing json:", f.relative_to(a / "json")); bad += 1
        elif _clean(json.loads(f.read_text())) != _clean(json.loads(g.read_text())):
            print("json differs:", f.relative_to(a / "json")); bad += 1
    for g in (b / "json").rglob("*.json"):
        if not (a / "json" / g.relative_to(b / "json")).exists():
            print("new json:", g.relative_to(b / "json"))
    ta, tb = json.loads((a / "tables.json").read_text()), json.loads((b / "tables.json").read_text())
    for k in ta:
        if ta[k] != tb.get(k):
            print("tables differ on tab:", k); bad += 1
    eb = json.loads((b / "errors.json").read_text())
    if eb:
        print("page errors after:", eb); bad += 1
    print(("identical" + (f" (apart from {noise} shot(s) within the noise allowance)" if noise else "")) if not bad
          else f"{bad} difference(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == "take":
        store = Path(args[args.index("--store") + 1]) if "--store" in args else None
        take(Path(args[1]), store)
    elif len(args) == 3 and args[0] == "compare":
        sys.exit(compare(Path(args[1]), Path(args[2])))
    else:
        sys.exit(__doc__.strip().splitlines()[2])
