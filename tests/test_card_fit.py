"""Every family card variant fits 1080 x 1350 with its footer (the scoreboard address and the pretend-money line)
fully visible (opening-week rehearsal, Dec 23: the Jan 2 "Meet the bots" card ran 61px over and lost its footer).

Renders each card in Chromium from dry-run data and a fake date. Skips when no Chromium is available
(CHROMIUM_PATH, the local default, or Playwright's own browser as in CI).
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dry_run  # noqa: E402

UTC = timezone.utc
URL = "ai-trading-arena.github.io/ai-trading-arena"
LOCAL_CHROMIUM = "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome"
LEAGUE = json.dumps({"competitors": {
    "p01": {"name": "Test Pilot", "goal": None, "params": {"type": "recipe", "holdings": {"SPY": 1.0}, "rebalance": "never"}},
    "p02": {"name": "Qxrider B", "goal": None, "params": {"type": "recipe", "holdings": {"QQQ": 1.0}, "rebalance": "never"}},
    "p03": {"name": "Captain Qxlong Nickname", "goal": None, "params": {"type": "recipe", "holdings": {"GLD": 1.0}, "rebalance": "never"}}}})
HEADLINE = "Headline: Steady crept ahead while Moonshot's options gamble swung wildly and Claude's Pick held its ground all week."


def _browser(p):
    exe = os.environ.get("CHROMIUM_PATH") or (LOCAL_CHROMIUM if Path(LOCAL_CHROMIUM).exists() else None)
    try:
        return p.chromium.launch(**({"executable_path": exe} if exe else {}))
    except Exception as err:   # no browser installed here
        pytest.skip(f"no Chromium: {err}")


def _cards(tmp_path, monkeypatch) -> dict[str, str]:
    import dry_run
    import family_card
    from arena import calendar as cal, site
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file(LEAGUE))
    pre = tmp_path / "pre"
    monkeypatch.setenv("STORE_DIR", str(pre))
    dry_run.run(str(pre))   # Dec 21-22: the practice run only
    sm = json.loads((pre / "site" / "summary.json").read_text())
    sm["report"] = {"markdown": HEADLINE}
    cards = {"meet": family_card.build(sm, pre / "site", URL, now=datetime(2027, 1, 2, 14, 41, tzinfo=UTC))[0]}

    live = tmp_path / "live"
    monkeypatch.setenv("STORE_DIR", str(live))
    dry_run.run(str(live), times=[datetime(2027, 1, 4, 10, 5), datetime(2027, 1, 5, 10, 5)])
    sm = json.loads((live / "site" / "summary.json").read_text())
    off = next(s for s in sm["seasons"] if s["mode"] == "official")
    sm["weeks"] = {off["id"]: [{"week": "2027-01-04", "winner": "steady", "changes": {"steady": 0.021}}],
                   "family-league": [{"week": "2027-01-04", "winner": "p01", "changes": {"p01": 0.012}}]}
    sm["events"] = [{"date": "2027-01-12", "kind": "cpi", "label": "Consumer price index (inflation) report"}]
    sm["report"] = {"markdown": HEADLINE}
    jan9 = datetime(2027, 1, 9, 14, 41, tzinfo=UTC)
    cards["weekly"] = family_card.build(sm, live / "site", URL, now=jan9)[0]
    # Worse than any real Saturday: every box, a long headline, long League nicknames and the season awards too.
    big = json.loads(json.dumps(sm))
    big["report"] = {"markdown": HEADLINE + " " + HEADLINE[10:]}
    boff = next(s for s in big["seasons"] if s["mode"] == "official")
    boff["awards"], boff["status"] = [{"emoji": "🏅", "award": f"Award number {i}", "name": "Steady"} for i in range(5)], "finished"
    for c in next(s for s in big["seasons"] if s["id"] == "family-league")["competitors"]:
        c["name"] = c["name"] + " the Magnificent Qxlongname"
    cards["weekly-overfull"] = family_card.build(big, live / "site", URL, now=jan9)[0]
    cards["work"] = family_card.build_work(sm, URL)[0]

    class Feb20(datetime):
        @classmethod
        def now(cls, tz=None):
            t = datetime(2027, 2, 20, 9, 0, tzinfo=cal.ET)
            return t if tz is None else t.astimezone(tz)
    monkeypatch.setattr(site, "datetime", Feb20)
    site.build(None)
    sm = json.loads((live / "site" / "summary.json").read_text())
    sm["report"] = {"markdown": HEADLINE}
    cards["halfway"] = family_card.build(sm, live / "site", URL, now=datetime(2027, 2, 20, 15, 0, tzinfo=UTC))[0]
    assert all(cards.values()), [k for k, v in cards.items() if not v]
    return cards


def test_every_card_fits_with_its_footer(tmp_path, monkeypatch):
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    cards = _cards(tmp_path, monkeypatch)
    out = Path(os.environ.get("CARD_OUT") or tmp_path / "png")
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = _browser(p)
        pg = b.new_page(viewport={"width": 540, "height": 675}, device_scale_factor=2)
        for name, page in cards.items():
            f = tmp_path / f"{name}.html"
            f.write_text(page)
            pg.goto(f.resolve().as_uri())
            pg.wait_for_function("document.body.dataset.fit", timeout=10_000)
            pg.wait_for_timeout(200)
            pg.screenshot(path=str(out / f"{name}.png"))
            got = pg.evaluate("""() => {
                const m = document.querySelector('.m'), f = document.querySelector('.f').getBoundingClientRect();
                const rows = [...document.querySelectorAll('.row, .bio')];
                return {fit: document.body.dataset.fit, scroll: m.scrollHeight, client: m.clientHeight,
                        mBottom: m.getBoundingClientRect().bottom, fTop: f.top, fBottom: f.bottom,
                        footer: document.querySelector('.f').innerText, rows: rows.length,
                        hiddenRows: rows.filter(r => r.getBoundingClientRect().bottom > m.getBoundingClientRect().bottom + 1).length,
                        dropped: [...document.querySelectorAll('[data-drop]')].filter(e => e.style.display === 'none').map(e => e.dataset.drop)}
            }""")
            assert got["fit"] == "ok" and got["scroll"] <= got["client"] + 1, (name, got)
            assert got["mBottom"] <= got["fTop"] + 1 and 0 < got["fTop"] and got["fBottom"] <= 675, (name, got)
            assert URL in got["footer"] and "No real trades. Not investment advice." in got["footer"], (name, got)
            assert got["rows"] >= 8 and got["hiddenRows"] == 0, (name, got)   # every bot's standings row stays
            if name == "meet":   # the Jan 2 card carries the Season 1 preview box (P-20261225-2) and keeps the practice run
                txt = pg.inner_text("body")
                assert "Season 1 preview" in txt and "Long shot" in txt and "aren't a promise" in txt, got
                assert pg.evaluate("[...document.querySelectorAll('.b')].some(e => e.innerText.includes('Season 1 preview') && e.offsetHeight > 0)"), got
                assert "4" not in got["dropped"] and "Practice run so far" in txt, got
            if name == "weekly":
                assert got["dropped"] == [] and "Coming up" in pg.inner_text("body"), got   # a normal Saturday keeps every box
            if name == "weekly-overfull":
                n = len(json.loads((Path(__file__).resolve().parents[1] / "config" / "seasons" / "rehearsal.json").read_text())["competitors"])
                assert "1" in got["dropped"] and got["rows"] == n, got   # Coming up goes first; every standings row stays
        b.close()


def test_untraded_players_are_not_ranked(tmp_path):
    """Players added on Jan 2 join the practice run at $100,000 with no trades: they don't outrank anyone on the
    practice line or win Bot/Player of the week (opening-week rehearsal, Dec 23)."""
    import family_card
    rows = [{"week": "2026-12-28", "winner": "late", "changes": {"late": 0.0, "p01": -0.004, "p02": -0.01, "spy": 0.01}}]
    byid = {"late": {"n_trades": 0}, "p01": {"n_trades": 3}, "p02": {"n_trades": 1}, "spy": {"n_trades": 1, "benchmark": True}}
    assert family_card.week_winner(rows, byid) == ("p01", -0.004)
    assert family_card.week_winner(rows, {"late": {"n_trades": 0}}) is None
    assert family_card.week_winner([], byid) is None
    c = lambda cid, name, v, n, **k: {"id": cid, "name": name, "after_tax": v, "return_pct": v / 100_000 - 1, "started": True, "n_trades": n, **k}
    sm = {"seasons": [
        {"id": "season-1", "mode": "official", "name": "Season 1", "start": "2027-01-04T09:30:00-05:00", "end": "2027-04-02T16:00:00-04:00",
         "competitors": [{"id": "steady", "name": "Steady", "goal": 125_000}]},
        {"id": "rehearsal", "mode": "practice", "competitors": [c("steady", "Steady", 101_000, 4), c("spy", "S&P 500", 100_500, 1, benchmark=True)]},
        {"id": "family-practice", "mode": "practice", "competitors": [c("p01", "Test Pilot", 99_600, 3), c("late", "Qxlate Joiner", 100_000, 0)]}]}
    page, _, _ = family_card.build(sm, tmp_path, URL, now=datetime(2027, 1, 2, 14, 41, tzinfo=UTC))
    line = page.split("Practice run so far")[1]
    assert "Test Pilot" in line and "Qxlate Joiner" not in line
