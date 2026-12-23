"""The price-panel cache (data/cache/) must give back exactly the Panel the CSVs give, and rebuild when they change."""
import shutil

import numpy as np
import pandas.testing as pdt
import pytest

from arena import config, data

FIELDS = ("open", "high", "low", "close", "volume")


def _same(a, b):
    for f in FIELDS:
        pdt.assert_frame_equal(getattr(a, f), getattr(b, f), check_exact=True, check_freq=True, check_flags=True)


@pytest.mark.parametrize("insiders", [False, True])
def test_cached_panel_equals_csv_panel_on_real_data(tmp_path, monkeypatch, insiders):
    if insiders and not (data.INSIDER_DIR / "prices").exists():
        pytest.skip("no insider price files here (downloaded by workflows)")
    monkeypatch.setattr(data, "_cache_dir", lambda: tmp_path)
    direct = data.load_panel(insiders=insiders, cache=False)
    first = data.load_panel(insiders=insiders)            # builds and writes the cache
    assert list(tmp_path.glob("panel-*.npz")), "cache file was not written"
    monkeypatch.setattr(data, "_build_panel", lambda *a: pytest.fail("should have been served from the cache"))
    cached = data.load_panel(insiders=insiders)           # read back from the cache
    _same(direct, first)
    _same(direct, cached)


def _small_history(tmp_path, monkeypatch):
    h = tmp_path / "data" / "history"
    h.mkdir(parents=True)
    for s in ("SPY", "QQQ", "_VIX"):
        shutil.copy(config.HISTORY_DIR / f"{s}.csv", h / f"{s}.csv")
    # Pin the column types this test needs (the nightly's files can change format, e.g. an Alpaca-filled day
    # writes volumes as floats): whole-number volumes for ^VIX, decimal ones for QQQ.
    # Keep only days all three files have (a day missing from one file turns its volumes into floats).
    import pandas as pd
    frames = {s: pd.read_csv(h / f"{s}.csv", index_col=0) for s in ("SPY", "QQQ", "_VIX")}
    common = frames["SPY"].index.intersection(frames["QQQ"].index).intersection(frames["_VIX"].index)
    for s, df in frames.items():
        df = df.loc[common].copy()
        if s == "_VIX":
            df["Volume"] = df["Volume"].fillna(0).astype("int64")
        elif s == "QQQ":
            df["Volume"] = df["Volume"].astype("float64") + 0.5
        df.to_csv(h / f"{s}.csv")
    monkeypatch.setattr(config, "HISTORY_DIR", h)
    return h, ["SPY", "QQQ", "^VIX"]


def test_cache_rebuilds_when_an_input_changes(tmp_path, monkeypatch):
    h, syms = _small_history(tmp_path, monkeypatch)
    before = data.load_panel(syms)
    assert before.volume.dtypes.nunique() > 1, "this small panel mixes column types (^VIX volume is int64)"
    _same(data.load_panel(syms), data.load_panel(syms, cache=False))   # mixed types round-trip through the cache
    assert list((tmp_path / "data" / "cache").glob("panel-*.npz"))
    f = h / "QQQ.csv"
    lines = f.read_text().splitlines()
    f.write_text("\n".join(lines[:-1]) + "\n")             # drop the last day
    after = data.load_panel(syms)
    _same(after, data.load_panel(syms, cache=False))
    assert after.close["QQQ"].notna().sum() == before.close["QQQ"].notna().sum() - 1


def test_cache_with_wrong_key_or_pickled_content_is_ignored(tmp_path, monkeypatch):
    _, syms = _small_history(tmp_path, monkeypatch)
    good = data.load_panel(syms, cache=False)
    path = data._cache_path(syms, "SPY", False)
    path.parent.mkdir(parents=True)
    # A file holding objects would need pickle to load: it must be refused, never unpickled.
    np.savez(path, key=np.array(["x", None], dtype=object))
    _same(good, data.load_panel(syms))
    # A well-formed file with someone else's key is replaced, not trusted.
    np.savez(path, key=np.array("not-the-key"), index=np.zeros(1, "int64"), index_dtype=np.array("datetime64[us]"),
             index_name=np.array(""), columns=np.array(["SPY"]), **{f"{f}:dtypes": np.array(["float64"]) for f in data._FIELDS},
             **{f"{f}:float64": np.zeros((1, 1)) for f in data._FIELDS})
    _same(good, data.load_panel(syms))
    with np.load(path, allow_pickle=False) as z:
        assert str(z["key"]) == data._input_key(data._panel_files(syms, False), "SPY")


def test_cache_can_be_switched_off(tmp_path, monkeypatch):
    _, syms = _small_history(tmp_path, monkeypatch)
    monkeypatch.setenv("ARENA_PANEL_CACHE", "0")
    data.load_panel(syms)
    assert not (tmp_path / "data" / "cache").exists()
