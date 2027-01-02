"""Weekly family card: a 1080 x 1350 PNG for the family group chat, plus a caption.

    python scripts/family_card.py <site_dir> <out_dir>     # site_dir holds summary.json from arena/site.py
    python scripts/family_card.py <site_dir> <out_dir> --work    # monthly card for sharing at work: bots only

Writes <out_dir>/latest.html, latest.png, latest.txt and an archived copy per week. Before Season 1
starts it makes a "Meet the bots" preview (the weekend before the opening bell adds a Season 1 preview box from
site/preview.json); after that, "Week N in the Arena", and on the Saturday closest to
the season's midpoint a "Halfway there" recap. Rendering uses
Playwright (installed in the workflow). Public numbers only: bots, never The League entries.
"""
from __future__ import annotations

import html
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

LEARN = [
    ("Leverage", "Investing borrowed money on top of your own. Wins get bigger, and so do losses."),
    ("Stop-loss", "An automatic sale when something falls a set amount, so one bad day can't sink you."),
    ("After tax", "What you keep. Quick gains are taxed like a paycheck, so a 10% win can shrink to about 8%."),
    ("The S&P 500", "500 big US companies in one fund. Most pros fail to beat it over time."),
    ("Diversify", "Don't put all your eggs in one basket. Owning many things smooths the bumps."),
    ("Insider buying", "When company bosses buy their own stock. They must tell the public within 2 days."),
    ("Prediction market", "Bets on yes-or-no questions. A 30 cent price means the crowd thinks it's a 30% chance."),
    ("Compounding", "Gains that earn more gains. 10% a year doubles your money in about 7 years."),
]
CSS = """*{box-sizing:border-box;margin:0}body{width:540px;height:675px;background:#0d1b2a;color:#f3f6f9;font-family:Inter,sans-serif;overflow:hidden}
.c{padding:22px 24px 14px;height:100%;display:flex;flex-direction:column;gap:10px;background:radial-gradient(circle at 100% 0,#1f3b5c 0,transparent 55%)}
.k{font:700 11px Inter,sans-serif;letter-spacing:.14em;text-transform:uppercase;color:#ffc94d}h1{font:800 30px/1.05 "Inter Display",Inter,sans-serif}
.hl{font-size:13px;color:#dbe4ec;background:#132538;border-left:3px solid #ffc94d;padding:7px 10px;border-radius:6px}
.row{display:grid;grid-template-columns:24px 98px 1fr 74px;gap:6px;align-items:center;font-size:12px;height:24px}
.av{font-size:16px}.nm{font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.t{position:relative;height:12px;background:#1c3249;border-radius:6px}
.t i{position:absolute;left:0;top:0;bottom:0;border-radius:6px;background:#6f8aa5}.t .s{position:absolute;top:-2px;bottom:-2px;border-left:2px solid #9fb2c4}.t b{position:absolute;right:3px;top:50%;transform:translateY(-50%);font-size:8px;line-height:1}
.v{text-align:right;font:600 11.5px "JetBrains Mono",ui-monospace,monospace}.up{color:#7ee2a8}.dn{color:#ff8f8f}.win i{background:#ffc94d}
.two{display:grid;grid-template-columns:1fr 1fr;gap:8px}.b{background:#132538;border-radius:10px;padding:9px 11px;border:1px solid #233a52}
.b b{display:block;font-size:12px;margin-bottom:3px;color:#ffc94d}.b p{font-size:11px;color:#c8d4e0;line-height:1.35}
.bio{display:grid;grid-template-columns:28px 1fr;gap:6px;font-size:11.5px;line-height:1.3;color:#c8d4e0}.bio span{font-size:18px}.bio b{color:#fff}
.f{flex-shrink:0;text-align:center;font-size:10px;color:#7f93a7}.f span{display:block;font:600 12px "JetBrains Mono",ui-monospace,monospace;color:#7fd3ff}
.m{flex:1;min-height:0;overflow:hidden;display:flex;flex-direction:column;gap:10px}
.rows{display:flex;flex-direction:column;gap:5px}
.tight .c{padding-top:16px;gap:6px}.tight .m{gap:6px}.tight .row{height:20px}.tight .rows{gap:3px}.tight .b{padding:6px 10px}.tight .hl{padding:5px 9px}
.tighter .bio>div{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.tightest .bio>div{-webkit-line-clamp:1}.tightest .m{gap:4px}.tightest .rows{gap:1px}
.bio.one>div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block}.bio.one{align-items:center;font-size:13px}"""
# The footer (scoreboard address and the pretend-money line) is pinned below the content box and never moves.
# If the content is too tall (rehearsal, Dec 23: the Jan 2 card was 61px over), the page fits itself before the
# screenshot: tighter spacing first, then it drops optional boxes in data-drop order (1 Coming up, 2 headline,
# 3 Learn, 4 practice run). Bot bios clamp to two lines before any box goes, and to one line before the practice
# run box goes (10 bots since Dec 28). Tight spacing packs the standings closer (11 Season 1 rows since Jan 1, with
# Distortion). Never the standings or the footer.
# "Over" also means the last box ends within 4px of the frame (Jan 2: a box's bottom border sat under the footer).
# (scrollHeight alone can't tell: it equals clientHeight whenever the content fits.)
FIT = """<script>(function(){var b=document.body,m=document.querySelector('.m'),over=function(){if(m.scrollHeight>m.clientHeight+1)return true;var k=[].filter.call(m.children,function(e){return e.offsetParent}),l=k[k.length-1];return !!l&&l.getBoundingClientRect().bottom>m.getBoundingClientRect().bottom-4};
function fit(){b.classList.remove('tight','tighter','tightest');document.querySelectorAll('[data-drop]').forEach(function(e){e.style.display=''});
if(over()){b.classList.add('tight');if(over())b.classList.add('tighter');var ds=[].slice.call(document.querySelectorAll('[data-drop]')).sort(function(x,y){return x.dataset.drop-y.dataset.drop});
for(var i=0;i<ds.length&&over();i++){if(ds[i].dataset.drop==='4'){if(over())b.classList.add('tighter');if(over())b.classList.add('tightest');if(!over())break}ds[i].style.display='none'}if(over())b.classList.add('tighter');if(over())b.classList.add('tightest')}b.dataset.fit=over()?'over':'ok'}
fit();if(document.fonts)document.fonts.ready.then(fit)})()</script>"""


