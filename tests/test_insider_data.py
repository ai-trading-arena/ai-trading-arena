"""Insider data: officer titles and market cap at filing time (scripts/fetch_insiders.py), and the
whale reader in arena/strategies.py. Fixtures are made-up companies and people (tests/fixtures/insiders)."""
import io
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_insiders as fi  # noqa: E402

from arena import data, strategies  # noqa: E402
from arena.data import Panel  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "insiders"


def _quarter_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f in sorted((FIX / "form345").glob("*.tsv")):
            z.write(f, f"2024q1_form345/{f.name}")
    return buf.getvalue()


def _facts_zip(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        for f in sorted((FIX / "companyfacts").glob("*.json")):
            z.write(f, f.name)
    return path


class _Resp:
    def __init__(self, status, content=b""):
        self.status_code, self.content = status, content

    def iter_content(self, n):
        for i in range(0, len(self.content), n):
            yield self.content[i:i + n]


@pytest.mark.parametrize("title, role, want", [
    ("President and Chief Executive Officer", "Director,Officer", "CEO"),
    ("Co-CEO", "Officer", "CEO"),
    ("Chairman & CEO", "Director,Officer", "CEO"),
    ("EVP &amp; CFO", "Officer", "CFO"),
    ("SVP, Chief Financial Officer", "Officer", "CFO"),
    ("President", "Officer", "President"),
    ("Pres. and COO", "Officer", "President"),
    ("Executive Vice President", "Officer", "Other officer"),
    ("Sr. Vice-President, Sales", "Officer", "Other officer"),
    ("Chief Operating Officer", "Officer", "COO"),
    ("Executive Chairman", "Director,Officer", "Chair"),
    ("Chairman of the Board", "Director", "Chair"),
    ("Vice Chairman", "Director", "Director"),
    ("See Remarks", "Officer", "Other officer"),
    (None, "Director", "Director"),
    (float("nan"), "TenPercentOwner", "10% owner"),
    ("", "Other", ""),
    (None, None, ""),
])
def test_normalize_title(title, role, want):
    assert fi.normalize_title(title, role) == want


def test_quarter_keeps_old_columns_and_adds_title_cik_price(monkeypatch):
    monkeypatch.setattr(fi, "safe_get", lambda url, **kw: _Resp(200, _quarter_zip()))
    monkeypatch.setattr(fi.time, "sleep", lambda s: None)
    df = fi.quarter(object(), 2024, 1)
    assert list(df.columns) == fi.COLUMNS and fi.COLUMNS[:5] == ["filed", "ticker", "owner", "role", "value"]
    got = {(r.filed, r.ticker): r for r in df.itertuples()}
    # sales, form 5s and filings with no listed stock are still left out; the 4/A keeps its first owner
    assert sorted(got) == [("2024-01-05", "TSTC"), ("2024-01-08", "TSTC"), ("2024-01-10", "TSTC"),
                           ("2024-01-12", "SMPL"), ("2024-01-15", "SMPL"), ("2024-01-16", "SMPL"),
                           ("2024-01-17", "EXHO")]
    want = {  # (owner, role, value, title, issuer_cik, price)
        ("2024-01-05", "TSTC"): ("0000900001", "Director,Officer", 200_000, "CEO", "0000000101", 20.0),
        ("2024-01-08", "TSTC"): ("0000900002", "Officer", 210_000, "Other officer", "0000000101", 21.0),
        ("2024-01-10", "TSTC"): ("0000900003", "Director", 21_000, "Director", "0000000101", 21.0),
        ("2024-01-12", "SMPL"): ("0000900004", "TenPercentOwner", 500_000, "10% owner", "0000000102", 5.0),
        ("2024-01-15", "SMPL"): ("0000900005", "Director", 10_000, "Chair", "0000000102", 5.0),
        ("2024-01-16", "SMPL"): ("0000900006", "Officer", 22_000, "CFO", "0000000102", 5.5),
        ("2024-01-17", "EXHO"): ("0000900008", "Officer", 12_000, "COO", "0000000103", 12.0),
    }
    for k, (owner, role, value, title, cik, price) in want.items():
        r = got[k]
        assert (r.owner, r.role, r.value, r.title, r.issuer_cik, r.price) == (owner, role, value, title, cik, price)
    assert df["shares_out"].isna().all() and df["mcap"].isna().all()   # filled later from company facts


def test_quarter_without_title_column_still_works(monkeypatch):
    """An older or reshaped data set with no title column: titles fall back to the relationship."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f in sorted((FIX / "form345").glob("*.tsv")):
            text = f.read_text()
            if f.name == "REPORTINGOWNER.tsv":
                text = "\n".join("\t".join(c for i, c in enumerate(line.split("\t")) if i != 4)
                                 for line in text.splitlines()) + "\n"
            z.writestr(f.name, text)
    df = fi.parse_quarter(zipfile.ZipFile(io.BytesIO(buf.getvalue())))
    assert dict(zip(df["filed"], df["title"]))["2024-01-05"] == "Other officer"
    assert dict(zip(df["filed"], df["title"]))["2024-01-10"] == "Director"


def test_market_cap_is_point_in_time(tmp_path):
    p = fi.parse_quarter(zipfile.ZipFile(io.BytesIO(_quarter_zip())))
    facts = fi.read_companyfacts(_facts_zip(tmp_path / "companyfacts.zip"),
                                 list(p["issuer_cik"].unique()) + ["0000000999", None])
    out = fi.add_market_cap(p, facts)
    assert list(out.columns) == fi.COLUMNS
    pd.testing.assert_frame_equal(out[fi.BASE_COLUMNS].reset_index(drop=True), p[fi.BASE_COLUMNS].reset_index(drop=True))
    m = dict(zip(out["filed"] + " " + out["ticker"], zip(out["shares_out"], out["mcap"])))
    assert m["2024-01-05 TSTC"] == (50e6, 1e9)           # the 10-K filed Jan 7 is not known yet
    assert m["2024-01-08 TSTC"] == (52e6, 52e6 * 21)    # now it is (and the repeated Nov fact counted once)
    assert m["2024-01-12 SMPL"] == (40e6, 2e8)          # two share classes in one filing are added up
    assert m["2024-01-16 SMPL"] == (40e6, 2.2e8)        # the March 2024 figure is in the future: ignored
    assert np.isnan(m["2024-01-17 EXHO"][0]) and np.isnan(m["2024-01-17 EXHO"][1])  # us-gaap fallback, too old


def test_companyfacts_download_is_streamed_and_deleted(tmp_path, monkeypatch):
    body = _facts_zip(tmp_path / "src.zip").read_bytes()
    calls = []
    monkeypatch.setattr(fi, "OUT", tmp_path / "out")
    (tmp_path / "out").mkdir()

    def fake_get(url, **kw):
        calls.append((url, kw.get("stream")))
        return _Resp(200, body)
    monkeypatch.setattr(fi, "safe_get", fake_get)
    facts, note = fi.companyfacts(object(), ["0000000101"])
    assert calls == [(fi.COMPANYFACTS_ZIP, True)]
    assert set(facts["issuer_cik"]) == {"0000000101"} and len(facts) == 2
    assert not (tmp_path / "out" / "companyfacts.zip").exists() and note.endswith("GB")
    monkeypatch.setattr(fi, "safe_get", lambda url, **kw: _Resp(404))
    assert fi.companyfacts(object(), ["0000000101"]) == (None, "HTTP 404")   # no market cap, rebuild goes on


def test_recent_form4_parses_title_cik_and_price():
    row = fi.parse_form4((FIX / "form4_test_corp.txt").read_text(), "2024-01-19")
    assert {k: row[k] for k in fi.BASE_COLUMNS} == {"filed": "2024-01-19", "ticker": "TSTC", "owner": "0000900010",
                                                    "role": "Officer", "value": 84_000.0}
    assert (row["title"], row["issuer_cik"], row["price"]) == ("CFO", "0000000101", 21.0)
    assert np.isnan(row["shares_out"]) and np.isnan(row["mcap"])
    assert list(row) == fi.COLUMNS


def test_every_outside_request_goes_through_safe_get():
    src = (ROOT / "scripts" / "fetch_insiders.py").read_text()
    assert not re.search(r"requests\.(get|post|request)\(|\bs\.get\(|session\(\)\.get\(", src)
    assert "sec.gov" in fi.COMPANYFACTS_ZIP and fi.COMPANYFACTS_ZIP.startswith("https://www.sec.gov/")


# ---------------------------------------------------------------- reader: picks unchanged
def _old_reader(files):
    """insider_purchases() as it was before the extra columns (Dec 22), for comparison."""
    df = pd.concat(pd.read_csv(f, dtype={"owner": str}) for f in files).drop_duplicates()
    df = df[~df["ticker"].isin({"NONE", "NA", "N-A", "NULL", "TBD", "PRIVATE"})]
    df["filed"] = pd.to_datetime(df["filed"])
    return df.sort_values("filed").reset_index(drop=True)


def _synthetic(seed=7):
    """Two years of made-up filings for 12 fake tickers, with clusters, repeats and a NONE ticker."""
    rng = np.random.default_rng(seed)
    days = list(pd.bdate_range("2023-01-02", "2024-12-31").strftime("%Y-%m-%d"))
    tickers = [f"TST{c}" for c in "ABCDEFGHIJKL"]
    rows = []
    for _ in range(900):
        rows.append((str(rng.choice(days)), str(rng.choice(tickers + ["NONE"])),
                     f"{rng.integers(900000, 900060):010d}",
                     str(rng.choice(["Director", "Officer", "Director,Officer", "TenPercentOwner"])),
                     float(rng.choice([5e4, 2e5, 4e5, 7e5, 1.5e6, 3e6]))))
    base = pd.DataFrame(rows, columns=fi.BASE_COLUMNS).sort_values(["filed", "ticker"])
    rec = pd.concat([base.tail(60), base.sample(20, random_state=1)])   # recent feed overlaps the rebuild
    return base, rec, tickers


def _with_extras(df, seed, blank_share=0.3):
    rng = np.random.default_rng(seed)
    out = df.copy()
    out["title"] = rng.choice(["CEO", "CFO", "President", "COO", "Chair", "Other officer", "Director", "10% owner", ""],
                              len(df))
    out["issuer_cik"] = [f"{100 + int(t[-1], 36):010d}" if t != "NONE" else "" for t in df["ticker"]]
    out["price"] = rng.uniform(2, 80, len(df)).round(4)
    out["shares_out"] = np.where(rng.random(len(df)) < blank_share, np.nan, rng.uniform(1e6, 5e8, len(df)).round(0))
    out["mcap"] = (out["shares_out"] * out["price"]).round(0)
    return out


def _panel(tickers):
    idx = pd.bdate_range("2023-01-02", "2024-12-31")
    rng = np.random.default_rng(3)
    close = pd.DataFrame({t: rng.uniform(3, 60, len(idx)) for t in tickers + ["SPY"]}, index=idx)
    vol = pd.DataFrame({t: rng.uniform(1e5, 3e6, len(idx)) for t in tickers + ["SPY"]}, index=idx)
    return Panel(open=close, high=close, low=close, close=close, volume=vol)


PARAMS = [
    {"top_n": 8, "fallback": "SPY", "min_insiders": 3, "min_usd": 1e6, "min_dollar_volume": 1e6},
    {"top_n": 4, "fallback": "SPY", "min_insiders": 2, "min_usd": 5e5, "min_dollar_volume": 2e7, "lookback_days": 14},
    {"top_n": 10, "fallback": "SPY", "min_insiders": 2, "min_usd": 1e6, "min_price": 20, "min_dollar_volume": 0},
]


def test_picks_identical_before_and_after_extra_columns(tmp_path, monkeypatch):
    base, rec, tickers = _synthetic()
    old_dir, new_dir = tmp_path / "old", tmp_path / "new"
    old_dir.mkdir(), new_dir.mkdir()
    base.to_csv(old_dir / "purchases.csv.gz", index=False)
    rec.to_csv(old_dir / "recent.csv.gz", index=False)
    _with_extras(base, 1).to_csv(new_dir / "purchases.csv.gz", index=False)
    # recent copies of the same filings carry different (or no) extras: they must still count once
    recx = _with_extras(rec, 2, blank_share=1.0)
    recx["mcap"] = np.nan
    recx.to_csv(new_dir / "recent.csv.gz", index=False)

    before = _old_reader([old_dir / "purchases.csv.gz", old_dir / "recent.csv.gz"])
    panel = _panel(tickers)
    close, adv = panel.close, panel.adv()

    for d in (old_dir, new_dir):
        monkeypatch.setattr(data, "INSIDER_DIR", d)
        monkeypatch.setattr(strategies, "_PURCHASES", None)
        after = strategies.insider_purchases()
        assert set(strategies.INSIDER_EXTRA_COLUMNS) <= set(after.columns)   # loaded (empty for old files)
        pd.testing.assert_frame_equal(after[fi.BASE_COLUMNS], before[fi.BASE_COLUMNS])
        if d is new_dir:
            assert (after["title"] != "").any() and after["mcap"].notna().any()
            assert after["mcap"].dtype == float and after["title"].map(type).eq(str).all()
        else:
            assert (after["title"] == "").all() and after["mcap"].isna().all()
        n_picks = 0
        for p in PARAMS:
            for i, day in list(enumerate(panel.dates))[::3]:   # every 3rd day (all month starts via targets below)
                a = strategies.whale_picks(before, close.iloc[i], adv.iloc[i], day, p)
                b = strategies.whale_picks(after, close.iloc[i], adv.iloc[i], day, p)
                assert a == b, (d.name, p, day)
                n_picks += len(a)
            monkeypatch.setattr(strategies, "_PURCHASES", before)
            t_before = strategies.insider_targets(panel, p)
            monkeypatch.setattr(strategies, "_PURCHASES", after)
            assert strategies.insider_targets(panel, p) == t_before
        assert n_picks > 150   # the comparison really exercised picks, not empty lists
