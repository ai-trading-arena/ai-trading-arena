"""Whale bot data: insider open-market purchases (SEC Form 4) plus prices for the stocks they bought.

Runs in GitHub Actions (sec.gov and Yahoo are reachable there; Claude's sandbox can't reach them).
Output goes to a GitHub Release named `insider-data`, not into git history, because the price
files for a few hundred stocks would bloat every clone:
  out/purchases.csv.gz   one row per insider purchase filing: filed, ticker, owner, role, value,
                         then (added Dec 22, empty when unknown) title, issuer_cik, price, shares_out, mcap
  out/prices.tar.gz      daily OHLCV (.csv) for every stock that ever had a big insider-buying cluster
  out/SUMMARY.md         what was fetched (used as the release notes, so sessions can read it)

Source: SEC "Insider Transactions Data Sets" (quarterly, Form 3/4/5, since 2006).
SEC rules for automated access: a User-Agent with a contact address, at most 10 requests a second.
The contact comes from the SEC_CONTACT secret (sent only to the SEC and, for the event calendar, bls.gov; never written to a file or log)
and is never printed.

Only filings are used, dated by FILING_DATE (when the public could see them), so the backtest
has no look-ahead.

Extra columns (research only; the bot reads the first five):
  title       the buyer's job, normalized: CEO, CFO, President, COO, Chair, Other officer, Director,
              10% owner (empty if none applies). From RPTOWNER_TITLE in the data sets' REPORTINGOWNER
              table (officerTitle in the Form 4 XML for the recent feed), so no extra downloads.
  issuer_cik  the company's SEC id (ISSUERCIK / issuerCik).
  price       average price paid per share in the filing (value / shares bought).
  shares_out  shares outstanding as last reported before the filing date: dei:EntityCommonStockSharesOutstanding
              (us-gaap:CommonStockSharesOutstanding if a company never reports it) from SEC XBRL company facts.
              Uses the bulk companyfacts.zip on www.sec.gov (one request, about 1 to 2 GB) instead of one
              data.sec.gov call per company, so no new host and no thousands of requests. A fact counts only
              from the day it was filed, and only if its "as of" date is at most 400 days before the filing.
              Share classes reported in the same filing for the same date are added up.
  mcap        market cap at filing time = shares_out * price. The filing's own price, not the Yahoo close:
              Yahoo closes are split-adjusted (wrong against the shares reported at the time) and exist only
              for the few hundred whale-cluster stocks, while small caps are the point of the research.
  The full rebuild fills all five; the nightly recent feed fills title, issuer_cik and price only.
"""
from __future__ import annotations

import html
import io
import json
import os
import re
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
from arena.safety import safe_get  # noqa: E402  (refuses anything but the read-only data hosts)
from arena.strategies import NOT_TICKERS, TICKER_RE, implausible_purchases  # noqa: E402  (one rule for both)

OUT = ROOT / "out"
URLS = [  # SEC has moved these files before; try each pattern, record what answered in SUMMARY.md
    "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{y}q{q}_form345.zip",
    "https://www.sec.gov/files/structureddata/data/form-345/{y}q{q}_form345.zip",
    "https://www.sec.gov/files/dera/data/form-345/{y}q{q}_form345.zip",
]
DAILY_INDEX = "https://www.sec.gov/Archives/edgar/daily-index/{y}/QTR{q}/form.{ymd}.idx"
ARCHIVE = "https://www.sec.gov/Archives/{path}"
COMPANYFACTS_ZIP = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"
BASE_COLUMNS = ["filed", "ticker", "owner", "role", "value"]   # what the bot reads; never change or reorder
EXTRA_COLUMNS = ["title", "issuer_cik", "price", "shares_out", "mcap"]
COLUMNS = BASE_COLUMNS + EXTRA_COLUMNS
SHARES_MAX_AGE_DAYS = 400      # ignore a shares-outstanding figure older than this at filing time
FIRST_YEAR = 2013               # one year of warm-up before the 2014 backtest start
WHALE_CLUSTER_USD = 1_000_000   # a stock qualifies once 2+ insiders bought $1M+ within 30 days
CLUSTER_DAYS = 30
DROPPED: dict[str, int] = {}   # implausible rows left out, per source (SUMMARY.md and the log)