RACE_START = 25     # % of the longest lane where the start line sits (the site's old race lanes, gone Jan 1)


def lane_pos(v: float, start: float, top: float) -> float:
    """As the site's race lanes drew it (retired there Jan 1; the card keeps them): % of the longest lane, one shared scale for every bot (owner, Dec 22).
    Past the start the scale is a square root, so a $110K lane is still long enough to see a move."""
    if v <= start:
        return max(0.0, v / start * RACE_START)
    return RACE_START + (100 - RACE_START) * min(1.0, (v - start) / max(1.0, top - start)) ** 0.5


def lanes(cs: list[dict], start: float = 100_000, goals: list | None = None) -> dict[str, tuple[float, float, float]]:
    """Per bot: (lane length as % of the longest lane, fill as % of its own lane, start line as % of its own lane).
    A lane is as long as its goal; a bot with no goal gets a lane as long as the race so far, like the site.
    `goals` are every competitor's goals (the site's scale also counts bots that haven't started)."""
    vals = [c["after_tax"] for c in cs]
    top = max([start * 1.5] + [g or 0 for g in (goals or [])] + [c.get("goal") or 0 for c in cs] + vals)
    open_len = max([lane_pos(start * 1.5, start, top)] + [lane_pos(v, start, top) + 4 for v in vals])
    out = {}
    for c in cs:
        ln = min(100.0, lane_pos(c["goal"], start, top) if c.get("goal") else open_len)
        out[c["id"]] = (ln, min(100.0, lane_pos(c["after_tax"], start, top) / ln * 100), min(100.0, RACE_START / ln * 100))
    return out


def lane_html(geo: tuple[float, float, float], goal: bool) -> str:
    ln, fill, sl = geo
    return (f'<span class="t" style="width:{ln:.1f}%"><i style="width:{fill:.1f}%"></i>'
            f'<span class="s" style="left:{sl:.1f}%"></span>{"<b>🏁</b>" if goal else ""}</span>')


