"""Official final results: every account valued at the official closing prices of the season's last trading day.

The live tick still writes a provisional final result (marked "source": "live") on its first update after the final
bell, but that update runs on after-hours quotes, and if no update lands in the window there is no final at all
(architecture review, Dec 22). The nightly job runs this after the close, once data/history has the day's closes:

  - stock, fund, crypto and option accounts are valued at that day's official daily closes from data/history (the
    same prices the backtest uses; options repriced with the same model), with the after-tax value worked out
    exactly as the live tick does (`after_tax_value`). The result is marked "source": "official_close".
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
from datetime import date, datetime, timedelta

from . import calendar as cal
from . import season as seasons, store
from .backtest import after_tax_value
from .broker import Account

OFFICIAL = "official_close"


def last_trading_day(end: datetime) -> date:
    """The last trading day whose closing bell rang on or before the season's end."""
    end = end.astimezone(cal.ET)
    d = end.date()
    if not (cal.is_trading_day(d) and end.time() >= cal.close_time(d)):
        d -= timedelta(days=1)
        while not cal.is_trading_day(d):
            d -= timedelta(days=1)
    return d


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


def _official(st: dict, day: date, closes: dict, vol20: dict) -> tuple[dict, dict]:
    """The account's state with last prices at the day's closes, and its official final point."""
    from . import options as opt
    acct = Account(state=json.loads(json.dumps(st)))
    held = acct.positions()
    px = {k: closes[k] for k in held if not opt.is_option(k) and k in closes}
    keys = [k for k in held if opt.is_option(k)]
    if keys:
        px.update(opt.price_options(keys, closes, vol20, day))
    # Prices only: no interest accrual or stop bookkeeping (the season is over; the last live update did those).
    acct.s["last_prices"].update(px)
    at, tax = after_tax_value(acct)
    close_t = datetime.combine(day, cal.close_time(day), cal.ET).isoformat(timespec="seconds")
    point = {"t": close_t, "equity": round(acct.equity(), 2), "after_tax": round(at, 2), "cash": round(acct.cash, 2),
             "tax": tax["total"], "source": OFFICIAL, "close_date": day.isoformat(),
             "priced": len(px), "unpriced": sorted(k for k in held if k not in px)}
    if not point["unpriced"]:
        del point["unpriced"]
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
        new, point = _official(st, day, *px)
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