def drop_implausible(df: pd.DataFrame, source: str) -> pd.DataFrame:
    """Leave out rows that can't be a real purchase of a listed stock (arena.strategies.implausible_purchases:
    bad or NONE ticker, over $5B, over $1M a share, more shares than the company had). Counted, never printed
    row by row."""
    bad = implausible_purchases(df) if len(df) else pd.Series(False, index=df.index)
    DROPPED[source] = DROPPED.get(source, 0) + int(bad.sum())
    return df[~bad]


def session() -> requests.Session:
    contact = os.environ.get("SEC_CONTACT", "").strip()
    if "@" not in contact:
        sys.exit("SEC_CONTACT secret is missing: add a contact email as a repo secret first.")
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


TRIED: dict[str, list[int]] = {}

# Checked in this order, so "President and CEO" is CEO and "Executive Vice President" is not President.
_TITLES = [
    ("CEO", r"\bc\.?e\.?o\b|chief executive|principal executive"),
    ("CFO", r"\bc\.?f\.?o\b|chief financial|principal financial"),
    ("President", r"(?<!vice )(?<!vice-)(?<!\bv\.)\bpres(?:ident)?\b"),
    ("COO", r"\bc\.?o\.?o\b|chief operating"),
    ("Chair", r"(?<!vice )(?<!vice-)\bchair(?:man|woman|person)?\b"),
]


def normalize_title(title, role) -> str:
    """Officer title + relationship -> CEO, CFO, President, COO, Chair, Other officer, Director, 10% owner or ''."""
    t = re.sub(r"\s+", " ", html.unescape(str(title or "")).lower()) if isinstance(title, str) else ""
    for label, pattern in _TITLES:
        if re.search(pattern, t):
            return label
    r = str(role or "").lower() if isinstance(role, str) else ""
    if "officer" in r:
        return "Other officer"
    if "director" in r:
        return "Director"
    if "tenpercent" in r or "10%" in r:
        return "10% owner"
    return ""


def quarter(s: requests.Session, y: int, q: int) -> pd.DataFrame | None:
    r = None
    for pattern in URLS:
        r = safe_get(pattern.format(y=y, q=q), session=s, timeout=120)
        time.sleep(0.2)
        TRIED.setdefault(f"{y}q{q}", []).append(r.status_code)
        if r.status_code == 200:
            break
    if r is None or r.status_code != 200:
        return None
    return parse_quarter(zipfile.ZipFile(io.BytesIO(r.content)))


def parse_quarter(z: zipfile.ZipFile) -> pd.DataFrame:
    """One quarter's data set zip -> purchase filings (COLUMNS; shares_out and mcap are filled later)."""
    sub = _tsv(z, "SUBMISSION.TSV", ["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERTRADINGSYMBOL", "ISSUERCIK"])
    own = _tsv(z, "REPORTINGOWNER.TSV", ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP",
                                         "RPTOWNER_TITLE", "OFFICER_TITLE"])
    tx = _tsv(z, "NONDERIV_TRANS.TSV", ["ACCESSION_NUMBER", "TRANS_CODE", "TRANS_ACQUIRED_DISP_CD",
                                       "TRANS_SHARES", "TRANS_PRICEPERSHARE"])
    tx = tx[(tx["TRANS_CODE"] == "P") & (tx["TRANS_ACQUIRED_DISP_CD"] == "A")].copy()
    tx["shares"] = pd.to_numeric(tx["TRANS_SHARES"], errors="coerce")
    tx["value"] = tx["shares"] * pd.to_numeric(tx["TRANS_PRICEPERSHARE"], errors="coerce")
    val = tx.groupby("ACCESSION_NUMBER")["value"].sum()
    shares = tx[tx["value"].notna()].groupby("ACCESSION_NUMBER")["shares"].sum()
    sub = sub[sub["DOCUMENT_TYPE"].isin(["4", "4/A"]) & sub["ACCESSION_NUMBER"].isin(val.index)]
    own = own.drop_duplicates("ACCESSION_NUMBER")  # first reporting owner per filing
    df = sub.merge(own, on="ACCESSION_NUMBER", how="left")
    df["value"] = df["ACCESSION_NUMBER"].map(val)
    title_col = next((c for c in ("RPTOWNER_TITLE", "OFFICER_TITLE") if c in df.columns), None)
    titles = df[title_col] if title_col else pd.Series("", index=df.index)
    df["title"] = [normalize_title(t, r) for t, r in zip(titles, df.get("RPTOWNER_RELATIONSHIP", titles))]
    df["issuer_cik"] = df["ISSUERCIK"].str.strip().str.zfill(10) if "ISSUERCIK" in df.columns else ""
    n = df["ACCESSION_NUMBER"].map(shares)
    df["price"] = (df["value"] / n.where(n > 0)).round(4)
    df["shares_out"] = float("nan")
    df["mcap"] = float("nan")
    df["filed"] = _date(df["FILING_DATE"]).dt.strftime("%Y-%m-%d")
    df["ticker"] = df["ISSUERTRADINGSYMBOL"].str.upper().str.strip().str.replace(".", "-", regex=False)
    df = df[df["ticker"].str.fullmatch(TICKER_RE, na=False) & ~df["ticker"].isin(NOT_TICKERS)
            & (df["value"] > 0) & df["filed"].notna()]
    return df.rename(columns={"RPTOWNERCIK": "owner", "RPTOWNER_RELATIONSHIP": "role"})[COLUMNS]