def week_winner(weeks: list[dict], byid: dict) -> tuple[str, float] | None:
    """The last finished week's best mover among competitors that have traded in the run (rehearsal, Dec 23: a player
    added late sits at $100,000 with no trades and would beat anyone slightly down). None if nobody qualifies."""
    if not weeks:
        return None
    ch = {k: v for k, v in weeks[-1]["changes"].items()
          if k in byid and byid[k].get("n_trades") and not byid[k].get("benchmark")}
    return max(ch.items(), key=lambda kv: kv[1]) if ch else None


def halfway_saturday(season: dict) -> date:
    """The Saturday closest to the middle of a season (Season 1, Jan 4 to Apr 2: Feb 20). A tie goes to the earlier one."""
    a, b = (datetime.fromisoformat(season[k]).date() for k in ("start", "end"))
    mid = a + (b - a) / 2
    after = mid + timedelta(days=(5 - mid.weekday()) % 7)
    before = after - timedelta(days=7)
    return before if (mid - before) <= (after - mid) else after


def halfway(summary: dict, off: dict, started: list[dict], pers: dict) -> tuple[str, str]:
    """Halfway recap (Dec 22): the biggest mover, the award race leaders and each bot's distance to its goal.
    The standings rows and The League top 3 come from the weekly card around it."""
    e = html.escape
    bots = [c for c in started if not c.get("benchmark")]
    bench = next((c for c in started if c.get("benchmark")), None)
    mover = max(bots, key=lambda c: abs(c["return_pct"]), default=None)
    out, d0 = "", datetime.fromisoformat(off["start"])
    since = f"{d0.strftime('%b')} {d0.day}"
    if mover:
        vs = (f' The S&amp;P 500 is at {signed(bench["return_pct"])}.' if bench else "")
        out += (f'<div class="b"><b>🚀 Biggest mover since {since}</b><p>{e(pers.get(mover["id"], {}).get("avatar", ""))} {e(mover["name"])} '
                f'{"climbed" if mover["return_pct"] >= 0 else "fell"} {signed(mover["return_pct"])[1:] if mover["return_pct"] else "0.0%"} '
                f'after tax, the biggest swing of any bot.{vs}</p></div>')
    goals = []
    for c in sorted((c for c in bots if c.get("goal")), key=lambda c: -c["goal"]):
        gap = c["goal"] - c["after_tax"]
        goals.append(f'{e(c["name"])}: {"goal reached!" if gap <= 0 else "$" + format(round(gap), ",") + " to go"}')
    if goals:
        out += f'<div class="b"><b>🏁 Distance to each goal</b><p>{"&nbsp;· ".join(goals)}</p></div>'
    race = off.get("award_race") or []
    if race:
        out += ('<div class="b"><b>🏅 Award race: leading right now</b><p>' + "&nbsp;&nbsp;".join(
            f'{e(a["emoji"])} {e(a["award"])}: {e(a["name"].replace(" (buy & hold)", ""))}' for a in race[:5]) + "</p></div>")
    lead = max(bots, key=lambda c: c["after_tax"], default=None)
    caption = (f"Halfway there in the AI Trading Arena: {lead['name']} leads at {signed(lead['return_pct'])}. Pretend money, real prices."
               if lead else "Halfway there in the AI Trading Arena. Pretend money, real prices.")
    return out, caption


def _cup_buckets() -> dict:
    """Our bots' cups in the rivals' Championship Cup (config/rivals.json buckets); {} if unreadable."""
    try:
        b = json.loads((Path(__file__).resolve().parents[1] / "config" / "rivals.json").read_text()).get("buckets") or {}
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in b.items() if isinstance(k, str) and v in ("moonshot", "real_money", "active_alpha", "prediction")}


PREVIEW_DAYS = 3   # the "Meet the bots" card this many days or fewer before the opening bell carries the preview box


