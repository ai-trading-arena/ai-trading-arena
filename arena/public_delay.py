"""Rivalry rule for the public site (owner, Dec 29): our cup bots' holdings and trades are shown a trading day late.

Rival arenas read our public site, which updates every 15 minutes, so they could mirror a bot's trades the same
day. The cup rules only ask for each bot's id, name, bucket, daily closing curve and final after-tax value, so with
`public_delay` set in config/rivals.json the site shows, for the bots it names:

- holdings as of the close of the trading day `days` trading days before today (New York time), priced at that
  day's closes, with that day's cash;
- trades, realized gains, holdings history, the options bet, the stress test and the Insights box only up to that
  close (Claude's Pick: only the plans it had traded by then).

Values, returns, the value chart, the daily closes, cup data and the rivals panel stay live. House bots, League
players and the S&P 500 are never delayed. The delayed account is rebuilt from the live one by undoing every trade
after the cutoff (quantities and cost exactly; a sold lot comes back as one lot at its cost), so it needs no extra
saved state and any copy of the data branch builds the same site.

    "public_delay": {"bots": "cup", "days": 1}

"bots": "cup" (every bot in "buckets") or a list of bot ids; "days": 1 to 5 trading days. Missing, "days": 0 or
no bots: off (the site shows everything live, as before)."""
from __future__ import annotations

import copy
from datetime import date, datetime, timedelta

from . import calendar as cal
from . import config

MAX_DAYS = 5
EPS = 1e-6


def settings(cfg: dict | None = None) -> dict | None:
    """{"bots": frozenset of ids, "days": n} from config/rivals.json, or None when the rule is off."""
    cfg = config.doc("rivals.json") if cfg is None else cfg
    pd = cfg.get("public_delay") if isinstance(cfg, dict) else None
    if not isinstance(pd, dict):
        return None
    days = pd.get("days", 1)
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= MAX_DAYS:
        return None
    raw = pd.get("bots", "cup")
    if raw == "cup":
        bots = {str(k) for k in (cfg.get("buckets") or {}) if isinstance(cfg.get("buckets"), dict)}
    elif isinstance(raw, list):
        bots = {str(x) for x in raw if isinstance(x, str)}
    else:
        bots = set()
    return {"bots": frozenset(bots), "days": days} if bots else None


def applies(rule: dict | None, cid: str, comp: dict) -> bool:
    """A Claude-owned bot the rule names (never a League player or the benchmark)."""
    return bool(rule) and cid in rule["bots"] and comp.get("owner") != "family" and not comp.get("benchmark")


def cutoff(days: int, now: datetime | None = None) -> str:
    """The New York trading day `days` trading days before today: the site shows holdings at its close."""
    d = (now.astimezone(cal.ET) if now else datetime.now(cal.ET)).date()
    n = 0
    while n < days:
        d -= timedelta(days=1)
        if cal.is_trading_day(d):
            n += 1
    return d.isoformat()


def et_day(t) -> str:
    """The New York date of a ledger time ("2026-12-29T10:01:00-05:00"); a bare date is taken as it is."""
    s = str(t)
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return s[:10]
    if dt.tzinfo is None:
        return dt.date().isoformat()
    return dt.astimezone(cal.ET).date().isoformat()


def until(rows: list, cut: str, key: str = "time") -> list:
    """The rows on or before the cutoff day (trades by "time", realized gains by "date", holdings by "d")."""
    return [r for r in rows if isinstance(r, dict) and et_day(r.get(key, "")) <= cut]


def equity_until(equity: list, cut: str) -> list:
    return [p for p in equity if et_day(p.get("t", "")) <= cut]


def pick_until(pk: dict, cut: str) -> dict | None:
    """Claude's Pick as the public may see it: the newest plan made before the cutoff day (a plan made on a night
    is traded the next trading day), with only older plans in its history. None when there is none yet."""
    plans = [e for e in [pk, *(pk.get("history") or [])] if isinstance(e, dict) and isinstance(e.get("as_of"), str)
             and isinstance(e.get("targets"), dict) and e["as_of"] < cut]
    if not plans:
        return None
    best = max(plans, key=lambda e: e["as_of"])
    hist = [h for h in (pk.get("history") or []) if isinstance(h, dict) and str(h.get("as_of", "")) < best["as_of"]]
    return {**{k: v for k, v in pk.items() if k not in ("as_of", "targets", "reasoning", "history")},
            "as_of": best["as_of"], "targets": best["targets"], "reasoning": best.get("reasoning", ""), "history": hist}


def _close_on(sym: str, cut: str) -> float | None:
    """A symbol's last daily close on or before the cutoff day, from data/history (None without a file)."""
    f = config.HISTORY_DIR / f"{sym.replace('^', '_')}.csv"
    if not f.exists():
        return None
    try:
        import pandas as pd
        c = pd.read_csv(f, index_col=0, parse_dates=True)["Close"].dropna()
        c = c[c.index <= cut]
        if c.empty or (date.fromisoformat(cut) - c.index[-1].date()).days > 6:
            return None
        return float(c.iloc[-1])
    except (OSError, ValueError, KeyError):
        return None


def _side(t: dict) -> str:
    return str(t.get("side", "")).upper()