# ---------------------------------------------------------------- shares outstanding and market cap
def share_facts(facts: dict, cik: str) -> list[tuple]:
    """One company-facts JSON -> [(issuer_cik, filed, end, shares)], one row per filing and "as of" date."""
    for ns, tag in (("dei", "EntityCommonStockSharesOutstanding"), ("us-gaap", "CommonStockSharesOutstanding")):
        units = facts.get("facts", {}).get(ns, {}).get(tag, {}).get("units", {}).get("shares", [])
        seen, tot = set(), {}
        for u in units:
            try:
                key, v = (u["accn"], u["filed"], u["end"]), float(u["val"])
            except (KeyError, TypeError, ValueError):
                continue
            if v > 0 and (key, v) not in seen:   # the same fact repeated; different values are share classes
                seen.add((key, v))
                tot[key] = tot.get(key, 0.0) + v
        if tot:
            return [(cik, filed, end, v) for (_, filed, end), v in tot.items()]
    return []


def read_companyfacts(path: Path, ciks) -> pd.DataFrame:
    """Shares-outstanding facts for these companies from the bulk companyfacts.zip."""
    rows = []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for cik in sorted({c for c in ciks if isinstance(c, str) and c.isdigit()}):
            name = f"CIK{int(cik):010d}.json"
            if name in names:
                try:
                    rows += share_facts(json.loads(z.read(name)), cik)
                except ValueError:
                    continue
    return pd.DataFrame(rows, columns=["issuer_cik", "known", "end", "shares_out"])


def add_market_cap(p: pd.DataFrame, facts: pd.DataFrame) -> pd.DataFrame:
    """Fill shares_out (last figure filed on or before each filing date, at most 400 days old) and mcap."""
    p = p.drop(columns=["shares_out", "mcap"], errors="ignore").reset_index(drop=True)
    p["_row"] = range(len(p))
    p["_filed"] = pd.to_datetime(p["filed"])
    f = facts.assign(known=pd.to_datetime(facts["known"], errors="coerce"),
                     end=pd.to_datetime(facts["end"], errors="coerce")).dropna(subset=["known", "end"])
    f = f.sort_values(["known", "end"]).drop_duplicates(["issuer_cik", "known"], keep="last")
    left = p[p["issuer_cik"].notna() & (p["issuer_cik"] != "")].sort_values("_filed")
    m = pd.merge_asof(left[["_row", "_filed", "issuer_cik"]], f.sort_values("known"), left_on="_filed",
                      right_on="known", by="issuer_cik", direction="backward")
    m.loc[(m["_filed"] - m["end"]).dt.days > SHARES_MAX_AGE_DAYS, "shares_out"] = float("nan")
    p["shares_out"] = p["_row"].map(m.set_index("_row")["shares_out"])
    p["mcap"] = (p["shares_out"] * pd.to_numeric(p["price"], errors="coerce")).round(0)
    return p.drop(columns=["_row", "_filed"])[COLUMNS]


