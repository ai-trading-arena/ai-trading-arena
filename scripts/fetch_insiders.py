"""Whale bot data: insider open-market purchases (SEC Form 4) plus prices for the stocks they bought.

Runs in GitHub Actions (sec.gov and Yahoo are reachable there; Claude's sandbox can't reach them).
Output goes to a GitHub Release named `insider-data`, not into git history, because the price
files for a few hundred stocks would bloat every clone:
  out/purchases.csv.gz   one row per insider purchase filing: filed, ticker, owner, role, value
  out/prices.tar.gz      daily OHLCV (.csv) for every stock that ever had a big insider-buying cluster
  out/SUMMARY.md         what was fetched (used as the release notes, so sessions can read it)

Source: SEC "Insider Transactions Data Sets" (quarterly, Form 3/4/5, since 2006).
SEC rules for automated access: a User-Agent with a contact address, at most 10 requests a second.
The contact comes from the SEC_CONTACT secret (a forwarding alias, never a personal address)
and is never printed.

Only filings are used, dated by FILING_DATE (when the public could see them), so the backtest
has no look-ahead.
"""
from __future__ import annotations

import io
import os
import sys
import tarfile
import time
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arena.safety import check_url  # noqa: E402  (refuses anything but the read-only data hosts)

OUT = ROOT / "out"
URL = "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{y}q{q}_form345.zip"
FIRST_YEAR = 2013               # one year of warm-up before the 2014 backtest start
WHALE_CLUSTER_USD = 1_000_000   # a stock qualifies once 2+ insiders bought $1M+ within 30 days
CLUSTER_DAYS = 30


def session() -> requests.Session:
    contact = os.environ.get("SEC_CONTACT", "").strip()
    if "@" not in contact:
        sys.exit("SEC_CONTACT secret is missing: add a forwarding email alias as a repo secret first.")
    s = requests.Session()
    s.headers["User-Agent"] = f"AI Trading Arena research {contact}"
    s.headers["Accept-Encoding"] = "gzip, deflate"
    return s


def _tsv(z: zipfile.ZipFile, name: str, cols: list[str]) -> pd.DataFrame:
    member = next(n for n in z.namelist() if n.upper().endswith(name))
    with z.open(member) as f:
        df = pd.read_csv(f, sep="\t", dtype=str, usecols=lambda c: c.upper() in cols, quoting=3, on_bad_lines="skip")
    df.columns = [c.upper() for c in df.columns]
    return df


def _date(s: pd.Series) -> pd.Series:
    d = pd.to_datetime(s, format="%d-%b-%Y", errors="coerce")
    if d.isna().any():
        d = d.fillna(pd.to_datetime(s.where(d.isna()), errors="coerce", format="mixed"))
    return d


def quarter(s: requests.Session, y: int, q: int) -> pd.DataFrame | None:
    r = s.get(check_url(URL.format(y=y, q=q)), timeout=120)
    time.sleep(0.2)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    sub = _tsv(z, "SUBMISSION.TSV", ["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERTRADINGSYMBOL"])
    own = _tsv(z, "REPORTINGOWNER.TSV", ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP"])
    tx = _tsv(z, "NONDERIV_TRANS.TSV", ["ACCESSION_NUMBER", "TRANS_CODE", "TRANS_ACQUIRED_DISP_CD",
                                       "TRANS_SHARES", "TRANS_PRICEPERSHARE"])
    tx = tx[(tx["TRANS_CODE"] == "P") & (tx["TRANS_ACQUIRED_DISP_CD"] == "A")].copy()
    tx["value"] = pd.to_numeric(tx["TRANS_SHARES"], errors="coerce") * pd.to_numeric(tx["TRANS_PRICEPERSHARE"], errors="coerce")
    val = tx.groupby("ACCESSION_NUMBER")["value"].sum()
    sub = sub[sub["DOCUMENT_TYPE"].isin(["4", "4/A"]) & sub["ACCESSION_NUMBER"].isin(val.index)]
    own = own.drop_duplicates("ACCESSION_NUMBER")  # first reporting owner per filing
    df = sub.merge(own, on="ACCESSION_NUMBER", how="left")
    df["value"] = df["ACCESSION_NUMBER"].map(val)
    df["filed"] = _date(df["FILING_DATE"]).dt.strftime("%Y-%m-%d")
    df["ticker"] = df["ISSUERTRADINGSYMBOL"].str.upper().str.strip().str.replace(".", "-", regex=False)
    df = df[df["ticker"].str.fullmatch(r"[A-Z][A-Z0-9-]{0,6}", na=False) & (df["value"] > 0) & df["filed"].notna()]
    return df.rename(columns={"RPTOWNERCIK": "owner", "RPTOWNER_RELATIONSHIP": "role"})[
        ["filed", "ticker", "owner", "role", "value"]]


def whales(p: pd.DataFrame) -> list[str]:
    """Tickers that had at least one cluster: 2+ different insiders, $1M+ in total, within 30 days."""
    out = []
    p = p.assign(filed=pd.to_datetime(p["filed"]))
    for t, g in p.sort_values("filed").groupby("ticker"):
        g = g.set_index("filed")
        tot = g["value"].rolling(f"{CLUSTER_DAYS}D").sum()
        n = g["owner"].astype("category").cat.codes.rolling(f"{CLUSTER_DAYS}D").apply(lambda x: len(set(x)), raw=True)
        if ((tot >= WHALE_CLUSTER_USD) & (n >= 2)).any():
            out.append(t)
    return out


def prices(tickers: list[str], dest: Path) -> list[str]:
    import yfinance as yf
    dest.mkdir(parents=True, exist_ok=True)
    got = []
    for i in range(0, len(tickers), 80):
        chunk = tickers[i:i + 80]
        df = yf.download(chunk, start=f"{FIRST_YEAR + 1}-01-01", progress=False, auto_adjust=False,
                         group_by="ticker", threads=True)
        for t in chunk:
            try:
                d = df[t][["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
            except (KeyError, TypeError):
                continue
            if len(d) > 20:
                d.index.name = "Date"
                d.round(4).to_csv(dest / f"{t}.csv")
                got.append(t)
        time.sleep(1)
    return got


def main() -> None:
    OUT.mkdir(exist_ok=True)
    s = session()
    today = date.today()
    frames, missing = [], []
    for y in range(FIRST_YEAR, today.year + 1):
        for q in range(1, 5):
            if (y, q) > (today.year, (today.month - 1) // 3 + 1):
                break
            df = quarter(s, y, q)
            if df is None:
                missing.append(f"{y}q{q}")
            else:
                frames.append(df)
                print(f"{y}q{q}: {len(df)} purchase filings")
    p = pd.concat(frames).drop_duplicates().sort_values(["filed", "ticker"])
    p.to_csv(OUT / "purchases.csv.gz", index=False)
    w = whales(p)
    got = prices(w, OUT / "prices")
    with tarfile.open(OUT / "prices.tar.gz", "w:gz") as tar:
        tar.add(OUT / "prices", arcname="prices")
    (OUT / "SUMMARY.md").write_text(
        f"Insider purchase filings: {len(p):,} ({p['filed'].min()} to {p['filed'].max()})\n\n"
        f"Quarters not published yet or missing: {', '.join(missing) or 'none'}\n\n"
        f"Whale-cluster stocks (2+ insiders, $1M+ within {CLUSTER_DAYS} days, at least once): {len(w):,}\n\n"
        f"Price history fetched: {len(got):,} stocks\n\n"
        f"Built {today.isoformat()} by scripts/fetch_insiders.py\n")
    print((OUT / "SUMMARY.md").read_text())


if __name__ == "__main__":
    main()
