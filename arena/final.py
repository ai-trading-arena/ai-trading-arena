"""Official final results: every account valued at the official closing prices of the season's last trading day.

The live tick still writes a provisional final result (marked "source": "live") on its first update after the final
bell, but that update runs on after-hours quotes, and if no update lands in the window there is no final at all
(architecture review, Dec 22). The nightly job runs this after the close, once data/history has the day's closes:

  - stock, fund, crypto and option accounts are valued at that day's official daily closes from data/history (the
    same prices the backtest uses; options repriced with the same model), with the after-tax value worked out
    exactly as the live tick does (`after_tax_value`). The result is marked "source": "official_close".
  - crypto trades every day, so a crypto holding uses its own daily close for the season's last calendar day whose
    bar finished by the end (Sunday Jan 3 for the practice runs), when data/history has it; otherwise the last
    trading day's close as above. The point then carries "crypto_close_date", and "crypto_close_dates" says which
    day priced each coin (a coin missing that day's row keeps the last trading day's close).
  - Season 1 rules with the rival arenas (v5, Dec 28): a held option is valued at its real bid on the last trading
    day (the ask for a sold leg), from the live quotes the ticks record (`option_last_real`), or at its intrinsic
    value at the official close when it had no quote that day; never the model. A crypto holding is valued at the
    quote the first update after the final bell recorded (`close_quotes`, about 4:00 PM ET for Season 1) when that
    update ran within CLOSE_QUOTE_WINDOW of the end; otherwise at the daily close as above. The point says which
    ("option_marks", "crypto_quote_t").
  - prediction-market accounts keep the final their own settlement logic wrote; one with no final yet gets one from
    its last update ("source": "last_update").

Works from the saved accounts in the store, so private leagues are covered without their roster secret.
Idempotent: an official final is never rewritten.

    python -m arena.final [season_id ...]
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timedelta, timezone

from . import calendar as cal
from . import season as seasons, store
from .backtest import after_tax_value
from .broker import Account

OFFICIAL = "official_close"
CLOSE_QUOTE_WINDOW = timedelta(minutes=30)


def last_trading_day(end: datetime) -> date:
    """The last trading day whose closing bell rang on or before the season's end."""
    end = end.astimezone(cal.ET)
    d = end.date()
    if not (cal.is_trading_day(d) and end.time() >= cal.close_time(d)):
        d -= timedelta(days=1)
        while not cal.is_trading_day(d):
            d -= timedelta(days=1)
    return d


def crypto_day(end: datetime) -> date:
    """The last calendar day whose daily crypto bar (midnight to midnight UTC) had finished by the season's end,
    and never before the last trading day (the end of a weekday season falls before that day's crypto bar closes,
    and then the stock-day close stays, as before)."""
    d = end.astimezone(timezone.utc).date() - timedelta(days=1)   # the bar for day d closes at d+1 00:00 UTC
    return max(d, last_trading_day(end))


def _crypto_closes(syms, day: date) -> dict:
    """Each crypto symbol's own daily close on `day` from data/history (weekends and holidays included), for the
    symbols that have a positive close that day."""
    import pandas as pd
    from . import config
    out = {}
    for s in sorted(syms):
        f = config.HISTORY_DIR / f"{s}.csv"
        if not f.exists():
            continue
        c = pd.read_csv(f, index_col=0)["Close"]
        v = c.get(day.isoformat())
        if v is not None and v == v and math.isfinite(v) and v > 0:
            out[s] = float(v)
    return out


def _closes(day: date) -> tuple[dict, dict] | None:
    """(closes, 20-day volatility) for `day` from data/history, or None while that day's closes aren't there yet."""
    from .data import load_panel
    panel = load_panel(insiders=True)
    ts = [t for t in panel.dates if t.date() == day]
    if not ts:
        return None
    row = panel.close.loc[ts[0]]
    vol = panel.vol().loc[ts[0]]
    ok = lambda v: v == v and math.isfinite(v) and v > 0
    return ({k: float(v) for k, v in row.items() if ok(v)}, {k: float(v) for k, v in vol.items() if ok(v)})


def close_quotes(st: dict, end: datetime | None) -> tuple[dict, str | None]:
    """The crypto quotes the first update after the final bell recorded, if it ran within CLOSE_QUOTE_WINDOW of the
    end: ({symbol: price}, its time), else ({}, None)."""
    cq = st.get("close_quotes")
    if not end or not isinstance(cq, dict) or not isinstance(cq.get("px"), dict):
        return {}, None
    try:
        at = datetime.fromisoformat(cq["t"])
    except (KeyError, TypeError, ValueError):
        return {}, None
    if not (end <= at <= end + CLOSE_QUOTE_WINDOW):
        return {}, None
    px = {k: float(v) for k, v in cq["px"].items() if isinstance(v, (int, float)) and math.isfinite(v) and v > 0}
    return px, cq["t"]


