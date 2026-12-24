"""Whale bot data: insider open-market purchases (SEC Form 4) plus prices for the stocks they bought.

Runs in GitHub Actions (sec.gov, Yahoo and Alpaca are reachable there; Claude's sandbox can't reach them).
Prices: Yahoo first; stocks Yahoo can't price (small and delisted ones, mostly) come from Alpaca's read-only
market-data API when ALPACA_API_KEY / ALPACA_SECRET_KEY are set (owner approved Dec 23, P-20261223-5; see
alpaca_prices). price_sources.csv in prices.tar.gz says which source priced each stock.
Output goes to a GitHub Release named `insider-data`, not into git history, because the price
files for a few hundred stocks would bloat every clone:
  out/purchases.csv.gz   one row per insider purchase filing: filed, ticker, owner, role, value,
                         then (added Dec 22, empty when unknown) title, issuer_cik, price, shares_out, mcap
  out/prices.tar.gz      daily OHLCV (.csv) for every stock that ever had a big insider-buying cluster, plus
                         price_sources.csv (symbol,source: yahoo or alpaca) next to the prices/ folder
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

Daily feed (`--recent N [--full]`, out/recent.csv.gz): EDGAR's daily index for the last N days. Days already in the
feed are not downloaded again (only yesterday, today and the Saturday refresh are; `--full` forces the whole window).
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
from datetime import date, timedelta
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


def with_recent(p: pd.DataFrame) -> pd.DataFrame:
    """The quarterly purchases plus the daily feed (data/insiders/recent.csv.gz) when it is there."""
    rec = ROOT / "data" / "insiders" / "recent.csv.gz"
    if rec.exists():
        r = pd.read_csv(rec, dtype={"ticker": str, "owner": str, "title": str, "issuer_cik": str})
        p = pd.concat([p, drop_implausible(r.reindex(columns=COLUMNS), "recent (rebuild)")])
    return p


def price_tickers(p: pd.DataFrame) -> list[str]:
    """Stocks the full rebuild fetches prices for: clusters in the quarterly data AND in the daily feed
    (data/insiders/recent.csv.gz). The quarterly data ends months back, so before Dec 23 a rebuild threw away
    the prices the nightly job had fetched for this month's new clusters (Dec 22: 13 of 18, PAM among them),
    and the bot could not buy them until the next nightly run fetched them again."""
    return sorted(set(whales(with_recent(p))))


def prices(tickers: list[str], dest: Path) -> list[str]:
    """Yahoo daily history (Open/High/Low/Close/Volume; split-adjusted, not dividend-adjusted, like
    data/history) for these stocks, one csv each. Returns the ones it priced."""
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


# ---------------------------------------------------------------- Alpaca fallback (owner approved Dec 23, P-20261223-5)
# Yahoo has dropped most small and delisted cluster stocks (19 to 31% of clusters had prices before Dec 23).
# Alpaca's market-data API (read-only, data.alpaca.markets through arena.safety.safe_get; never a trading
# endpoint) keeps history for delisted symbols since 2016. Choices, so the files match the Yahoo ones:
#   adjustment=split  Yahoo's Close with auto_adjust=False is split-adjusted but not dividend-adjusted.
#   feed=sip          all US exchanges. The free plan serves SIP history older than 15 minutes; the request
#                     ends yesterday. IEX is NOT used as a fallback: its volume is a few percent of all
#                     trading, so whale_picks' $20M daily-dollar-volume filter would wrongly drop the stock.
#   asof=<date>       the symbol's last filing date in the SEC data: Alpaca maps the symbol to the company that
#                     had it that day (later renames included), so a reused ticker gets the right company and a
#                     delisted one still resolves. Symbols sharing a date go in one request (up to 50).
# Missing keys or any error mean Yahoo only, as before, with a warning; the job never fails over Alpaca.
ALPACA_BARS = "https://data.alpaca.markets/v2/stocks/bars"
ALPACA_MIN_GAP_S = 60 / 180     # free plan allows 200 requests a minute; stay under it
ALPACA_BUDGET_S = 45 * 60       # stop filling after this long (the job's limit is 5 hours)
ALPACA_BATCH = 50
ALPACA_MAX_ERRORS = 10          # give up after this many failed requests in one run
SOURCES_FILE = "price_sources.csv"   # symbol,source (yahoo or alpaca); outside prices/ so the panel never reads it


def _alpaca_headers() -> dict | None:
    from arena.data import _alpaca_headers as hdr   # the same key handling as live quotes and the nightly
    return hdr()


def plausible_bars(d: pd.DataFrame) -> pd.DataFrame:
    """Drop bars that can't be real daily prices: missing or non-positive open/high/low/close, high below low,
    a close outside the day's range, a price above INSIDER_MAX_PRICE (the purchase filter's per-share bound) or
    negative volume. Same duplicate-day rule as the panel: the last copy wins."""
    from arena.strategies import INSIDER_MAX_PRICE
    px = d[["Open", "High", "Low", "Close"]].apply(pd.to_numeric, errors="coerce")
    v = pd.to_numeric(d["Volume"], errors="coerce").fillna(0)
    ok = (px > 0).all(axis=1) & (px["High"] >= px["Low"]) & (px["Close"] <= px["High"] * 1.0001) \
        & (px["Close"] >= px["Low"] * 0.9999) & (px.max(axis=1) <= INSIDER_MAX_PRICE) & (v >= 0)
    out = px[ok].assign(Volume=v[ok].round().astype("int64"))
    return out[~out.index.duplicated(keep="last")].sort_index()


GAP_DAYS = 30   # a gap longer than this in a stock's daily bars means the ticker changed hands


def one_company(d: pd.DataFrame, asof: str | None) -> pd.DataFrame:
    """Alpaca can return one ticker's bars for two different companies that used it years apart (SDC ended at
    $0.075 in Oct 2023 and the ticker restarted at $24.93 in Nov 2026; backlog, Dec 23). Cut the bars at every gap
    longer than GAP_DAYS and keep the stretch that holds `asof` (the symbol's last filing date), or the last
    stretch that started before it. With no asof, or no gap, the bars are unchanged."""
    if d is None or len(d) < 2 or not asof:
        return d
    starts = [0] + [i for i in range(1, len(d)) if (d.index[i] - d.index[i - 1]).days > GAP_DAYS]
    if len(starts) == 1:
        return d
    when = pd.Timestamp(asof)
    pieces = [d.iloc[a:b] for a, b in zip(starts, starts[1:] + [len(d)])]
    hold = [x for x in pieces if x.index[0] <= when <= x.index[-1] + pd.Timedelta(days=GAP_DAYS)]
    before = [x for x in pieces if x.index[0] <= when]
    return (hold or before or pieces[:1])[-1]


def _bars_frame(bars: list[dict]) -> pd.DataFrame | None:
    from arena import calendar as cal
    recs = []
    for b in bars:
        try:
            day = pd.Timestamp(b["t"]).tz_convert(cal.ET).date()
            recs.append((pd.Timestamp(day), b["o"], b["h"], b["l"], b["c"], b.get("v") or 0))
        except (KeyError, TypeError, ValueError):
            continue
    if not recs:
        return None
    d = pd.DataFrame([r[1:] for r in recs], index=pd.DatetimeIndex([r[0] for r in recs], name="Date"),
                     columns=["Open", "High", "Low", "Close", "Volume"])
    d = plausible_bars(d[d.index >= pd.Timestamp(f"{FIRST_YEAR + 1}-01-01")])
    return d if len(d) > 20 else None


def alpaca_prices(tickers: list[str], dest: Path, asof: dict | None = None, *, clock=time.monotonic,
                  sleep=time.sleep, budget_s: float = ALPACA_BUDGET_S) -> tuple[list[str], str]:
    """Daily bars from Alpaca for stocks Yahoo couldn't price, written like the Yahoo files.
    Returns (symbols priced, a one-line status for SUMMARY.md). Never raises."""
    hdr = _alpaca_headers()
    if not hdr:
        return [], "not used (no ALPACA_API_KEY / ALPACA_SECRET_KEY)"
    if not tickers:
        return [], "nothing to fill"
    dest.mkdir(parents=True, exist_ok=True)
    asof = asof or {}
    groups: dict[str, list[str]] = {}
    for t in sorted(set(tickers)):
        groups.setdefault(str(asof.get(t) or ""), []).append(t)
    end = (date.today() - timedelta(days=1)).isoformat()
    got: list[str] = []
    state = {"last": None, "requests": 0, "errors": 0}
    start = clock()

    class Stop(Exception):
        pass

    def get(params: dict):
        for _ in range(4):
            if clock() - start > budget_s:
                raise Stop(f"time budget ({budget_s / 60:.0f} min) reached")
            if state["last"] is not None:
                wait = state["last"] + ALPACA_MIN_GAP_S - clock()
                if wait > 0:
                    sleep(wait)
            state["last"] = clock()
            state["requests"] += 1
            r = safe_get(ALPACA_BARS, headers=hdr, params=params, timeout=60)
            if r.status_code != 429:
                return r
            try:
                pause = float((getattr(r, "headers", None) or {}).get("Retry-After") or 15)
            except (TypeError, ValueError):
                pause = 15.0
            sleep(min(60.0, max(1.0, pause)))
        return r

    def fetch(chunk: list[str], key: str) -> None:
        # Alpaca writes share classes with a dot (BRK.B); the SEC data and the price files use a dash.
        q = {t.replace("-", "."): t for t in chunk}
        rows: dict[str, list] = {}
        token = None
        while True:
            params = {"symbols": ",".join(q), "timeframe": "1Day", "start": f"{FIRST_YEAR + 1}-01-01",
                      "end": end, "adjustment": "split", "feed": "sip", "limit": 10000,
                      **({"asof": key} if key else {}), **({"page_token": token} if token else {})}
            r = get(params)
            if r.status_code in (401, 403):
                raise Stop(f"stopped: HTTP {r.status_code} (keys refused or SIP history not allowed; IEX-only "
                           "volume would wrongly fail the $20M trading filter, so it is not used)")
            if r.status_code == 400 and len(chunk) > 1:
                for t in chunk:     # one symbol Alpaca can't read spoils the batch: ask one at a time
                    fetch([t], key)
                return
            if r.status_code in (400, 404, 422):   # a symbol Alpaca doesn't know: no prices, not an outage
                return
            if r.status_code != 200:
                state["errors"] += 1
                print(f"::warning::Alpaca bars: HTTP {r.status_code} for {len(chunk)} symbol(s)")
                if state["errors"] >= ALPACA_MAX_ERRORS:
                    raise Stop(f"stopped after {state['errors']} failed requests")
                return
            js = r.json()
            for sym, bars in (js.get("bars") or {}).items():
                if sym in q:
                    rows.setdefault(q[sym], []).extend(bars or [])
            token = js.get("next_page_token")
            if not token:
                break
        for t, bars in rows.items():
            d = _bars_frame(bars)
            if d is not None:
                d = one_company(d, key)
            if d is not None and len(d) > 20:
                d.round(4).to_csv(dest / f"{t}.csv")
                got.append(t)

    status = "sip feed, split-adjusted"
    try:
        for key in sorted(groups):
            syms = groups[key]
            for i in range(0, len(syms), ALPACA_BATCH):
                fetch(syms[i:i + ALPACA_BATCH], key)
    except Stop as e:
        status = str(e)
        print(f"::warning::Alpaca price fill {status}; the rest stay Yahoo-only")
    except Exception as e:   # never fail the job over the fallback
        status = f"stopped early ({type(e).__name__})"
        print(f"::warning::Alpaca price fill {status}; the rest stay Yahoo-only")
    return sorted(set(got)), f"{status}; {state['requests']} requests"


def build_prices(tickers: list[str], dest: Path, asof: dict | None = None) -> tuple[dict[str, str], str]:
    """Yahoo first, then Alpaca for what Yahoo missed. Returns ({symbol: "yahoo" | "alpaca" | "none"},
    Alpaca status line)."""
    src = {t: "none" for t in tickers}
    yahoo = prices(tickers, dest) if tickers else []
    src.update({t: "yahoo" for t in yahoo})
    miss = [t for t in tickers if src[t] == "none"]
    alp, status = alpaca_prices(miss, dest, asof)
    src.update({t: "alpaca" for t in alp if t in src})
    return src, status


def source_counts(src: dict[str, str]) -> str:
    n = pd.Series(list(src.values()), dtype=str).value_counts()
    return ", ".join(f"{label} {int(n.get(k, 0)):,}" for k, label in (("yahoo", "Yahoo"), ("alpaca", "Alpaca"), ("none", "none")))


def save_sources(src: dict[str, str], path: Path, old: Path | None = None) -> None:
    """symbol,source for every priced stock (stocks with no source are left out). Keeps `old` rows for
    stocks not in `src` (the daily feed adds a few new stocks to the full rebuild's list)."""
    rows = {}
    if old is not None and old.exists():
        try:
            o = pd.read_csv(old, dtype=str)
            rows.update(dict(zip(o["symbol"], o["source"])))
        except (OSError, ValueError, KeyError, pd.errors.EmptyDataError):
            pass
    rows.update({k: v for k, v in src.items() if v != "none"})
    pd.DataFrame(sorted(rows.items()), columns=["symbol", "source"]).to_csv(path, index=False)


def last_filed(p: pd.DataFrame) -> dict[str, str]:
    """Each ticker's latest filing date (the date Alpaca resolves the symbol on)."""
    if not len(p):
        return {}
    return p.assign(filed=pd.to_datetime(p["filed"]).dt.strftime("%Y-%m-%d")).groupby("ticker")["filed"].max().to_dict()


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


def recent(s: requests.Session, days: int, have: frozenset[str] = frozenset(), today: date | None = None) -> pd.DataFrame:
    """Purchases filed in the last `days` days (oldest first). Days listed in `have` (ISO dates) are already in
    the feed: their index is still read (one request) so a filing listed on two days is fetched once, on the
    same day a full re-fetch would use, but their filings are not downloaded again (P5, Dec 24)."""
    today = today or date.today()
    rows, seen = [], set()
    for k in range(days, -1, -1):
        d = today - timedelta(days=k)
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
        if d.isoformat() in have:
            print(f"{d}: {len(paths)} Form 4 filings, already in the feed (not downloaded again)", flush=True)
            continue
        failed = 0
        for path in paths:
            f = safe_get(ARCHIVE.format(path=path), session=s, timeout=60)
            time.sleep(0.12)   # SEC asks for at most 10 requests a second
            if f.status_code == 200:
                row = parse_form4(f.text, d.isoformat())
                if row:
                    rows.append(row)
            else:
                failed += 1
        print(f"{d}: {len(paths)} Form 4 filings, {len(rows)} purchases so far"
              + (f" ({failed} could not be downloaded; the weekly refresh tries again)" if failed else ""), flush=True)
    return pd.DataFrame(rows, columns=COLUMNS)


# P5 (Dec 24): the nightly used to download every Form 4 of the last 4 days again each night (about 1,300 filings a
# day, about 470 s). Now a night fetches only the days not in the feed yet. Which days are in it comes from the feed
# itself (a day with at least one purchase row), so no extra file has to travel with the release. Two safety nets:
# yesterday and today (UTC) are always fetched again (a daily index read while the day was still being filed), and
# the Saturday (UTC) nightly, the one after Friday's close, re-fetches the whole window, which catches filings that
# failed to download, a parser fix, or a filing SEC served differently later. A re-fetch still replaces a filing's
# old copy (merge_recent). `--full` forces the whole window on any day.
REFRESH_WEEKDAY = 5     # Saturday, UTC
ALWAYS_REFETCH_DAYS = 1  # yesterday and today


def fetched_days(old: pd.DataFrame | None, today: date, days: int, full: bool = False) -> frozenset[str]:
    """Days (ISO) of this run's window that the feed already holds, so they need not be downloaded again."""
    if full or today.weekday() == REFRESH_WEEKDAY or old is None or not len(old):
        return frozenset()
    filed = pd.to_datetime(old["filed"], errors="coerce").dropna().dt.date
    first, cutoff = today - timedelta(days=days), today - timedelta(days=ALWAYS_REFETCH_DAYS)
    return frozenset(d.isoformat() for d in set(filed) if first <= d < cutoff)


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


def main_recent(days: int, full: bool = False, today: date | None = None) -> None:
    """Append the last `days` days of purchases to out/recent.csv.gz (keeping earlier rows from data/insiders).
    Only days not in the feed yet are downloaded, except on the weekly refresh or with full=True (fetched_days)."""
    OUT.mkdir(exist_ok=True)
    today = today or date.today()
    s = session()
    old_f = ROOT / "data" / "insiders" / "recent.csv.gz"
    old = (pd.read_csv(old_f, dtype={"ticker": str, "owner": str, "title": str, "issuer_cik": str})
           if old_f.exists() else None)
    have = fetched_days(old, today, days, full)
    mode = "forced full" if full else "Saturday full" if today.weekday() == REFRESH_WEEKDAY else "incremental"
    print(f"recent filings ({mode}): {len(have)} day(s) of the window already in the feed", flush=True)
    new = recent(s, days, have, today)
    allr = merge_recent(new.iloc[0:0] if old is None else old, new)
    allr = drop_implausible(allr, "recent").sort_values(["filed", "ticker"])
    allr.to_csv(OUT / "recent.csv.gz", index=False)
    print(f"recent purchases: {len(allr):,} rows, {allr['filed'].min()} to {allr['filed'].max()}"
          f" ({DROPPED['recent']} implausible rows left out)")
    # New whale stocks need price history too, or the bot can't size or buy them.
    prices_dir = ROOT / "data" / "insiders" / "prices"
    if prices_dir.exists():
        need = [t for t in whales(allr) if not (prices_dir / f"{t}.csv").exists()]
        src, status = build_prices(need, prices_dir, last_filed(allr)) if need else ({}, "nothing to fill")
        got = [t for t, v in src.items() if v != "none"]
        if got:
            sources = OUT / SOURCES_FILE
            save_sources(src, sources, old=ROOT / "data" / "insiders" / SOURCES_FILE)
            with tarfile.open(OUT / "prices.tar.gz", "w:gz") as tar:
                tar.add(prices_dir, arcname="prices")
                tar.add(sources, arcname=SOURCES_FILE)
        print(f"new whale stocks: {len(need)}, prices fetched: {len(got)} ({source_counts(src)}; Alpaca: {status})")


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
    src, alpaca_status = build_prices(w, OUT / "prices", last_filed(with_recent(p)))
    (OUT / "prices").mkdir(parents=True, exist_ok=True)
    got = [t for t, v in src.items() if v != "none"]
    save_sources(src, OUT / SOURCES_FILE)
    with tarfile.open(OUT / "prices.tar.gz", "w:gz") as tar:
        tar.add(OUT / "prices", arcname="prices")
        tar.add(OUT / SOURCES_FILE, arcname=SOURCES_FILE)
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
        f"prices: {source_counts(src)} (Alpaca: {alpaca_status}; per stock in {SOURCES_FILE})\n\n"
        f"Built {today.isoformat()} by scripts/fetch_insiders.py\n")
    print((OUT / "SUMMARY.md").read_text())


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--recent":
        main_recent(int(sys.argv[2]), full="--full" in sys.argv[3:])
    else:
        main()