def stock_state(st: dict, trades: list, equity: list, holdings: list, cut: str, start_cash: float,
                prices=None) -> dict:
    """A stock-style account as it stood at the cutoff close: every trade after it undone, priced at that close."""
    prices = prices or _close_on
    out = copy.deepcopy(st)
    after = [t for t in trades if isinstance(t, dict) and et_day(t.get("time", "")) > cut]
    done = until(trades, cut)
    lots = st.get("lots") or {}
    qty = {s: sum(l["qty"] for l in ls) for s, ls in lots.items()}
    cost = {s: sum(l["qty"] * l["cost"] for l in ls) for s, ls in lots.items()}
    first = {s: min((l.get("date") or cut for l in ls), default=cut) for s, ls in lots.items()}
    for t in after:
        s, q, px, fee = t.get("sym"), float(t.get("qty", 0) or 0), float(t.get("price", 0) or 0), float(t.get("fees", 0) or 0)
        side = _side(t)
        if side == "BUY":
            qty[s] = qty.get(s, 0.0) - q
            cost[s] = cost.get(s, 0.0) - (q * px + fee)
        elif side in ("SELL", "EXPIRE"):
            qty[s] = qty.get(s, 0.0) + q
    for r in st.get("realized") or []:   # what the shares sold after the cutoff had cost
        if isinstance(r, dict) and str(r.get("date", ""))[:10] > cut and r.get("kind") is None and r.get("sym"):
            cost[r["sym"]] = cost.get(r["sym"], 0.0) + float(r.get("basis", 0) or 0)
    bought = {}
    for t in done:
        if _side(t) == "BUY":
            bought.setdefault(t.get("sym"), et_day(t["time"]))
    new_lots = {}
    for s, q in qty.items():
        if q > EPS:
            d = first.get(s) if first.get(s, "9999") <= cut else bought.get(s, cut)
            new_lots[s] = [{"qty": q, "cost": max(0.0, cost.get(s, 0.0)) / q, "date": d}]
    out["lots"] = new_lots
    out["shorts"] = {}
    lp = dict(st.get("last_prices") or {})
    for s in new_lots:
        px = prices(s, cut) if " " not in s else None
        if px is None and not lp.get(s):
            px = next((float(t["price"]) for t in reversed(done) if t.get("sym") == s and t.get("price")), None)
        if px:
            lp[s] = px
        if " " in s and (u := prices(s.split(" ")[0], cut)):   # an option's stock or fund, at the same close
            lp[s.split(" ")[0]] = u
    out["last_prices"] = lp
    pts = equity_until(equity, cut)
    out["cash"] = float(pts[-1].get("cash", start_cash)) if pts else float(start_cash)
    if not pts:   # it had not traded yet at the cutoff
        out["lots"], out["cash"] = {}, float(st.get("start_cash", start_cash))
    out["trades"] = until(st.get("trades") or [], cut)
    out["realized"] = until(st.get("realized") or [], cut, "date")
    rows = until(holdings, cut, "d")
    out["last_targets"] = dict(rows[-1].get("w") or {}) if rows else {}
    out["peaks"] = {s: v for s, v in (st.get("peaks") or {}).items() if s in new_lots}
    return out


def event_state(st: dict, trades: list, equity: list, cut: str, start_cash: float) -> dict:
    """Crystal Ball's account at the cutoff: bets placed after it removed, bets settled or sold after it reopened
    (valued at what they cost, since a prediction market has no saved daily close)."""
    out = copy.deepcopy(st)
    pos = copy.deepcopy(st.get("positions") or {})
    lp = dict(st.get("last_prices") or {})
    reopened = set()
    for t in sorted((t for t in trades if isinstance(t, dict) and et_day(t.get("time", "")) > cut),
                    key=lambda t: str(t.get("time", "")), reverse=True):
        k, q = t.get("sym"), float(t.get("qty", 0) or 0)
        px, fee = float(t.get("price", 0) or 0), float(t.get("fees", 0) or 0)
        side = str(t.get("side", "")).lower()
        if side == "buy":
            p = pos.get(k)
            if p:
                p["qty"] -= q
                p["cost"] -= q * px + fee
                if p["qty"] <= EPS:
                    pos.pop(k)
                    lp.pop(k, None)
        elif side in ("settle", "sell"):
            basis = q * px - fee - float(t.get("gain", 0) or 0)
            p = pos.setdefault(k, {"qty": 0, "cost": 0.0, "title": t.get("title") or k,
                                   "side": k.rsplit(":", 1)[1] if ":" in str(k) else "yes", "close_time": None})
            p["qty"] += int(q) if q == int(q) else q
            p["cost"] += max(0.0, basis)
            reopened.add(k)
    for k in reopened & set(pos):   # its price now is the result; at the cutoff it was still open, so show its cost
        lp[k] = pos[k]["cost"] / pos[k]["qty"] if pos[k]["qty"] else 0.0
    out["positions"] = pos
    out["last_prices"] = lp
    pts = equity_until(equity, cut)
    out["cash"] = float(pts[-1].get("cash", start_cash)) if pts else float(st.get("start_cash", start_cash))
    if not pts:
        out["positions"] = {}
    out["trades"] = until(st.get("trades") or [], cut)
    out["realized"] = until(st.get("realized") or [], cut, "date")
    if et_day((st.get("scan") or {}).get("time", (st.get("scan") or {}).get("date", ""))) > cut:
        out.pop("scan", None)   # today's market scan names what it is looking at now
    return out


def note(cut: str) -> dict:
    """What a delayed bot's summary carries, for the page's one-line notice."""
    d = date.fromisoformat(cut)
    return {"as_of": cut, "short": f"{d:%b} {d.day} close",
            "text": f"Holdings and trades as of the {d:%b} {d.day} close (rivalry rule). Values and returns are live."}
