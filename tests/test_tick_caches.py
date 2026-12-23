"""Per-tick work that is skipped when its inputs haven't changed (performance review, Dec 23)."""
from arena import live, site


def test_recipe_prices_rebuild_only_when_prices_change(tmp_path, monkeypatch):
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    calls = []
    monkeypatch.setattr(site, "recipe_prices", lambda: calls.append(1) or {"dates": ["2026-12-18"], "series": {}})
    key = {"v": "a"}
    monkeypatch.setattr(site, "_recipe_prices_key", lambda: key["v"])
    site._write_recipe_prices()
    site._write_recipe_prices()
    assert len(calls) == 1 and (tmp_path / "site" / "recipe_prices.json").exists()
    key["v"] = "b"                                   # a price file changed
    site._write_recipe_prices()
    assert len(calls) == 2
    (tmp_path / "site" / "recipe_prices.json").unlink()   # a fresh store rebuilds it
    site._write_recipe_prices()
    assert len(calls) == 3


def test_recipe_prices_key_follows_file_contents(tmp_path, monkeypatch):
    from arena import config
    h = tmp_path / "history"
    h.mkdir()
    (h / "SPY.csv").write_text("Date,Close\n2026-12-18,1\n")
    monkeypatch.setattr(config, "HISTORY_DIR", h)
    monkeypatch.setattr(config, "universe", lambda: {"SPY": {}, "QQQ": {}})
    k1 = site._recipe_prices_key()
    assert site._recipe_prices_key() == k1
    (h / "SPY.csv").write_text("Date,Close\n2026-12-18,2\n")
    assert site._recipe_prices_key() != k1


def test_kalshi_series_list_fetched_once_a_day(tmp_path, monkeypatch):
    monkeypatch.setenv("STORE_DIR", str(tmp_path / "store"))
    monkeypatch.setenv("KALSHI_CACHE_DIR", str(tmp_path / "cache"))
    old = tmp_path / "store" / "cache" / "kalshi_series.json"   # a copy left in the store from before Dec 23
    old.parent.mkdir(parents=True)
    old.write_text("{}")
    calls = []

    class FakeKalshi:
        @staticmethod
        def series_in(cats):
            calls.append(cats)
            return {"KXHIGHCHI": "Climate and Weather"}

    assert live._kalshi_series(FakeKalshi, "all", "2026-12-23") == {"KXHIGHCHI": "Climate and Weather"}
    assert live._kalshi_series(FakeKalshi, "all", "2026-12-23") == {"KXHIGHCHI": "Climate and Weather"}
    assert len(calls) == 1
    live._kalshi_series(FakeKalshi, ["Climate and Weather"], "2026-12-23")   # other categories: fetch again
    live._kalshi_series(FakeKalshi, "all", "2026-12-24")                     # next day: fetch again
    assert len(calls) == 3
    assert not old.exists() and (tmp_path / "cache" / "kalshi_series.json").exists()   # out of the data branch


def test_kalshi_seconds_in_run_log(tmp_path, monkeypatch):
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    rep = {"time": "2026-12-23T10:00:00-05:00", "seasons": [], "warnings": [], "seconds": 1.0}
    live._note_kalshi_seconds(rep, 2.34)
    monkeypatch.setattr(site, "build", lambda pub: None)
    live.publish(rep, "regular")
    from arena import store
    assert store.read_runs(["2026-12"])[-1]["kalshi_seconds"] == 2.3
