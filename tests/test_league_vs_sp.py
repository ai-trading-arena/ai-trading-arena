"""League gap to the S&P 500 counts from each player's own first day (Dec 25: late joiners all showed the S&P 500's
earlier gain as a loss)."""
from arena import site, store


def test_sp_base_is_the_sp500_value_when_the_player_started(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "root", lambda: tmp_path)
    store.append("lg", "sp500", "equity", [{"t": "2026-12-21T10:00:00-05:00", "after_tax": 100000.0},
                                           {"t": "2026-12-23T10:00:00-05:00", "after_tax": 101000.0},
                                           {"t": "2026-12-24T10:00:00-05:00", "after_tax": 101009.0}])
    store.append("lg", "p01", "equity", [{"t": "2026-12-21T10:00:00-05:00", "after_tax": 100000.0}])
    store.append("lg", "p04", "equity", [{"t": "2026-12-23T12:00:00-05:00", "after_tax": 100000.0}])
    comps = [{"id": "sp500", "benchmark": True, "started": True, "after_tax": 101009.0},
             {"id": "p01", "started": True, "after_tax": 101230.0},
             {"id": "p04", "started": True, "after_tax": 100000.0},
             {"id": "p09", "started": False, "after_tax": 100000.0}]
    site._add_sp_base({"id": "lg"}, comps)
    assert comps[1]["sp_base"] == 100000.0            # started with the S&P 500: whole gain counts
    assert comps[2]["sp_base"] == 101000.0            # joined Dec 23: only the S&P 500's gain since then counts
    assert "sp_base" not in comps[3] and "sp_base" not in comps[0]
    gap = comps[2]["after_tax"] - 100000 * 101009.0 / comps[2]["sp_base"]
    assert round(gap, 2) == -8.91                      # about even, not -$1,009
