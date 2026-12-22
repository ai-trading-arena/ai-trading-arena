"""Performance budgets (performance review, Dec 21). Sizes measured then: summary.json 55 KB (14 KB gzipped),
per-bot files under 5 KB, app.js 108 KB, recipe_prices.json 312 KB (loaded only when someone opens "Try it")."""
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
KB = 1024


def test_dashboard_code_budget():
    # The page's code is the app.js entry plus its ES modules in dashboard/js/ (split by tab, Dec 22): budget the total.
    code = [ROOT / "dashboard" / "app.js", *sorted((ROOT / "dashboard" / "js").glob("*.js"))]
    total = sum(f.stat().st_size for f in code)
    # Raised from 160 to 180 KB on Dec 22 for the owner-requested bot insights, bet timeline and moves feed
    # (169.5 KB raw, 54 KB as GitHub Pages serves it compressed). Raise it again only for features, never for bloat.
    assert total < 180 * KB, f"dashboard code is {total // KB} KB, over the 180 KB budget"
    assert (ROOT / "dashboard" / "style.css").stat().st_size < 60 * KB


def test_site_data_budget(tmp_path, monkeypatch):
    import dry_run
    monkeypatch.setenv("FAMILY_LEAGUE", dry_run.SAMPLE_LEAGUE)
    dry_run.run(str(tmp_path), times=[datetime(2026, 12, 21, 10, 5)])
    site = tmp_path / "site"
    assert (site / "summary.json").stat().st_size < 150 * KB
    for f in site.glob("*/*.json"):
        assert f.stat().st_size < 400 * KB, f"{f.name} over budget"
    rp = site / "recipe_prices.json"
    if rp.exists():
        assert rp.stat().st_size < 600 * KB
    json.loads((site / "summary.json").read_text())