def preview_box(site_dir: Path, pers: dict) -> tuple[str, dict]:
    """Season 1 preview box (P-20261225-2) for the weekend card before the opening bell: the 3 bots likeliest to reach
    their goal in past markets and one long shot, from site/preview.json (arena/site.py), plus each bot's one-sentence
    personality by id. Empty when the file is missing or has no picks. Never dropped by the fit."""
    try:
        pv = json.loads((Path(site_dir) / "preview.json").read_text())
        byid = {b["id"]: b for b in pv["bots"]}
        likely = [byid[i] for i in pv["card"]["likely"] if i in byid]
        long_shot = byid.get(pv["card"].get("long_shot"))
    except (OSError, ValueError, KeyError, TypeError):
        return "", {}
    if not likely:
        return "", {}
    e = html.escape
    name = lambda b: f'{e(pers.get(b["id"], {}).get("avatar", b.get("avatar", "")))} {e(b["name"])}'
    odds = lambda b: f'about 1 in {max(2, round(1 / b["p"]))}' if b.get("p") else "never"
    line = "Most likely to reach their goal: " + "&nbsp;· ".join(f'{name(b)} {odds(b)}' for b in likely) + "."
    if long_shot:
        g = f' (${long_shot["goal"]:,.0f})' if long_shot.get("goal") else ""
        line += (f' Long shot: {name(long_shot)}{g}, '
                 + (f'{odds(long_shot)}' if long_shot.get("p") else
                    "never in its short test" if long_shot.get("short_test") else "never in past markets") + ".")
    short = {b["id"]: b["personality"] for b in pv["bots"] if isinstance(b.get("personality"), str) and b["personality"]}
    return (f'<div class="b"><b>🔭 Season 1 preview: chances in past 3-month stretches</b><p>{line} '
            f'{e(pv.get("note") or "")}</p></div>'), short


