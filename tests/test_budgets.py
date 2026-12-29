"""Performance budgets (performance review, Dec 21). Sizes measured then: summary.json 55 KB (14 KB gzipped),
per-bot files under 5 KB, app.js 108 KB, recipe_prices.json 312 KB (loaded only when someone opens "Try it")."""
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import dry_run  # noqa: E402
KB = 1024


def test_dashboard_code_budget():
    # The page's code is the app.js entry plus its ES modules in dashboard/js/ (split by tab, Dec 22): budget the total.
    code = [ROOT / "dashboard" / "app.js", *sorted((ROOT / "dashboard" / "js").glob("*.js"))]
    total = sum(f.stat().st_size for f in code)
    # Budget what phones actually download: GitHub Pages serves these files compressed. Dec 23: 180 KB raw was
    # ~55 KB compressed; switched to a compressed budget so the owner-requested features fit. Raise only for features.
    # Dec 25 (owner): 75 to 90 KB compressed and 260 to 300 KB raw, after the Season 1 preview reached 74.8 KB.
    import gzip
    packed = sum(len(gzip.compress(f.read_bytes(), 9)) for f in code)
    # Dec 29: 90 to 95 KB compressed for the owner-requested Championship Cup Leaderboard (js/cup.js: scoreboard, team x
    # cup grid, commentary lines), after trimming what it replaced.
    assert packed < 95 * KB, f"dashboard code is {packed // KB} KB compressed, over the 95 KB budget"
    assert total < 300 * KB, f"dashboard code is {total // KB} KB raw, over the 300 KB ceiling"
    assert (ROOT / "dashboard" / "style.css").stat().st_size < 60 * KB


def test_site_data_budget(tmp_path, monkeypatch):
    import dry_run
    dry_run.use_sample_league(monkeypatch)
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 10, 5)])
    site = tmp_path / "site"
    assert (site / "summary.json").stat().st_size < 150 * KB
    for f in site.glob("*/*.json"):
        assert f.stat().st_size < 400 * KB, f"{f.name} over budget"
    rp = site / "recipe_prices.json"
    if rp.exists():
        assert rp.stat().st_size < 600 * KB
    json.loads((site / "summary.json").read_text())
    # First screen (Dec 29): one curves.json per race with each bot's curve and newest moves, smaller than the full files.
    for race in (d for d in site.iterdir() if d.is_dir() and (d / "curves.json").exists()):
        curves = json.loads((race / "curves.json").read_text())
        full = {f.stem: json.loads(f.read_text()) for f in race.glob("*.json") if f.name != "curves.json"}
        assert set(curves) == set(full), race.name
        for cid, c in curves.items():
            assert c["curve"] == full[cid]["curve"], cid
            newest = set(c["days"][:5])   # ledger times carry New York's offset, so time[:10] is the New York day
            assert c["trades"] == [t for t in full[cid]["trades"] if t["time"][:10] in newest], cid
            assert set(c["days"]) == {t["time"][:10] for t in full[cid]["trades"]}, cid
        assert (race / "curves.json").stat().st_size <= sum(f.stat().st_size for f in race.glob("*.json") if f.name != "curves.json")