def option_marks(acct: Account, keys, closes: dict, day: date) -> tuple[dict, dict]:
    """v5 option values: the real bid on `day` for a bought contract (the ask for a sold leg), else intrinsic value at
    the official close of its underlying. Returns ({symbol: price}, {symbol: "bid" | "ask" | "intrinsic"})."""
    from . import options as opt
    pos, last = acct.positions(), acct.s.get("option_last_real") or {}
    px, how = {}, {}
    for k in sorted(keys):
        lr, side = last.get(k) or {}, "bid" if pos.get(k, 0) > 0 else "ask"
        v = lr.get(side)
        if lr.get("day") == day.isoformat() and isinstance(v, (int, float)) and math.isfinite(v) and v > 0:
            px[k], how[k] = float(v), side
        else:
            px[k], how[k] = opt._intrinsic(k, closes), "intrinsic"
    return px, how


def _official(st: dict, day: date, closes: dict, vol20: dict, cday: date | None = None,
              end: datetime | None = None) -> tuple[dict, dict]:
    """The account's state with last prices at the day's closes (crypto at the closing update's quote, else at its own
    close on `cday` where data/history has it; options at their real bid or intrinsic value), and its official final
    point."""
    from . import config, options as opt
    acct = Account(state=json.loads(json.dumps(st)))
    held = acct.positions()
    px = {k: closes[k] for k in held if not opt.is_option(k) and k in closes}
    crypto, held_crypto = {}, [k for k in held if not opt.is_option(k) and config.sym_info(k)["class"] == "crypto"]
    quoted, quote_t = close_quotes(st, end)
    quoted = {k: v for k, v in quoted.items() if k in held_crypto}
    if cday and cday != day:
        crypto = _crypto_closes([k for k in held_crypto if k not in quoted], cday)
        px.update(crypto)
    px.update(quoted)
    keys = [k for k in held if opt.is_option(k)]
    how = {}
    if keys:
        marks, how = option_marks(acct, keys, closes, day)
        px.update(marks)
    # Prices only: no interest accrual or stop bookkeeping (the season is over; the last live update did those).
    acct.s["last_prices"].update(px)
    at, tax = after_tax_value(acct)
    close_t = datetime.combine(day, cal.close_time(day), cal.ET).isoformat(timespec="seconds")
    point = {"t": close_t, "equity": round(acct.equity(), 2), "after_tax": round(at, 2), "cash": round(acct.cash, 2),
             "tax": tax["total"], "source": OFFICIAL, "close_date": day.isoformat(),
             "priced": len(px), "unpriced": sorted(k for k in held if k not in px)}
    if not point["unpriced"]:
        del point["unpriced"]
    if how:
        point["option_marks"] = how
    if quoted:
        point["crypto_quote_t"] = quote_t
        point["crypto_quoted"] = sorted(quoted)
    if crypto:
        point["crypto_close_date"] = cday.isoformat()
        # Per symbol: a coin missing its last-day row keeps the last trading day's close (review, Dec 22).
        point["crypto_close_dates"] = {k: (cday if k in crypto else day).isoformat() for k in held_crypto if k in px}
    acct.s["final"] = point
    return acct.to_dict(), point


def _competitor_ids(season_id: str) -> list[str]:
    d = store.season_dir(season_id) / "state"
    return sorted(p.stem for p in d.glob("*.json")) if d.exists() else []


def finalize(season_id: str, when: datetime | None = None) -> dict:
    """Write official final results for one season whose end has passed. Returns {competitor: what happened}."""
    s = seasons.load(season_id)
    when = (when or datetime.now(cal.ET)).astimezone(cal.ET)
    if when <= s["end_dt"]:
        return {}
    day = last_trading_day(s["end_dt"])
    out: dict = {}
    px = None
    for cid in _competitor_ids(season_id):
        st = store.load_state(season_id, cid)
        if not st:
            continue
        old = st.get("final") or {}
        if old.get("source") == OFFICIAL:
            out[cid] = "already official"
            continue
        if st.get("kind") == "event":
            if old:
                out[cid] = "prediction final kept"
                continue
            from .predict import EventAccount
            acct = EventAccount(state=st)
            at, tax = acct.after_tax()
            st["final"] = {"t": when.isoformat(timespec="seconds"), "equity": round(acct.equity(), 2),
                           "after_tax": round(at, 2), "cash": round(acct.cash, 2), "tax": tax["total"],
                           "source": "last_update"}
            store.save_state(season_id, cid, st)
            out[cid] = "prediction final from last update"
            continue
        if px is None:
            px = _closes(day)
            if px is None:
                return {"_waiting": f"no closes for {day} in data/history yet"}
        new, point = _official(st, day, *px, crypto_day(s["end_dt"]), s["end_dt"])
        store.save_state(season_id, cid, new)
        out[cid] = {"after_tax": point["after_tax"], "was": old.get("after_tax")}
    return out


def finalize_all(when: datetime | None = None, ids: list[str] | None = None) -> dict:
    return {s["id"]: finalize(s["id"], when) for s in seasons.all_seasons() if not ids or s["id"] in ids}


if __name__ == "__main__":
    res = finalize_all(ids=sys.argv[1:] or None)
    # Action logs are public: private leagues show counts only.
    public = {s["id"] for s in seasons.all_seasons() if seasons.is_public(s)}
    print(json.dumps({sid: (r if sid in public else {"competitors": len(r)}) for sid, r in res.items() if r}, indent=1))