def build(summary: dict, site_dir: Path, url: str, now: datetime | None = None) -> tuple[str, str, str]:
    seasons = summary["seasons"]
    off = next(s for s in seasons if s["mode"] == "official")
    pers = summary.get("personalities", {})
    started = [c for c in off["competitors"] if c.get("started")]
    e = html.escape
    now = now or datetime.now(timezone.utc)
    learn = LEARN[now.isocalendar()[1] % len(LEARN)]
    head = (summary.get("report") or {}).get("markdown", "")
    headline = next((l[9:].strip() for l in head.splitlines() if l.startswith("Headline:")), "")
    if not started:
        days = (datetime.fromisoformat(off["start"]) - now).days + 1
        tag = (f"{days} day{'s' if days != 1 else ''} to the opening bell" if days > 0
               else "The opening bell has rung")   # no Season 1 data yet after the start: never a negative count
        title = "Meet the bots"
        # The weekend before the opening bell (Jan 2-3) adds the Season 1 preview box; to make room, each bio is its
        # one-sentence personality from the preview, as on the site's preview screen.
        pbox, short = preview_box(site_dir, pers) if days <= PREVIEW_DAYS else ("", {})
        # 10 bots since Dec 28: one line each (emoji, name, cup, goal, tagline), grouped by the rivals' cup, the
        # house bots next and the S&P 500 last, so nothing is cut mid-sentence.
        cups = _cup_buckets()
        order = {"moonshot": 0, "real_money": 1, "active_alpha": 2, "prediction": 3}
        bots = sorted(off["competitors"], key=lambda c: (bool(c.get("benchmark")), order.get(cups.get(c["id"]), 4)))
        badge = {"moonshot": "🚀", "real_money": "💼", "active_alpha": "⚡", "prediction": "🔮"}
        body = "".join(f'<div class="bio one"><span>{e(pers.get(c["id"], {}).get("avatar", ""))}</span><div><b>{e(c["name"])}</b>'
                       f'{" " + badge[cups[c["id"]]] if c["id"] in cups else ""}'
                       f'{" · goal $" + format(int(c["goal"]), ",") if c.get("goal") else ""}'
                       f' · {e(pers.get(c["id"], {}).get("tagline") or short.get(c["id"]) or pers.get(c["id"], {}).get("bio", ""))}</div></div>'
                       for c in bots)
        extra = (f'<div class="two"><div class="b"><b>How it works</b><p>Each bot gets $100,000 of pretend money and trades real stocks at real prices '
                 f'from Jan 4 to Apr 2. Taxes and fees count.</p></div><div class="b"><b>Learn it in 10 seconds: {e(learn[0])}</b><p>{e(learn[1])}</p></div></div>')
        caption = f"Meet the bots! {days} days until the AI Trading Arena opening bell on Jan 4. Pretend money, real prices."
        extra += pbox
    else:
        week = max(1, (now - datetime.fromisoformat(off["start"])).days // 7 + 1)
        tag, title = off["name"], f"Week {week} in the Arena"
        ranked = sorted(started, key=lambda c: -c["after_tax"])
        geo = lanes(ranked, off.get("starting_cash") or 100_000, [c.get("goal") for c in off["competitors"]])
        body = "".join(
            f'<div class="row{" win" if i == 0 else ""}"><span class="av">{e(pers.get(c["id"], {}).get("avatar", ""))}</span>'
            f'<span class="nm">{e(c["name"].replace(" (buy & hold)", ""))}</span>{lane_html(geo[c["id"]], bool(c.get("goal")))}'
            f'<span class="v {"" if abs(c["return_pct"]) < 0.0005 else "up" if c["return_pct"] > 0 else "dn"}">{signed(c["return_pct"])}</span></div>' for i, c in enumerate(ranked))
        best, worst = ranked[0], ranked[-1]
        # Bot of the week (Dec 21): the winner of the last finished week, if there is one.
        wk = (summary.get("weeks") or {}).get(off["id"]) or []
        byid = {c["id"]: c for c in off["competitors"]}
        win = week_winner(wk, byid)
        botw = f' Bot of the week: {e(byid[win[0]]["name"])} {signed(win[1])}.' if win else ""
        plays = []
        for c in started:
            try:
                d = json.loads((site_dir / off["id"] / f"{c['id']}.json").read_text())
            except OSError:
                continue
            for t in d.get("trades", [])[:80]:
                if t.get("gain") is not None:
                    plays.append((t["gain"], c["name"], t.get("sym", "")))
        good = max(plays, default=None)
        bad = min(plays, default=None)
        extra = (f'<div class="two"><div class="b"><b>🏆 Leader</b><p>{e(best["name"])} {"is up" if best["return_pct"] >= 0.0005 else "leads at"} {signed(best["return_pct"])} after tax. '
                 f'Last place: {e(worst["name"])} at {signed(worst["return_pct"])}.{botw}</p></div>'
                 f'<div class="b"><b>🎯 Play of the week</b><p>' +
                 (f'Best: {e(good[1])} made ${good[0]:,.0f} on {e(good[2][:40])}. Worst: {e(bad[1])} lost ${-bad[0]:,.0f} on {e(bad[2][:40])}.' if good and bad and bad[0] < 0
                  else "Quiet week: no big wins or losses closed yet.") + "</p></div></div>"
                 f'<div class="b" data-drop="3"><b>📚 Learn it in 10 seconds: {e(learn[0])}</b><p>{e(learn[1])}</p></div>')
        # Coming up this week (Dec 21): the next Fed decision or inflation report within 7 days.
        ev = next((x for x in summary.get("events") or [] if x["date"] <= (now + timedelta(days=7)).date().isoformat()), None)
        if ev and title != "Halfway there":   # the recap card needs the room
            d = datetime.fromisoformat(ev["date"])
            coming = (f'<div class="b" data-drop="1"><b>{"🏛️" if ev["kind"] == "fed" else "🧾"} Coming up</b><p>{e(ev["label"])} on {d.strftime("%A, %b")} {d.day}. '
                      f'{"Interest-rate news can swing every bot." if ev["kind"] == "fed" else "Inflation news can move stocks and bonds."}</p></div>')
            # 10 bots since Dec 28: Learn and Coming up share a row so a normal Saturday keeps both.
            learn_box = f'<div class="b" data-drop="3"><b>📚 Learn it in 10 seconds: {e(learn[0])}</b><p>{e(learn[1])}</p></div>'
            if learn_box in extra:
                extra = extra.replace(learn_box, f'<div class="two">{learn_box}{coming}</div>')
            else:
                extra += coming
        caption = f"Week {week} in the AI Trading Arena: {best['name']} leads at {signed(best['return_pct'])}. Pretend money, real prices."
        if now.date() == halfway_saturday(off):   # the midpoint week's card is a recap instead
            tag, title = f"{off['name'].split(':')[0]} · week {week}", "Halfway there"
            extra, caption = halfway(summary, off, started, pers)
            headline = ""   # the recap is the story this week, and it needs the room
    # The League: top players by nickname (public, nicknames only; the private-words guard checks the card).
    lg = next((s for s in seasons if s["id"] == "family-league"), None)
    if lg:
        players = [c for c in lg["competitors"] if not c.get("benchmark")]
        live_p = sorted([c for c in players if c.get("started")], key=lambda c: -c["after_tax"])
        if live_p:
            medals = ["🥇", "🥈", "🥉"]
            rows = "".join(f'{medals[i]} {e(c["name"])} {signed(c["return_pct"])}&nbsp;&nbsp;' for i, c in enumerate(live_p[:3]))
            lw = (summary.get("weeks") or {}).get(lg["id"]) or []
            pbyid = {c["id"]: c for c in players}
            pw = week_winner(lw, pbyid)
            if pw:
                rows += f'· Player of the week: {e(pbyid[pw[0]]["name"])} {signed(pw[1])}'
            extra += f'<div class="b"><b>👨‍👩‍👧 The League</b><p>{rows}</p></div>'
        elif players:
            extra += (f'<div class="b"><b>👨‍👩‍👧 The League</b><p>{len(players)} player{"s" if len(players) != 1 else ""} signed up: '
                      f'{e(", ".join(c["name"] for c in players[:8]))}{f" and {len(players) - 8} more" if len(players) > 8 else ""}. Entries close Jan 2.</p></div>')
    # Season over: the awards (bots and League players each get their own).
    if off.get("status") == "finished" and off.get("awards"):
        extra += '<div class="b"><b>🏅 Season awards</b><p>' + "&nbsp;&nbsp;".join(
            f'{e(a["emoji"])} {e(a["award"])}: {e(a["name"])}' for a in off["awards"][:5]) + "</p></div>"
    # Before the real season: a week of practice results makes the preview card more fun (scores reset on opening day).
    reh = next((s for s in seasons if s["id"] == "rehearsal"), None)
    fp = next((s for s in seasons if s["id"] == "family-practice"), None)
    if reh and not any(c.get("started") for s in seasons if s.get("mode") == "official" for c in s["competitors"]):
        bots = sorted([c for c in reh["competitors"] if c.get("started") and not c.get("benchmark")], key=lambda c: -c["after_tax"])
        sp = next((c for c in reh["competitors"] if c.get("benchmark") and c.get("started")), None)
        # Players who joined late (Jan 2) sit at $100,000 with no trades: they'd outrank anyone slightly down.
        fam = sorted([c for c in (fp or {}).get("competitors", []) if c.get("started") and not c.get("benchmark") and c.get("n_trades")],
                     key=lambda c: -c["after_tax"])
        if bots:
            import re
            # Room on the card: the practice results replace the "How it works" box (the Learn box stays).
            extra = re.sub(r'<div class="two"><div class="b"><b>How it works</b>.*?</div><div class="b">(<b>Learn.*?</p>)</div></div>',
                           r'<div class="b" data-drop="3">\1</div>', extra, count=1, flags=re.S)
            medals = ["🥇", "🥈", "🥉"]
            line = (f'Bots: {e(bots[0]["name"])} leads at {signed(bots[0]["return_pct"])}, '
                    f'{e(bots[-1]["name"])} trails at {signed(bots[-1]["return_pct"])}'
                    + (f' (S&amp;P 500 {signed(sp["return_pct"])})' if sp else "") + ".")
            if fam:
                line += " League: " + "&nbsp;&nbsp;".join(f'{medals[i]} {e(c["name"])} {signed(c["return_pct"])}' for i, c in enumerate(fam[:3]))
            extra += f'<div class="b" data-drop="4"><b>🏁 Practice run so far (scores reset Jan 4)</b><p>{line}</p></div>'
    page = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body><div class="c"><div class="m">'
            f'<div><div class="k">{e(tag)}</div><h1>{e(title)}</h1></div>'
            + (f'<div class="hl" data-drop="2">{e(headline)}</div>' if headline else "") +
            f'<div class="rows">{body}</div>{extra}</div>'
            f'<div class="f">Live scoreboard<span>{e(url)}</span>Pretend money. No real trades. Not investment advice.</div></div>{FIT}</body></html>')
    stamp = now.strftime("%Y-%m-%d")
    return page, caption, stamp