def companyfacts(s: requests.Session, ciks) -> tuple[pd.DataFrame | None, str]:
    """Download companyfacts.zip once (streamed to disk), read only these companies, delete it."""
    path = OUT / "companyfacts.zip"
    try:
        r = safe_get(COMPANYFACTS_ZIP, session=s, timeout=300, stream=True)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}"
        with open(path, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        size = path.stat().st_size
        return read_companyfacts(path, ciks), f"{size / 1e9:.1f} GB"
    except (requests.RequestException, zipfile.BadZipFile, OSError) as e:
        return None, type(e).__name__
    finally:
        path.unlink(missing_ok=True)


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


def price_tickers(p: pd.DataFrame) -> list[str]:
    """Stocks the full rebuild fetches prices for: clusters in the quarterly data AND in the daily feed
    (data/insiders/recent.csv.gz). The quarterly data ends months back, so before Dec 23 a rebuild threw away
    the prices the nightly job had fetched for this month's new clusters (Dec 22: 13 of 18, PAM among them),
    and the bot could not buy them until the next nightly run fetched them again."""
    rec = ROOT / "data" / "insiders" / "recent.csv.gz"
    if rec.exists():
        r = pd.read_csv(rec, dtype={"ticker": str, "owner": str, "title": str, "issuer_cik": str})
        p = pd.concat([p, drop_implausible(r.reindex(columns=COLUMNS), "recent (rebuild)")])
    return sorted(set(whales(p)))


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


# ---------------------------------------------------------------- recent filings (daily)
# The quarterly data sets arrive months late. For live trading, read each day's
# Form 4 filings straight from EDGAR's daily index and keep open-market purchases.
def _x(block: str, tag: str) -> str | None:
    """Text of the first <tag>, or of its <value> child. Form 4s often put a footnote next to the value
    (<transactionPricePerShare><value>12.5</value><footnoteId id="F1"/></...>, e.g. a weighted average
    price); before Dec 23 that made the field unreadable and the purchase was silently skipped."""
    m = re.search(rf"<{tag}(?:\s[^>]*)?>(.*?)</{tag}>", block, re.S)
    if not m:
        return None
    v = re.search(r"<value>(.*?)</value>", m.group(1), re.S)
    return html.unescape(v.group(1) if v else re.sub(r"<[^>]*>", "", m.group(1))).strip()


def _num(s: str | None) -> float:
    """A Form 4 number ("1,250" or "12.50"); ValueError/TypeError when missing or not a number."""
    return float(s.replace(",", "").replace("$", "").strip())


def parse_form4(text: str, filed: str) -> dict | None:
    """One Form 4 submission -> {filed, ticker, owner, role, value, title, issuer_cik, price} if it reports
    open-market purchases (shares_out and mcap stay empty: only the full rebuild fills them)."""
    xml = text[text.find("<ownershipDocument"):text.rfind("</ownershipDocument>")]
    if not xml:
        return None
    total = shares = 0.0
    for tx in re.findall(r"<nonDerivativeTransaction>(.*?)</nonDerivativeTransaction>", xml, re.S):
        if _x(tx, "transactionCode") != "P" or _x(tx, "transactionAcquiredDisposedCode") != "A":
            continue
        try:
            n, px = _num(_x(tx, "transactionShares")), _num(_x(tx, "transactionPricePerShare"))
        except (AttributeError, TypeError, ValueError):
            continue
        if not (n > 0 and px > 0):
            continue
        total += n * px
        shares += n
    ticker = (_x(xml, "issuerTradingSymbol") or "").upper().replace(".", "-")
    if total <= 0 or not re.fullmatch(TICKER_RE, ticker) or ticker in NOT_TICKERS:
        return None
    roles = [r for r, t in (("Director", "isDirector"), ("Officer", "isOfficer"), ("TenPercentOwner", "isTenPercentOwner"))
             if (_x(xml, t) or "").lower() in ("1", "true")]
    role = ",".join(roles)
    cik = (_x(xml, "issuerCik") or "").strip()
    return {"filed": filed, "ticker": ticker, "owner": _x(xml, "rptOwnerCik"), "role": role, "value": total,
            "title": normalize_title(_x(xml, "officerTitle"), role),
            "issuer_cik": cik.zfill(10) if cik.isdigit() else "",
            "price": round(total / shares, 4) if shares > 0 else float("nan"),
            "shares_out": float("nan"), "mcap": float("nan")}


def recent(s: requests.Session, days: int) -> pd.DataFrame:
    from datetime import timedelta
    rows, seen = [], set()
    for k in range(days, -1, -1):
        d = date.today() - timedelta(days=k)
        if d.weekday() >= 5:
            continue
        r = safe_get(DAILY_INDEX.format(y=d.year, q=(d.month - 1) // 3 + 1, ymd=d.strftime("%Y%m%d")), session=s, timeout=60)
        time.sleep(0.12)
        if r.status_code != 200:
            continue
        paths = []
        for line in r.text.splitlines():
            parts = line.split()
            if parts and parts[0] in ("4", "4/A") and parts[-1].endswith(".txt") and parts[-1] not in seen:
                seen.add(parts[-1])
                paths.append(parts[-1])
        for path in paths:
            f = safe_get(ARCHIVE.format(path=path), session=s, timeout=60)
            time.sleep(0.12)   # SEC asks for at most 10 requests a second
            if f.status_code == 200:
                row = parse_form4(f.text, d.isoformat())
                if row:
                    rows.append(row)
        print(f"{d}: {len(paths)} Form 4 filings, {len(rows)} purchases so far", flush=True)
    return pd.DataFrame(rows, columns=COLUMNS)


def merge_recent(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """The daily feed after a fetch: a filing fetched again replaces its earlier copy (same day, stock and
    buyer), so a re-run after a parsing fix (Dec 23: footnoted prices) corrects values instead of adding a
    second, different row next to the old one. Old files lack the extra columns."""
    key = ["filed", "ticker", "owner"]
    def keys(d):
        return pd.Series(list(zip(*(d[c].astype(str) for c in key))), index=d.index, dtype=object)
    if len(old) and len(new):
        old = old[~keys(old).isin(set(keys(new)))]
    return pd.concat([old, new]).reindex(columns=COLUMNS).drop_duplicates(BASE_COLUMNS)


def main_recent(days: int) -> None:
    """Append the last `days` days of purchases to out/recent.csv.gz (keeping earlier rows from data/insiders)."""
    OUT.mkdir(exist_ok=True)
    new = recent(session(), days)
    old_f = ROOT / "data" / "insiders" / "recent.csv.gz"
    old = (pd.read_csv(old_f, dtype={"ticker": str, "owner": str, "title": str, "issuer_cik": str})
           if old_f.exists() else new.iloc[0:0])
    allr = merge_recent(old, new)
    allr = drop_implausible(allr, "recent").sort_values(["filed", "ticker"])
    allr.to_csv(OUT / "recent.csv.gz", index=False)
    print(f"recent purchases: {len(allr):,} rows, {allr['filed'].min()} to {allr['filed'].max()}"
          f" ({DROPPED['recent']} implausible rows left out)")
    # New whale stocks need price history too, or the bot can't size or buy them.
    prices_dir = ROOT / "data" / "insiders" / "prices"
    if prices_dir.exists():
        need = [t for t in whales(allr) if not (prices_dir / f"{t}.csv").exists()]
        got = prices(need, prices_dir) if need else []
        if got:
            with tarfile.open(OUT / "prices.tar.gz", "w:gz") as tar:
                tar.add(prices_dir, arcname="prices")
        print(f"new whale stocks: {len(need)}, prices fetched: {len(got)}")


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
    p = pd.concat(frames).drop_duplicates(BASE_COLUMNS).sort_values(["filed", "ticker"])
    facts, fetched = companyfacts(s, p["issuer_cik"].dropna().unique())
    if facts is not None:
        p = add_market_cap(p, facts)
    p = drop_implausible(p, "quarterly")
    p.to_csv(OUT / "purchases.csv.gz", index=False)
    w = price_tickers(p)
    got = prices(w, OUT / "prices")
    with tarfile.open(OUT / "prices.tar.gz", "w:gz") as tar:
        tar.add(OUT / "prices", arcname="prices")
    (OUT / "SUMMARY.md").write_text(
        f"Insider purchase filings: {len(p):,} ({p['filed'].min()} to {p['filed'].max()})\n\n"
        f"Quarters not published yet or missing: {', '.join(missing) or 'none'}"
        f" (HTTP status per URL pattern: {', '.join(f'{k} {v}' for k, v in TRIED.items() if k in missing) or 'n/a'})\n\n"
        f"Buyer title known (CEO, CFO, ..., Director, 10% owner): {(p['title'].fillna('') != '').mean():.0%} of filings"
        f" ({', '.join(f'{k} {v:,}' for k, v in p['title'].fillna('').replace('', 'none').value_counts().items())})\n\n"
        f"Market cap at filing time: {p['mcap'].notna().mean():.0%} of filings"
        f" (company facts download: {fetched})\n\n"
        f"Implausible rows left out (bad ticker, over $5B, over $1M a share, more shares than outstanding):"
        f" {DROPPED.get('quarterly', 0):,}\n\n"
        f"Whale-cluster stocks (2+ insiders, $1M+ within {CLUSTER_DAYS} days, at least once,"
        f" quarterly data plus the daily feed): {len(w):,}\n\n"
        f"Price history fetched: {len(got):,} stocks\n\n"
        f"Built {today.isoformat()} by scripts/fetch_insiders.py\n")
    print((OUT / "SUMMARY.md").read_text())


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--recent":
        main_recent(int(sys.argv[2]))
    else:
        main()
