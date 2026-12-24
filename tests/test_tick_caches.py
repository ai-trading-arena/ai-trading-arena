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


# ---- per-phase timings in the run log, and the Kalshi series list's own daily cache (performance scan, Dec 24) ----

def _fresh_kalshi():
    """arena.kalshi as written, in a copy of its own: these tests never depend on what other tests did to the module
    (scripts/dry_run.py used to leave its offline stand-ins in place; it puts the real functions back since Dec 24)."""
    import importlib.util
    from arena import kalshi
    spec = importlib.util.spec_from_file_location("arena._kalshi_under_test", kalshi.__file__)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_phase_timings_and_counts_in_run_log(tmp_path, monkeypatch):
    from arena import store, tickctx
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    tickctx.start()
    try:
        with tickctx.timed("quotes"):
            pass
        with tickctx.timed("kalshi_sweep"):
            tickctx.count("kalshi_sweep_pages")
            tickctx.count("kalshi_sweep_pages")
        tickctx.add("competitors", 0.5)
        tickctx.add("competitors", 0.25)
        rep = {"time": "2026-12-24T10:00:00-05:00", "seasons": [], "warnings": [], "seconds": 1.0}
        live._note_kalshi_seconds(rep, 1.0)
        monkeypatch.setattr(site, "build", lambda pub: None)
        live.publish(rep, "regular")
    finally:
        tickctx.stop()
    row = store.read_runs(["2026-12"])[-1]
    assert row["kalshi_seconds"] == 1.0                       # the old field stays for older readers
    assert {"quotes", "kalshi_sweep", "site_build", "competitors"} <= set(row["phases"])
    assert row["phases"]["competitors"] == 0.75 and all(v >= 0 for v in row["phases"].values())
    assert row["counts"] == {"kalshi_sweep_pages": 2}
    tickctx.start()                                           # the next tick starts from nothing
    assert tickctx.phases() == {} and tickctx.counts() == {}
    tickctx.stop()


def test_quotes_and_kalshi_pages_are_timed_and_counted(monkeypatch):
    from arena import data, tickctx
    kalshi = _fresh_kalshi()
    monkeypatch.setattr(data, "_alpaca_headers", lambda: {"k": "v"})
    monkeypatch.setattr(data, "_alpaca_quotes", lambda syms, hdr: {"SPY": 500.0})
    monkeypatch.setattr(data, "_yahoo_quotes", lambda syms: {s: 10.0 for s in syms})
    pages = iter([{"markets": [], "cursor": "c1"}, {"markets": [], "cursor": None}])
    monkeypatch.setattr(kalshi, "_get", lambda path, params=None, tries=3: next(pages))
    tickctx.start()
    try:
        assert data.live_quotes(["SPY", "QXCOIN"]) == ({"SPY": 500.0, "QXCOIN": 10.0}, "alpaca+yahoo")
        kalshi.closing_soon({"KXQX": "Climate and Weather"}, 1, 2)
        ph, n = tickctx.phases(), tickctx.counts()
    finally:
        tickctx.stop()
    assert {"quotes_alpaca", "quotes_yahoo"} <= set(ph)
    assert n == {"kalshi_sweep_pages": 2}


def test_warm_series_cache_makes_no_series_request(tmp_path, monkeypatch):
    """The tick restores the day's cache (tick.yml, key kalshi-series-<day>); with it, no request goes to Kalshi."""
    from arena import tickctx
    kalshi = _fresh_kalshi()
    monkeypatch.setenv("STORE_DIR", str(tmp_path / "store"))
    monkeypatch.setenv("KALSHI_CACHE_DIR", str(tmp_path / "kalshi"))
    calls = []
    monkeypatch.setattr(kalshi, "_get", lambda path, params=None, tries=3: calls.append(path) or
                        {"series": [{"ticker": "KXQXHIGH", "category": "Climate and Weather"}]})
    tickctx.start()
    try:
        cold = live._series_today(kalshi, "all", "2026-12-24")   # first scan of the day: one request, file written
        assert calls == ["/series"] and tickctx.counts() == {"kalshi_series_fetches": 1}
        assert (tmp_path / "kalshi" / "kalshi_series.json").exists()
        tickctx.start()                                          # a later tick the same day, cache restored
        assert live._series_today(kalshi, "all", "2026-12-24") == cold == {"KXQXHIGH": "Climate and Weather"}
        assert calls == ["/series"] and "kalshi_series_fetches" not in tickctx.counts()
    finally:
        tickctx.stop()


def test_series_cache_that_cannot_be_written_still_returns_the_list(tmp_path, monkeypatch):
    monkeypatch.setenv("STORE_DIR", str(tmp_path / "store"))
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x")
    monkeypatch.setenv("KALSHI_CACHE_DIR", str(blocker / "kalshi"))   # mkdir fails: OSError, never raised

    class FakeKalshi:
        @staticmethod
        def series_in(cats):
            return {"KXQXHIGH": "Climate and Weather"}

    assert live._series_today(FakeKalshi, "all", "2026-12-24") == {"KXQXHIGH": "Climate and Weather"}


def test_health_reports_median_phase_times():
    from arena import health
    runs = [{"phases": {"kalshi_sweep": 9.0, "quotes": 1.0}}, {"phases": {"kalshi_sweep": 11.0, "quotes": 2.0}},
            {"phases": {"kalshi_sweep": 10.0}}, {}]
    assert health.phase_medians(runs) == {"kalshi_sweep": 10.0, "quotes": 2.0}