def build_work(summary: dict, url: str) -> tuple[str, str, str]:
    """Monthly card for sharing at work: the bots only (never The League or anything family), the month in review."""
    seasons, pers, e = summary["seasons"], summary.get("personalities", {}), html.escape
    now = datetime.now(timezone.utc)
    off = next(s for s in seasons if s["mode"] == "official")
    practice = not any(c.get("started") for c in off["competitors"])
    race = next((s for s in seasons if s["id"] == "rehearsal"), off) if practice else off
    started = [c for c in race["competitors"] if c.get("started")]
    # The card goes out on the first Saturday of a month and reviews the month that just ended.
    month = (now.replace(day=1) - timedelta(days=1)).strftime("%B")
    tag = f"AI Trading Arena: {'practice run' if practice else race['name']}"
    title = f"{month} in review"
    if not started:
        return "", "", now.strftime("%Y-%m")
    ranked = sorted(started, key=lambda c: -c["after_tax"])
    geo = lanes(ranked, race.get("starting_cash") or 100_000, [c.get("goal") for c in race["competitors"]])
    body = "".join(
        f'<div class="row{" win" if i == 0 else ""}"><span class="av">{e(pers.get(c["id"], {}).get("avatar", ""))}</span>'
        f'<span class="nm">{e(c["name"].replace(" (buy & hold)", ""))}</span>{lane_html(geo[c["id"]], bool(c.get("goal")))}'
        f'<span class="v {"" if abs(c["return_pct"]) < 0.0005 else "up" if c["return_pct"] > 0 else "dn"}">{signed(c["return_pct"])}</span></div>' for i, c in enumerate(ranked))
    bench = next((c for c in started if c.get("benchmark")), None)
    bots = [c for c in started if not c.get("benchmark")]
    beat = sum(1 for c in bots if bench and c["after_tax"] > bench["after_tax"])
    score = (f"{beat} of {len(bots)} AI bots {'is' if beat == 1 else 'are'} beating the S&amp;P 500 after taxes and trading costs"
             + (f" (S&amp;P 500 {signed(bench['return_pct'])})." if bench else "."))
    first = now.replace(day=1)                                   # the card reviews the month that just ended
    since = (first - timedelta(days=1)).replace(day=1).strftime("%Y-%m-%d")
    until = first.strftime("%Y-%m-%d")
    changes = [(cid, c) for cid, b in (summary.get("bots") or {}).items() for c in b.get("changes", [])
               if since <= c.get("date", "") < until]
    names = {c["id"]: c["name"] for c in race["competitors"]}
    if changes:
        # Lead with the month's big moves (Jan 2: one truncated example read "Magnum Opus: Magnum Opus now aims…"):
        # bots that were created and bots that got a new engine, by their current names; else the newest change.
        def who(kind: tuple) -> list:
            out = []
            for i, c in changes:
                n = names.get(i)
                if n and c.get("what", "").startswith(kind) and n not in out:
                    out.append(n.replace(" (buy & hold)", ""))
            return out
        born, engines = who(("New bot", "Created")), who(("New engine", "New: an options engine"))
        lead = f"Claude made {len(changes)} change{'s' if len(changes) != 1 else ''} to the bots last month, each backtested first."
        parts = ([f"New bot{'s' if len(born) > 1 else ''}: {', '.join(born[:5])}."] if born else []) + \
                ([f"New engine{'s' if len(engines) > 1 else ''} for {', '.join(engines[:4])}."] if engines else [])
        if not parts:
            newest = max(c.get("date", "") for _, c in changes)
            cid, last = min(((i, c) for i, c in changes if c.get("date") == newest), key=lambda x: len(x[1]["what"]))
            first = last["what"].split(". ")[0].rstrip(".")
            first = first + "." if len(first) <= 120 else first[:117].rsplit(" ", 1)[0] + "…"
            nm = names.get(cid, cid)
            parts = [first if first.startswith(nm) else f"{nm}: {first}"]
        changed = e(" ".join([lead, *parts]))
    else:
        changed = "No strategy changes last month."
    extra = (f'<div class="b"><b>📊 Scorecard</b><p>{score} Leader: {e(ranked[0]["name"])} at {signed(ranked[0]["return_pct"])}.</p></div>'
             f'<div class="b"><b>🔧 What the AI changed</b><p>{changed}</p></div>'
             f'<div class="b"><b>🧱 How it works</b><p>Plain code trades fictional $100,000 accounts every 15 minutes at real prices, with real fees, '
             f'margin and taxes. Claude researches, backtests and tunes the strategies each night, and never places a trade. '
             f'The site\'s About tab explains how it was built.</p></div>')
    if practice and off.get("start"):
        # What's next (Jan 2): a practice month's card points at the real race, and names any bot new for it.
        new = [c["name"] for c in off["competitors"] if c["id"] not in {x["id"] for x in race["competitors"]}
               and not c.get("benchmark")]
        start_day = datetime.fromisoformat(off["start"]).strftime("%A, %b %-d")
        extra += (f'<div class="b"><b>🏁 What\'s next</b><p>{e(off.get("name", "Season 1"))} starts at the opening bell on '
                  f'{e(start_day)}: every bot restarts at $100,000 and the scores count'
                  + (f', with {e(", ".join(new))} joining the line-up' if new else "") + '.</p></div>')
    page = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body><div class="c"><div class="m">'
            f'<div><div class="k">{e(tag)}</div><h1>{e(title)}</h1></div>'
            f'<div class="rows">{body}</div>{extra}</div>'
            f'<div class="f">Live scoreboard<span>{e(url)}</span>Simulated money. No real trades. Not investment advice.</div></div>{FIT}</body></html>')
    caption = (f"{month} in the AI Trading Arena: {beat} of {len(bots)} AI bots {'is' if beat == 1 else 'are'} beating the S&P 500 after costs. "
               f"Simulated money, real prices. {url}")
    return page, caption, now.strftime("%Y-%m")


