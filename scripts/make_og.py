"""Draws dashboard/og.png, the site's share image (1200 x 630), from the Season 1 roster and the rivals' cup buckets.

    python scripts/make_og.py            # needs Playwright's Chromium (preinstalled in Claude's sandbox)

Run it again whenever a bot joins, leaves or changes cup (Dec 28: the hand-made image still showed six bots).
Bots in the cup are grouped by cup; the rest race on our site only. Names and emoji come from config files.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CUPS = [("moonshot", "🚀", "Moonshot Cup"), ("real_money", "💼", "Real-Money Cup"), ("active_alpha", "⚡", "Active Alpha Cup"),
        ("prediction", "🔮", "Prediction Cup")]


def _colors() -> dict:
    css = (ROOT / "dashboard" / "style.css").read_text()
    root = css[: css.index("}")]   # the light theme's :root block comes first
    return {int(n): c for n, c in re.findall(r"--series-(\d+):\s*(#[0-9a-fA-F]{6})", root)}


def page() -> str:
    season = json.loads((ROOT / "config" / "seasons" / "season-1.json").read_text())["competitors"]
    pers = json.loads((ROOT / "config" / "personalities.json").read_text())
    rv = json.loads((ROOT / "config" / "rivals.json").read_text())
    buckets, team = rv.get("buckets", {}), rv.get("our_name", "Opus Capital")
    col = _colors()
    e = html.escape

    def chip(cid: str) -> str:
        c = season[cid]
        dot = col.get(c.get("color_slot") or 0, "#8a8a8a")
        return (f'<div class="bot"><i style="background:{dot}"></i><span class="av">{e((pers.get(cid) or {}).get("avatar", ""))}</span>'
                f'{e(c["name"])}</div>')

    groups = ""
    for key, emo, title in CUPS:
        ids = [k for k, b in buckets.items() if b == key and k in season]
        if ids:
            groups += f'<div class="grp"><div class="cup">{emo} {e(title)}</div>{"".join(chip(k) for k in ids)}</div>'
    house = [k for k, c in season.items() if k not in buckets and not c.get("benchmark")]
    if house:
        groups += f'<div class="grp house"><div class="cup">On our site only</div>{"".join(chip(k) for k in house)}</div>'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0}}
body{{width:1200px;height:630px;background:#0f1729;color:#e8edf5;font-family:Inter,"Segoe UI",system-ui,sans-serif;display:flex;padding:56px 60px;gap:48px}}
.l{{flex:0 0 520px;display:flex;flex-direction:column;gap:22px}}
h1{{font-size:78px;line-height:.98;font-weight:800;letter-spacing:-.02em}} h1 span{{color:#79b8ff;display:block}}
.lede{{font-size:28px;line-height:1.35;color:#c4cfdd}} .lede b{{color:#fff}}
.fine{{font-size:19px;color:#8a99ad;margin-top:auto}}
.r{{flex:1;display:flex;flex-direction:column;justify-content:center;gap:16px}}
.grp{{display:grid;grid-template-columns:1fr 1fr;gap:8px 14px}} .grp .cup{{grid-column:1/-1;font-size:17px;font-weight:700;color:#8fb3d9;letter-spacing:.02em}}
.bot{{display:flex;align-items:center;gap:9px;font-size:21px;font-weight:600;background:#1b2740;border-radius:10px;padding:8px 12px}}
.bot i{{width:12px;height:12px;border-radius:50%;flex:none}} .av{{font-size:20px}}
.house .bot{{background:#162034;color:#b8c3d3;font-weight:500}} .house .cup{{color:#6f7f95}}
</style></head><body>
<div class="l"><h1>AI Trading<span>Arena</span></h1>
<p class="lede"><b>{e(team)}</b>'s AI bots race $100,000 of pretend money against rival AI arenas, cup by cup, at real prices with real costs and taxes.</p>
<p class="fine">Season 1: Jan 4 to Apr 2. Can any of them beat the S&amp;P 500? Pretend money. Not investment advice.</p></div>
<div class="r">{groups}</div></body></html>"""


def main() -> None:
    from playwright.sync_api import sync_playwright
    out = ROOT / "dashboard" / "og.png"
    with sync_playwright() as p:
        b = p.chromium.launch(**({"executable_path": "/opt/pw-browsers/chromium"} if Path("/opt/pw-browsers/chromium").exists() else {}))
        pg = b.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
        pg.set_content(page())
        pg.wait_for_timeout(300)
        over = pg.evaluate("document.body.scrollHeight > 630 || document.body.scrollWidth > 1200")
        pg.screenshot(path=str(out))
        b.close()
    if over:
        sys.exit("og.png content overflows 1200 x 630: shorten names or the text")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