def signed(v: float) -> str:
    t = f"{v * 100:+.1f}%"
    return "0.0%" if t in ("+0.0%", "-0.0%") else t


def render(html_path: Path, png_path: Path) -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        import os
        pre = "/opt/pw-browsers/chromium"   # a cloud session's preinstalled browser (same rule as arena.env.chromium_path)
        exe = os.environ.get("CHROMIUM_PATH") or (pre if Path(pre).exists() else None)   # Actions uses its own
        b = p.chromium.launch(**({"executable_path": exe} if exe else {}))
        pg = b.new_page(viewport={"width": 540, "height": 675}, device_scale_factor=2)
        pg.goto(html_path.resolve().as_uri())
        pg.wait_for_function("document.body.dataset.fit", timeout=10_000)   # the page has fitted itself above the footer
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(png_path))
        b.close()


def main(site_dir: str, out_dir: str, url: str = "ai-trading-arena.github.io/ai-trading-arena") -> None:
    site, out = Path(site_dir), Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary = json.loads((site / "summary.json").read_text())
    log = site / "bot_changes.json"   # the bots' change logs, kept out of summary.json (arena/site.py)
    if log.exists():
        for cid, rows in json.loads(log.read_text()).items():
            summary["bots"].get(cid, {})["changes"] = rows
    page, caption, stamp = build_work(summary, url) if "--work" in sys.argv else build(summary, site, url)
    if not page:
        print("nothing to show yet")
        return
    (out / "latest.html").write_text(page)
    (out / "latest.txt").write_text(caption + "\n")
    if "--html-only" in sys.argv:
        return
    render(out / "latest.html", out / "latest.png")
    (out / f"{stamp}.png").write_bytes((out / "latest.png").read_bytes())
    print(caption)


if __name__ == "__main__":
    main(*[a for a in sys.argv[1:] if not a.startswith("--")])
