"""Builds the small JSON files the dashboard reads.

summary.json (always < ~50 KB) loads first; per-competitor detail and the
backtest file load only when opened.
"""
from __future__ import annotations

import json
import re
from datetime import datetime

from . import config, insights, rivals, season as seasons, store, tickctx
from .backtest import after_tax_value, n_trades
from .broker import Account

REPORTS_DIR = config.ROOT / "reports"
EARNINGS_FILE = None   # data/earnings.json under config.ROOT (L12), looked up at call time
EVENTS_FILE = None   # data/events.json under config.ROOT, looked up at call time (tests point either one elsewhere)


def _load_optional(path, default, check=None):
    """A content file overlaid from main (reports/*.json, data/events.json, data/backtest/*.json; architecture
    review M2, Dec 23), parsed, or `default` when it is missing. Those files reach the tick without CI, so one that
    doesn't parse, or fails `check` (a function that raises or returns False on the wrong shape), must never stop
    the tick: it gives `default` and a warning in the run log and on the site's health line instead."""
    from pathlib import Path
    path = Path(path)
    if not path.exists():
        return default
    try:
        v = json.loads(path.read_text())
        if check is not None and check(v) is False:
            raise ValueError("unexpected shape")
        return v
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
        try:
            name = path.relative_to(config.ROOT).as_posix()
        except ValueError:
            name = path.name
        tickctx.warn(f"{name} could not be read ({type(e).__name__}), so the site skipped it this update")
        return default


def _event_list() -> list[dict]:
    """data/events.json's events with a date and a kind (anything else in the file is skipped)."""
    ev = _load_optional(EVENTS_FILE or config.ROOT / "data" / "events.json", {}, lambda v: isinstance(v, dict))
    return [e for e in ev.get("events", []) if isinstance(e, dict) and isinstance(e.get("date"), str) and isinstance(e.get("kind"), str)] \
        if isinstance(ev.get("events", []), list) else []


def _downsample(points: list[dict], recent_days: int = 5) -> list[list]:
    if not points:
        return []
    last_day = points[-1]["t"][:10]
    cutoff = datetime.fromisoformat(last_day).toordinal() - recent_days
    out, by_day = [], {}
    for p in points:
        d = p["t"][:10]
        if datetime.fromisoformat(d).toordinal() > cutoff:
            out.append(p)
        else:
            by_day[d] = p  # keep the last point of each older day
    pts = list(by_day.values()) + out
    return [[p["t"], p["equity"], p["after_tax"]] for p in pts]


def _league_rivalries() -> list:
    """League rivalries from reports/league_profiles.json (L4): [{a, b, title, text}] with player ids, strings only."""
    raw = _load_optional(REPORTS_DIR / "league_profiles.json", {}, lambda v: isinstance(v, dict)).get("rivalries")
    ok = lambda v: isinstance(v, str) and re.fullmatch(r"p\d{2}", v)   # noqa: E731
    return [{"a": r["a"], "b": r["b"], "title": str(r.get("title") or "")[:40], "text": str(r.get("text") or "")[:200]}
            for r in (raw if isinstance(raw, list) else [])[:4] if isinstance(r, dict) and ok(r.get("a")) and ok(r.get("b"))]


def _rivals_daily() -> dict | None:
    """Claude's daily note on the rivalry (backlog R1): reports/rivals_daily.json {"date": "YYYY-MM-DD", "text": "..."},
    written each evening. Strings only, capped; the Rivals panel shows it while it is at most 2 days old."""
    raw = _load_optional(REPORTS_DIR / "rivals_daily.json", {}, lambda v: isinstance(v, dict))
    if not isinstance(raw.get("text"), str) or not raw["text"].strip():
        return None
    return {"date": str(raw.get("date") or "")[:10], "text": raw["text"][:700]}


def _league_week_headlines() -> dict:
    """Claude's headline for each League season's week, written with the Saturday family summary
    (reports/league_week.json: {"<season id>": {"date": "YYYY-MM-DD", "headline": "..."}}). Strings only, capped."""
    raw = _load_optional(REPORTS_DIR / "league_week.json", {}, lambda v: isinstance(v, dict))
    out = {}
    for sid, v in raw.items():
        if isinstance(sid, str) and not sid.startswith("_") and isinstance(v, dict) and isinstance(v.get("headline"), str):
            out[sid[:40]] = {"date": str(v.get("date") or "")[:10], "headline": v["headline"][:200]}
    return out


def max_drawdown_daily(rows: list, start: float) -> float | None:
    """The rivals' cup drawdown (Dec 28): worst fall from a peak in daily 4 PM closing value before tax, the peak
    starting at the season's starting cash; the last value of each New York day counts as that day's close.
    Negative (e.g. -0.083), or None with no history."""
    from . import calendar as cal
    days = {}
    for r in rows:
        try:
            days[datetime.fromisoformat(r["t"]).astimezone(cal.ET).date()] = float(r["equity"])
        except (KeyError, TypeError, ValueError):
            continue
    if not days:
        return None
    peak, worst = float(start), 0.0
    for d in sorted(days):
        v = days[d]
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    return round(worst, 5)


def daily_closes_cup(rows: list) -> list:
    """Each bot's daily closing value, the cup's agreed public field (rules v5, Dec 28):
    [["YYYY-MM-DD", pretax, after_tax], ...], the last update of each New York day; at most 300 days."""
    from . import calendar as cal
    days = {}
    for r in rows:
        try:
            d = datetime.fromisoformat(r["t"]).astimezone(cal.ET).date().isoformat()
            days[d] = [d, round(float(r["equity"]), 2), round(float(r.get("after_tax", r["equity"])), 2)]
        except (KeyError, TypeError, ValueError):
            continue
    return [days[d] for d in sorted(days)][-300:]


def cup_bucket(cid: str) -> str | None:
    """The rivals' cup bucket of one of our bots (config/rivals.json "buckets"): moonshot, real_money or active_alpha;
    None for a bot not entered in the cup (it still races on our site)."""
    b = (config.doc("rivals.json").get("buckets") or {}).get(cid)
    return b if b in ("moonshot", "real_money", "active_alpha", "prediction") else None


def week_moves(syms: list, last_prices: dict, closes=None) -> dict:
    """Each symbol's move over about a week (backlog L2, L3, Dec 28): its latest price against its close five trading
    days back in data/history. `closes` (tests): a DataFrame of daily closes, columns by symbol."""
    if not syms:
        return {}
    if closes is None:
        from .insights import _closes
        closes = _closes(sorted(set(syms) | {"SPY"}))
    if closes is None or len(closes) < 5:
        return {}
    out = {}
    for s in syms:
        if s in closes.columns and last_prices.get(s):
            col = closes[s].dropna()
            if len(col) >= 5 and col.iloc[-5] > 0:
                out[s] = round(float(last_prices[s]) / float(col.iloc[-5]) - 1, 4)
    return out


def stop_tracker(trades: list, closes=None, limit: int = 5) -> list:
    """What each stop that fired did for a League player (backlog L10, Dec 28): the newest `limit` stop sales, each with
    the price it sold at and the price after: the buy-back price if the holding came back, else the latest close. A
    positive `saved` means selling avoided that much loss; negative means the price recovered and the stop cost money.
    Shorts work the other way round (a short's stop buys back). Prices only from the account's own trades and
    data/history closes. `closes` (tests): {symbol: latest close}."""
    stops = [t for t in trades if "stop" in str(t.get("reason") or "") and t.get("price") and t.get("qty")]
    if not stops:
        return []
    stops = stops[-limit:]
    if closes is None:
        from .insights import _closes
        df = _closes(sorted({t["sym"] for t in stops} | {"SPY"}))
        closes = {} if df is None else {s: float(df[s].dropna().iloc[-1]) for s in df.columns if df[s].notna().any()}
    out = []
    side = lambda x: str(x.get("side") or "").upper()   # noqa: E731  ledger sides: BUY, SELL, SHORT, COVER
    for t in stops:
        sold_short_back = side(t) == "COVER"   # a short's stop buys it back; it comes back as a new SHORT
        again = ("SHORT",) if sold_short_back else ("BUY",)
        after = next((x for x in trades if x.get("sym") == t["sym"] and x.get("time", "") > t["time"] and side(x) in again), None)
        later, how = (float(after["price"]), "bought back") if after else (closes.get(t["sym"]), "now")
        if not later:
            continue
        q, p = abs(float(t["qty"])), float(t["price"])
        saved = q * (later - p) if sold_short_back else q * (p - later)
        out.append({"sym": t["sym"], "day": str(t["time"])[:10], "price": round(p, 4), "later": round(later, 4),
                    "how": how, "saved": round(saved, 2), "short": sold_short_back})
    return out


def _league_profile(cid: str) -> dict | None:
    """A League player's profile from reports/league_profiles.json (owner, Dec 26): the style line, the intro message
    from the family chat (a list of lines, "" between paragraphs) and Claude's latest note. Only those fields, only
    strings, so a bad edit to the content file can't put anything else on the page."""
    raw = (_load_optional(REPORTS_DIR / "league_profiles.json", {},
                          lambda v: isinstance(v, dict) and isinstance(v.get("players", {}), dict)).get("players") or {}).get(cid)
    if not isinstance(raw, dict):
        return None
    s = lambda v, n: v[:n] if isinstance(v, str) else None   # noqa: E731
    intro = raw.get("intro")
    intro = [x[:400] for x in intro if isinstance(x, str)][:40] if isinstance(intro, list) else None
    lt = raw.get("latest") if isinstance(raw.get("latest"), dict) else {}
    latest = {"date": s(lt.get("date"), 10), "text": s(lt.get("text"), 600)} if s(lt.get("text"), 600) else None
    # Card fields from the intro (L0, Dec 28): emblem, tagline, the player's own names for holdings, their rule, sign-off.
    lab = raw.get("labels") if isinstance(raw.get("labels"), dict) else {}
    labels = {k[:12]: v[:120] for k, v in list(lab.items())[:40] if isinstance(k, str) and isinstance(v, str)}
    rl = raw.get("rule") if isinstance(raw.get("rule"), dict) else {}
    rule = {"name": s(rl.get("name"), 40), "text": s(rl.get("text"), 240)} if s(rl.get("text"), 240) else None
    out = {"style": s(raw.get("style"), 160), "intro": intro or None, "latest": latest,
           "emblem": s(raw.get("emblem"), 16), "tagline": s(raw.get("tagline"), 200), "labels": labels or None,
           "rule": rule, "signoff": s(raw.get("signoff"), 80)}
    return out if any(out.values()) else None


def _house_plan(comp: dict, season: dict | None = None) -> dict | None:
    """A house bot that trades a fixed mix (Distortion, Jan 1), or a League player before its first trade (Tech Check,
    Jan 1): the mix it will buy, biggest first, for its card. A League recipe staged for the season's first day counts.
    None for every other bot."""
    if comp.get("owner") == "family":
        nxt = comp.get("next") if isinstance(comp.get("next"), dict) else {}
        first = str((season or {}).get("start") or "")[:10]
        p = nxt.get("params") if nxt.get("params") and str(nxt.get("effective", "9999")) <= first else comp.get("params")
    else:
        p = config.strategies().get(comp["strategy"]) if comp.get("owner") == "claude" else None
    if not (isinstance(p, dict) and p.get("type") == "recipe" and isinstance(p.get("holdings"), dict)):
        return None
    legs = [(k, float(w)) for k, w in p["holdings"].items() if isinstance(w, (int, float)) and w > 0]
    return dict(sorted(legs, key=lambda kv: -kv[1])) or None


def _competitor(season: dict, cid: str, comp: dict) -> tuple[dict, dict]:
    st = store.load_state(season["id"], cid)
    if comp.get("owner") == "family" and comp.get("params"):
        from .strategies import describe_recipe
        try:
            recipe = describe_recipe(comp["params"])
        except (KeyError, TypeError):
            recipe = None
    else:
        recipe = None
    ideas = profile = None
    if comp.get("owner") == "family":
        ideas = (_load_optional(REPORTS_DIR / "league_ideas.json", {},
                                 lambda v: isinstance(v, dict) and isinstance(v.get("players", {}), dict)).get("players") or {}).get(cid)
        profile = _league_profile(cid)
    base = {"id": cid, "name": comp["name"], "goal": comp.get("goal"), "owner": comp.get("owner"), "recipe": recipe, "ideas": ideas,
            "profile": profile, "bucket": cup_bucket(cid) if season.get("mode") in ("official", "rehearsal") else None,
            "color_slot": comp.get("color_slot"), "benchmark": bool(comp.get("benchmark")),
            "strategy": comp["strategy"], "detail": f"{season['id']}/{cid}.json"}
    # A League player whose account exists but hasn't traded yet (Jan 1: Tech Check joined after practice's last
    # trading day) isn't in the race: it would rank 3rd at 0.00% and win "closest to the S&P 500" at $0 apart.
    idle = comp.get("owner") == "family" and st and st.get("kind") != "event" and not st.get("trades") \
        and not any(st.get("lots", {}).values()) and not any((st.get("shorts") or {}).values())
    if not st or idle:
        start = season["starting_cash"]
        plan = _house_plan(comp, season)
        return {**base, "equity": start, "after_tax": start, "return_pct": 0.0, "started": False,
                **({"plan": plan} if plan else {})}, {}
    if comp.get("owner") == "family":
        base["stops"] = stop_tracker(st.get("trades") or [])
        plan = _house_plan(comp, season)   # its card lists this, with the player's own labels, while it holds nothing
        if plan:
            base["plan"] = plan
        base["change"] = recipe_change(season, cid)
    if st.get("kind") == "event":
        return _event_competitor(season, cid, base, st)
    acct = Account(state=st)
    at, tax = after_tax_value(acct)
    eq = acct.equity()
    start = st.get("start_cash", season["starting_cash"])
    mv = acct.market_value()
    positions = []
    for sym, q in acct.positions().items():
        if q < 0:   # a League short (Dec 24): owes shares; cost = what it sold them for (negative), value negative
            cost = -sum(l["qty"] * l["price"] for l in acct.s["shorts"][sym])
        else:
            cost = sum(l["qty"] * l["cost"] for l in acct.s["lots"][sym])
        positions.append({"sym": sym, "qty": round(q, 4), "price": round(acct.s["last_prices"].get(sym, 0), 4),
                          "value": round(mv.get(sym, 0), 2), "weight": round(mv.get(sym, 0) / eq, 4) if eq else 0,
                          "unrealized": round(mv.get(sym, 0) - cost, 2), "cost": round(cost, 2)})
        if q < 0:
            positions[-1]["short"] = True
        if " " in sym:   # an option: also give the price of the stock or fund it is based on, for the payoff picture
            positions[-1]["under"] = round(acct.s["last_prices"].get(sym.split(" ")[0], 0), 4)
            positions[-1]["priced"] = (acct.s.get("option_prices") or {}).get(sym, "model")
    legs = {x: sp["key"] for sp in acct.spreads() for x in (sp["long"], sp["short"])}
    for p in positions:   # a spread's two legs: the card shows the pair as one line (spread_lines)
        if p["sym"] in legs:
            p["spread"] = legs[p["sym"]]
    positions.sort(key=lambda p: -abs(p["value"]))
    if comp.get("owner") == "family":   # each holding's move over about a week, for the card's heat strip (L2, L3)
        moves = week_moves([p["sym"] for p in positions if " " not in p["sym"]], acct.s["last_prices"])
        for p in positions:
            if p["sym"] in moves:
                p["week"] = moves[p["sym"]]
    if comp.get("owner") == "family":
        base["stop_watch"] = stop_watch(acct, comp.get("params") or {})
    goal = comp.get("goal")
    summary = {
        **base, "started": True, "equity": round(eq, 2), "after_tax": round(at, 2), "cash": round(acct.cash, 2),
        "return_pct": round(at / start - 1, 4), "pretax_return_pct": round(eq / start - 1, 4),
        "progress": round(max(0.0, (at - start) / (goal - start)), 4) if goal and goal > start else None,
        "tax": tax, "costs": {k: round(v, 2) for k, v in acct.s["costs"].items()},
        "positions": positions, "n_trades": n_trades(store.read_jsonl(season["id"], cid, "trades")),
        "payouts": round(sum(r.get("gain", 0.0) for r in acct.s["realized"] if r.get("kind") == "payout"), 2),
        "last_targets": acct.s.get("last_targets", {}), "margin_calls": acct.s.get("margin_calls", 0),
        "borrowed": round(acct.borrowed(), 2),
        **tier2_summary(acct),
        "locked_in": bool(acct.s.get("locked_in")), "final": acct.s.get("final"),
        "stress": stress(acct),
    }
    curve = _downsample(store.read_jsonl(season["id"], cid, "equity"))
    summary["spark"] = [round(c[2], 2) for c in curve[-60:]]
    summary["day_change"] = _day_change(curve, summary["after_tax"])
    summary["max_dd"] = max_drawdown_daily(store.read_jsonl(season["id"], cid, "equity"), season["starting_cash"])
    summary["daily"] = daily_closes_cup(store.read_jsonl(season["id"], cid, "equity"))
    summary["streak"] = _streak(season["id"], cid)
    all_trades = store.read_jsonl(season["id"], cid, "trades")
    equity = store.read_jsonl(season["id"], cid, "equity")
    params = seasons.strategy_params(comp)
    shown = all_trades[-250:][::-1]
    if comp["strategy"] == "moonshot":
        shown = _note_bets(season["id"], cid, params, all_trades, equity, start, goal, shown, summary)
    detail = {"curve": curve, "trades": shown,
              "holdings": store.read_jsonl(season["id"], cid, "holdings")[-130:],
              "realized": acct.s["realized"][-250:][::-1]}
    ins = insights.build(comp["strategy"], params, acct.s, all_trades, equity, start, goal)
    if ins:
        detail["insights"] = ins
    if comp["strategy"] == "claude":
        diary = _pick_diary(season, equity, start)
        if diary:
            detail["diary"] = diary
    return summary, detail


_BET_NOTES: dict = {}   # (season id, bot id) -> {(time, sym): "Options bet: ..."}, for the Latest moves feed


def _note_bets(sid: str, cid: str, params: dict, trades: list, equity: list, start: float, goal, shown: list,
               summary: dict) -> list:
    """Moonshot's option buys get a plain line with the bet size and why (P-20261222-2), in its own file and in
    the summary's moves feed; the summary also gets its latest bet for the Learn card."""
    try:
        bets = insights.option_bets(params, trades, equity, start, goal)
    except (ValueError, KeyError, TypeError, ZeroDivisionError):
        return shown
    low = ((params.get("options") or {}).get("bold") or {}).get("min", 0.1)
    notes = {(t["time"], t["sym"]): (insights.pre_bold_words(sp, short=True) if t.get("_pre_bold")
                                     else insights.bet_words(f, goal, low, short=True, spent=sp)) for t, f, sp in bets}
    _BET_NOTES[(sid, cid)] = notes
    if bets:
        summary["option_bet"] = {"frac": bets[-1][1], "spent": bets[-1][2], "date": bets[-1][0]["time"][:10]}
    return [{**t, "note": notes[(t["time"], t["sym"])]} if (t["time"], t["sym"]) in notes else t for t in shown]


def _pick_diary(season: dict, equity: list, start: float) -> list:
    """Claude's Pick diary (P-20261222-1), from the pick history Claude keeps in config/claude_pick.json."""
    try:
        from . import claude_pick
        pk = claude_pick.load()
        bench = next((k for k, c in season["competitors"].items() if c.get("benchmark")), None)
        return insights.pick_diary(pk, equity, start, store.read_jsonl(season["id"], bench, "equity") if bench else None)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


_BETA: dict = {}
_HISTORY_CLOSE: dict = {}   # symbol -> its raw daily closes, read once per build (P7, Dec 24: SPY was read per symbol)


def _history_close(sym: str):
    """A symbol's Close column as its history file has it, on the symbol's own calendar (crypto trades on weekends,
    so a beta needs these rather than the panel's NYSE-day rows). Read once per site build; don't modify it."""
    import pandas as pd
    if sym not in _HISTORY_CLOSE:
        f = config.HISTORY_DIR / f"{sym.replace('^', '_')}.csv"
        _HISTORY_CLOSE[sym] = pd.read_csv(f, index_col=0, parse_dates=True)["Close"]
    return _HISTORY_CLOSE[sym]


def _beta(sym: str) -> tuple[float, float] | None:
    """(beta to the S&P 500, yearly volatility) from the last year of daily closes; cached per build."""
    if sym in _BETA:
        return _BETA[sym]
    import numpy as np
    import pandas as pd
    out = None
    try:
        a, b = (_history_close(x).pct_change() for x in (sym, "SPY"))
        j = pd.concat([a, b], axis=1, join="inner").dropna().iloc[-252:]
        if len(j) > 60:
            out = (float(np.cov(j.iloc[:, 0], j.iloc[:, 1])[0, 1] / j.iloc[:, 1].var()), float(j.iloc[:, 0].std() * 252 ** 0.5))
    except (OSError, KeyError, ValueError):
        out = None
    _BETA[sym] = out
    return out


def _short_date(d: str, today: str | None = None) -> str:
    """'2027-02-19' as 'Feb 19' ('Jan 21, 2028' when it is not this year)."""
    from datetime import date
    x = date.fromisoformat(d)
    this = (today or date.today().isoformat())[:4]
    return f"{x.strftime('%b')} {x.day}" + ("" if d[:4] == this else f", {x.year}")


def _money(v: float) -> str:
    return f"${v:,.0f}"


def tier2_summary(acct) -> dict:
    """League tier 2 on the card (owner, Dec 29): each spread as one plain line, the risk reversal pairing, the cash
    held as collateral, and the margin loan on LEAPS. Empty for every account without them."""
    from . import options as opt
    out: dict = {}
    today = (acct.s.get("last_interest_date") or "")[:10] or None
    mv = acct.market_value()
    lines = []
    for sp in acct.spreads():
        n = opt.spread_numbers(sp)
        k = "/".join(f"{x:g}" for x in n["strikes"])
        now = mv.get(sp["long"], 0.0) + mv.get(sp["short"], 0.0)
        text = (f"{opt.SPREAD_NAMES[n['type']]} on {n['under']}, {k}, {_short_date(n['expiry'], today)}: most it can "
                f"lose {_money(n['max_loss'])}, most it can make {_money(n['max_gain'])}")
        if n["credit"]:
            text += f"; {_money(n['max_loss'])} of its cash held aside as collateral"
        lines.append({"key": sp["key"], "type": n["type"], "text": text + ".", "value": round(now, 2), **n})
    if lines:
        out["spreads"] = lines
        out["collateral"] = round(acct.collateral(), 2)
        calls = {opt.parse(s)[0] for s, q in acct.positions().items() if q > 0 and opt.is_option(s) and opt.parse(s)[2] == "C"}
        rr = sorted({x["under"] for x in lines if x["type"] == "short_put"} & calls)
        if rr:
            out["risk_reversal"] = [f"With its call on {u}, the short put spread makes a defined-risk risk reversal: "
                                    "the put spread's cash helps pay for the call, and a fall can cost at most the "
                                    "put spread's limit." for u in rr]
    leaps = [(s, v) for s, v in mv.items() if v > 0 and acct.leaps_ok(s)]
    if leaps:
        loan = acct.borrowed()
        total = sum(v for _, v in leaps)
        rows = []
        for s, v in sorted(leaps):
            u, exp, kind, K = opt.parse(s)
            share = min(loan * v / total, opt_loan_cap(v)) if total else 0.0
            rows.append({"sym": s, "value": round(v, 2), "loan": round(share, 2),
                         "text": f"LEAPS {'call' if kind == 'C' else 'put'} on {u}, {K:g}, {_short_date(exp.isoformat(), today)}: "
                                 f"worth {_money(v)}, {_money(share)} of it on margin"
                                 + (" (the most allowed: a quarter of its value)." if share >= opt_loan_cap(v) - 1
                                    else f" (it may borrow up to a quarter of its value, {_money(opt_loan_cap(v))}).")})
        out["leaps"] = rows
    return out


def opt_loan_cap(value: float) -> float:
    from .options import LEAPS_REQ
    return value * (1 - LEAPS_REQ)


def stress(acct, market_move: float = -0.10) -> dict | None:
    """What a sudden S&P 500 move would do to this account today (new, Dec 21): each holding moves by its one-year
    beta times the market move; options are repriced (Black-Scholes) at the underlying's moved price. An estimate
    for learning, not a forecast."""
    from datetime import date
    from . import options as opt
    eq = acct.equity()
    if eq <= 0:
        return None
    change = 0.0
    for sym, q in acct.positions().items():
        px = acct.s["last_prices"].get(sym, 0)
        if opt.is_option(sym):
            u, exp, kind, K = opt.parse(sym)
            S, b = acct.s["last_prices"].get(u, 0), _beta(u)
            if not S or not b:
                continue
            T, sig = max(0, (exp - date.today()).days) / 365, opt.implied_vol(b[1], None)
            S2 = S * max(0.01, 1 + b[0] * market_move)   # full repricing: an option can't lose more than it's worth
            d = q * (opt.bs_price(S2, K, T, sig, kind) - opt.bs_price(S, K, T, sig, kind))
            change += max(-q * px, d) if q > 0 else d   # a spread's sold leg: no floor (its bought leg limits it)
        else:
            b = _beta(sym)
            if b:
                change += q * px * max(-1.0, b[0] * market_move)
    return {"move": market_move, "dollars": round(change, 2), "pct": round(change / eq, 4)}


def _streak(season_id: str, cid: str) -> dict | None:
    """Current run of up or down days in after-tax value (new, Dec 21), from each day's last ledger point."""
    days = {}
    for p in store.read_jsonl(season_id, cid, "equity"):
        days[p["t"][:10]] = p.get("after_tax", p.get("equity"))
    v = [days[d] for d in sorted(days)]
    if len(v) < 3:
        return None
    # Skip only truly flat days (all cash, weekends for crypto): any real move up or down, however small, counts.
    ch = [b - a for a, b in zip(v, v[1:]) if abs(b - a) > 0.0001 * abs(a)]
    if not ch:
        return None
    up, n = ch[-1] > 0, 0
    for x in reversed(ch):
        if (x > 0) != up:
            break
        n += 1
    return {"dir": "up" if up else "down", "days": n}


def _event_competitor(season: dict, cid: str, base: dict, st: dict) -> tuple[dict, dict]:
    from .predict import EventAccount
    acct = EventAccount(state=st)
    at, tax = acct.after_tax()
    eq, start = acct.equity(), st.get("start_cash", season["starting_cash"])
    shares = insights.game_shares(st, eq)
    positions = sorted(({"sym": p["title"][:70] + (" (No)" if p["side"] == "no" else " (Yes)"), "qty": p["qty"],
                         "price": round(acct.s["last_prices"].get(k, 0), 4), "value": round(acct.value_of(k, p), 2),
                         "weight": round(acct.value_of(k, p) / eq, 4) if eq else 0,
                         "unrealized": round(acct.value_of(k, p) - p["cost"], 2), "close_time": p.get("close_time"),
                         "side": p["side"], "question": p["title"][:120],
                         **({"game_share": shares[k]["share"], "game_bets": shares[k]["bets"], "is_game": shares[k]["is_game"]}
                            if k in shares else {})} for k, p in st["positions"].items()),
                       key=lambda p: -p["value"])
    goal = base.get("goal")
    summary = {**base, "started": True, "equity": round(eq, 2), "after_tax": round(at, 2), "cash": round(acct.cash, 2),
               "return_pct": round(at / start - 1, 4), "pretax_return_pct": round(eq / start - 1, 4),
               "progress": round(max(0.0, (at - start) / (goal - start)), 4) if goal and goal > start else None,
               "tax": tax, "costs": {k: round(v, 2) for k, v in st["costs"].items()}, "positions": positions,
               "n_trades": len(store.read_jsonl(season["id"], cid, "trades")), "last_targets": {},
               "margin_calls": 0, "locked_in": at >= (goal or 1e18), "final": st.get("final")}
    curve = _downsample(store.read_jsonl(season["id"], cid, "equity"))
    summary["spark"] = [round(c[2], 2) for c in curve[-60:]]
    summary["day_change"] = _day_change(curve, summary["after_tax"])
    summary["max_dd"] = max_drawdown_daily(store.read_jsonl(season["id"], cid, "equity"), season["starting_cash"])
    summary["daily"] = daily_closes_cup(store.read_jsonl(season["id"], cid, "equity"))
    all_trades = store.read_jsonl(season["id"], cid, "trades")
    ins = insights.build(base["strategy"], {}, st, all_trades, [], start, goal)
    trades = [dict(t) for t in all_trades[-250:][::-1]]
    for t in trades:
        side = t["sym"].rsplit(":", 1)[1] if ":" in t["sym"] else ""
        if side in ("yes", "no"):
            t["bet"] = side          # which side it took: "no" means it bet the question would NOT happen
        t["sym"] = (t.get("title") or t["sym"]).replace("**", "")[:60]
    detail = {"curve": curve, "trades": trades, "realized": st["realized"][-250:][::-1],
              "holdings": store.read_jsonl(season["id"], cid, "holdings")[-130:]}
    if ins:
        detail["insights"] = ins
    return summary, detail


def _day_change(curve: list, now_value: float) -> float | None:
    """Change since the last point of the previous day (None before there is a previous day)."""
    if not curve:
        return None
    today = curve[-1][0][:10]
    prev = [c for c in curve if c[0][:10] < today]
    return round(now_value / prev[-1][2] - 1, 4) if prev and prev[-1][2] else None


def _market() -> list[dict]:
    """Last close and daily change for a few market gauges (from the nightly price history), with the day of that
    close, so the site can say which day it is (it can be a day older than the live board; UX review, Dec 23)."""
    import pandas as pd
    out = []
    for sym, name in (("SPY", "S&P 500"), ("QQQ", "Nasdaq-100"), ("BTC-USD", "Bitcoin"), ("^VIX", "Fear gauge (VIX)"), ("TLT", "Long bonds"), ("GLD", "Gold")):
        f = config.HISTORY_DIR / f"{sym.replace('^', '_')}.csv"
        if not f.exists():
            continue
        df = pd.read_csv(f).dropna(subset=["Close"])
        c = df["Close"]
        if len(c) > 1:
            row = {"sym": sym, "name": name, "close": round(float(c.iloc[-1]), 2), "change": round(float(c.iloc[-1] / c.iloc[-2] - 1), 4)}
            if "Date" in df.columns:
                row["date"] = str(df["Date"].iloc[-1])[:10]
            out.append(row)
    return out


def market_day(now: datetime | None = None, days: int = 30) -> dict:
    """The Leaderboard's market-hours banner (P-20261224-1): today's stock-market status in New York time, the next
    opening bell, and the holidays and half days of the next `days` days. The page re-decides with the visitor's
    clock from those dates (weekends it works out itself), so the banner stays right when this JSON is hours old."""
    from datetime import timedelta
    from . import calendar as cal
    t = (now or datetime.now().astimezone()).astimezone(cal.ET)
    today = t.date()
    ahead = [today + timedelta(days=i) for i in range(days + 1)]
    return {"today": {"date": today.isoformat(), **cal.day_status(today)},
            "next_open": cal.next_open(t).isoformat(timespec="minutes"),
            "closed": {d.isoformat(): cal.HOLIDAY_NAMES[d.isoformat()] for d in ahead if d.isoformat() in cal.HOLIDAYS},
            "half": {d.isoformat(): cal.close_time(d).strftime("%H:%M") for d in ahead if d.isoformat() in cal.EARLY_CLOSE},
            "until": ahead[-1].isoformat()}


def _events(days: int = 45, back: int = 0) -> list[dict]:
    """Fed decisions and inflation reports from `back` days ago to `days` ahead (data/events.json, nightly job)."""
    from datetime import date, timedelta
    lo, end = (date.today() - timedelta(days=back)).isoformat(), (date.today() + timedelta(days=days)).isoformat()
    ev = [e for e in _event_list() if lo <= e["date"] <= end]
    return ev if back else ev[:6]


def _fed_days(kind: str = "fed") -> dict | None:
    """How much bumpier the S&P 500 is on Fed decision (or, kind="cpi", inflation report) days than on other days,
    from our own history (new, Dec 21)."""
    import pandas as pd
    h = config.HISTORY_DIR / "SPY.csv"
    if not h.exists():
        return None
    fed = sorted(e["date"] for e in _event_list() if e["kind"] == kind)
    r = pd.read_csv(h, index_col=0, parse_dates=True)["Close"].pct_change().abs().dropna()
    if not fed:
        return None
    r = r[r.index >= pd.Timestamp(fed[0])]
    on = r[r.index.strftime("%Y-%m-%d").isin(fed)]
    off = r.drop(on.index)
    if len(on) < 10 or not len(off):
        return None
    return {"since": fed[0][:4], "n": int(len(on)), "avg_fed": round(float(on.mean()), 4), "avg_other": round(float(off.mean()), 4),
            "big_fed": round(float((on > 0.01).mean()), 3), "big_other": round(float((off > 0.01).mean()), 3)}


MOVE_KEYS = ("time", "side", "sym", "qty", "price", "reason", "gain", "bet", "note", "amount")


def _move(t: dict, bot: str) -> dict:
    """One trade, trimmed to what the moves feed shows (fees and reference prices live in the bot's own file)."""
    m = {k: t[k] for k in MOVE_KEYS if t.get(k) is not None}
    side = t["sym"].rsplit(":", 1)[1] if ":" in t["sym"] else ""
    if side in ("yes", "no"):
        m["bet"] = side          # which side a prediction bet took, as on the bot's own page
    m["sym"] = (t.get("title") or t["sym"]).replace("**", "")[:60]
    for k in ("qty", "price"):
        if isinstance(m.get(k), float):
            m[k] = float(f"{m[k]:.6g}")
    return {**m, "bot": bot}


def _moves(built: list[dict], per_bot: int = 15, days: int = 14, total: int = 120) -> dict:
    """Newest trades per public season for the Latest moves feed (rethought Dec 22). Each competitor keeps its own
    newest `per_bot` moves from the last `days` days of the season's activity, so a bot that trades all day (Crystal
    Ball) can't push the others out; `total` caps the season by lowering every bot's share alike. The page reads
    deeper history from each bot's own file once it loads."""
    from datetime import datetime, timedelta
    out = {}
    for s in built:
        ids = [c["id"] for c in s["competitors"] if c.get("started")]
        keep = max(5, min(per_bot, total // max(1, len(ids))))
        per = {cid: store.read_jsonl(s["id"], cid, "trades")[-keep:] for cid in ids}
        when = {id(t): datetime.fromisoformat(t["time"]) for ts in per.values() for t in ts}
        cut = max(when.values()) - timedelta(days=days) if when else None
        notes = {cid: _BET_NOTES.get((s["id"], cid), {}) for cid in ids}
        rows = [_move({**t, "note": notes[cid].get((t["time"], t["sym"]))}, cid)
                for cid, ts in per.items() for t in ts if when[id(t)] >= cut]
        out[s["id"]] = sorted(rows, key=lambda t: t["time"], reverse=True)
    return out


def _weeks(built: list[dict], today=None) -> dict:
    """Bot of the week (new, Dec 21): each finished trading week's after-tax change per competitor and the winner
    (benchmark excluded), per season. A week ends Friday; the current, unfinished week is left out."""
    from datetime import date, datetime, timedelta
    out = {}
    today = today or date.today()
    # The Monday that starts the week a day belongs to. Saturday and Sunday count toward the next week: the week
    # has ended at Friday's close, so the Saturday family card names the winner of the week just played (opening
    # week rehearsal, Dec 23: it showed the week before, and nothing at all on Jan 9) and weekend crypto moves don't
    # rewrite a finished week. A season that ends on a weekend (the practice runs, Jan 3) keeps its last days in
    # its last week instead of a stray week after the end.
    week_of = lambda d: d + timedelta(days=7 - d.weekday()) if d.weekday() >= 5 else d - timedelta(days=d.weekday())
    this_monday = week_of(today)
    for s in built:
        end = datetime.fromisoformat(s["end"]).date()

        def key(d, end=end):
            d = min(d, end)
            k = week_of(d)
            return (k if k <= end else d - timedelta(days=d.weekday())).isoformat()
        last = {}   # cid -> {monday: last after-tax value that week}
        for c in s["competitors"]:
            if not c.get("started"):
                continue
            wk = {}
            for p in store.read_jsonl(s["id"], c["id"], "equity"):
                wk[key(datetime.fromisoformat(p["t"]).date())] = p.get("after_tax", p.get("equity"))
            last[c["id"]] = wk
        mondays = sorted({m for wk in last.values() for m in wk if m < this_monday.isoformat()})
        rows, start = [], s.get("starting_cash", 100_000)
        for i, m in enumerate(mondays):
            ch = {}
            for cid, wk in last.items():
                if m in wk:
                    prev = next((wk[x] for x in reversed(mondays[:i]) if x in wk), start)
                    ch[cid] = round(wk[m] / prev - 1, 4) if prev else 0.0
            bots = {k: v for k, v in ch.items() if not next((c for c in s["competitors"] if c["id"] == k), {}).get("benchmark")}
            if bots:
                win = max(bots, key=bots.get)
                rows.append({"week": m, "winner": win, "changes": ch})
        if rows:
            out[s["id"]] = rows[-12:]
    return out


def bold_slice(o: dict, goal: float, start: float) -> float:
    """Moonshot's share of money in call options at the start of a season: strategies.bold_fraction, the formula
    the trading step uses."""
    from .strategies import bold_fraction
    f = bold_fraction(o, start, goal, 0.0)
    return o.get("premium_frac", 0.0) if f is None else f


def _extra_settings(kind: str, p: dict, goal: float | None, start: float) -> dict:
    """Settings that live outside the flat strategy params, so the bot profile shows what the bot really does:
    Crystal Ball's betting rules (config/prediction_markets.json) and Moonshot's option rules."""
    if kind == "crystal":
        from . import predict
        st = predict.rules()["strategy"]
        return {"max_positions": st["max_positions"], "odds_band": [st["price_low"], st["price_high"]],
                "max_days_to_close": st["max_days_to_close"],
                "scan_hours": [st["decide_after_hour_et"], st.get("scan_until_hour_et", st["decide_after_hour_et"])],
                "max_share_of_volume": st["max_share_of_volume"],
                **({"max_share_per_event": st["max_share_per_event"]} if st.get("max_share_per_event") else {}),
                **({"stop_at_goal": True} if st.get("stop_at_goal") else {})}
    o = p.get("options")
    if isinstance(o, dict) and goal:
        b = o.get("bold") or {}
        return {"option_slice": [round(bold_slice(o, goal, start), 4), b.get("min", o.get("premium_frac"))],
                "option_otm": o.get("otm"), "option_dte": o.get("dte"), "option_roll_dte": o.get("roll_dte")}
    return {}


def _latest_report() -> dict | None:
    files = sorted(REPORTS_DIR.glob("20*.md"))
    if not files:
        return None
    return {"date": files[-1].stem, "markdown": files[-1].read_text()[:20000]}


# Errors a piece of the site may hit on odd data; the build warns and leaves that piece out, never stopping the tick.
_SITE_ERRORS = (KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError, IndexError, OSError)


def share_profiles(seasons: list) -> dict:
    """Each League player's profile once, by id, instead of in every season it plays (Dec 29: the practice and the
    official League repeated the same 14 KB, pushing summary.json past its budget). Takes `profile` off a player only
    when it matches the shared copy; the page puts it back on load (app.js), so every reader still sees c.profile."""
    shared = {}
    for s in seasons:
        for c in s.get("competitors", []):
            p = c.get("profile")
            if c.get("owner") != "family" or not p:
                continue
            if shared.setdefault(c["id"], p) == p:
                del c["profile"]
    return shared


def _guarded(warning: str, fn, *args):
    """fn(*args), or None after a tick warning when it fails on odd data. `warning` names the type as {e}."""
    try:
        return fn(*args)
    except _SITE_ERRORS as e:
        tickctx.warn(warning.format(e=type(e).__name__))
        return None


def _backtest() -> dict | None:
    p = config.DATA_DIR / "backtest" / "results.json"
    r = _load_optional(p, None)
    if r is None:
        return None
    return _guarded("data/backtest/results.json could not be read ({e}), so the site skipped it this update", _backtest_view, r)


def _backtest_view(r: dict) -> dict:
    out = {"generated": r["generated"], "data_end": r["data_end"], "window_days": r["window_days"], "portfolios": {}}
    for k, v in r["portfolios"].items():
        w = {kk: vv for kk, vv in v["windows_all"].items() if kk != "windows"}
        out["portfolios"][k] = {"name": v["name"], "goal": v["goal"], "windows_all": w,
                                "windows_since_2020": v["windows_since_2020"],
                                "full_run": {kk: vv for kk, vv in v["full_run"].items() if kk != "recent_trades"},
                                "outcomes": [round(x["after_tax"]) for x in v["windows_all"]["windows"]]}
    return out


# What a finished practice run no longer needs in summary.json once a real season has started (Dec 29: the two official
# seasons would otherwise push the file past its 150 KB budget). The website hides those runs then (ui.js visibleRaces);
# standings fields stay, each player's own detail file stays, and the practice wrap-up has its own file.
_PRACTICE_HEAVY = ("spark", "positions", "daily", "stress", "last_targets", "costs", "tax", "recipe", "ideas", "change",
                   "stop_watch")
_PRACTICE_HEAVY_SEASON = ("board", "coming_up", "award_race")


def slim_finished_practice(summary: dict, now: datetime) -> dict:
    """A copy of summary with finished practice runs cut to their standings, once any non-practice season has started."""
    def t(x):
        return datetime.fromisoformat(x)
    ss = summary.get("seasons") or []
    real_started = any(s.get("mode") in ("official", "family") and t(s["start"]) <= now for s in ss)
    gone = {s["id"] for s in ss if real_started and s.get("mode") == "rehearsal" and t(s["end"]) < now}
    if not gone:
        return summary
    seasons_out = [{**{k: v for k, v in s.items() if k not in _PRACTICE_HEAVY_SEASON},
                    "competitors": [{k: v for k, v in c.items() if k not in _PRACTICE_HEAVY} for c in s["competitors"]],
                    "slim": True} if s["id"] in gone else s for s in ss]
    moves = summary.get("moves")
    return {**summary, "seasons": seasons_out,
            **({"moves": {k: v for k, v in moves.items() if k not in gone}} if isinstance(moves, dict) else {})}


def _combined_views(built: list[dict]) -> list[dict]:
    """'All players' views: a family season shown together with the bot season it runs beside."""
    by_id = {s["id"]: s for s in built}
    views = []
    for s in seasons.all_seasons():
        cv = s.get("combined_view")
        if not cv or cv["with"] not in by_id or s["id"] not in by_id:
            continue
        main, fam = by_id[cv["with"]], by_id[s["id"]]
        comps = list(main["competitors"]) + [c for c in fam["competitors"] if not c["benchmark"]]
        views.append({**{k: v for k, v in main.items() if k != "award_race"}, "id": cv["id"], "name": cv["name"], "mode": "combined",
                      "competitors": comps})
    return views


def recipe_prices() -> dict:
    """Weekly closes since 2014 for every symbol in the universe, for the "try your own recipe" page (owner-approved,
    Dec 21). Friday closes, 4 significant figures, nulls before a symbol existed. Deterministic, so it only changes in
    the data branch when the nightly price history does."""
    import pandas as pd
    closes = {}
    for sym in config.universe():
        f = config.HISTORY_DIR / f"{sym.replace('^', '_')}.csv"
        if f.exists():
            c = pd.read_csv(f, index_col=0, parse_dates=True)["Close"].dropna()
            closes[sym] = c[~c.index.duplicated()]
    if "SPY" not in closes:
        return {}
    weeks = closes["SPY"].resample("W-FRI").last().dropna().index
    out = {"dates": [d.strftime("%Y-%m-%d") for d in weeks], "series": {}}
    for sym, c in closes.items():
        w = c.resample("W-FRI").last().reindex(weeks)
        out["series"][sym] = [None if v != v else float(f"{v:.4g}") for v in w.tolist()]
    return out


def _drop_recipe_prices() -> None:
    """The browser's "Try your own recipe" panel is gone (owner, Dec 26), so site/recipe_prices.json and its cache key
    are no longer written; remove the old copies once. recipe_prices() stays for the Mix lab (scripts/mixlab_prices.py)."""
    for f in (store.root() / "site" / "recipe_prices.json", store.root() / "recipe_prices.key"):
        f.unlink(missing_ok=True)


def awards(season: dict, comps: list[dict], live: bool = False) -> list[dict]:
    """End-of-season awards (owner-approved, Dec 21): the stories a podium misses. One winner each, from the ledgers.
    With live=True (award race, Dec 22): the same awards for a season still running, worded as "so far"."""
    players = [c for c in comps if c.get("started") and not c.get("benchmark") and not c.get("pending")]
    if not players:
        return []
    bench = next((c for c in comps if c.get("benchmark") and c.get("started")), None)
    gains, comeback = [], []
    for c in players:
        st = store.load_state(season["id"], c["id"]) or {}
        # "realized" is the complete record (the state's trade list keeps only the newest rows); a bet is named by its
        # side and question, looked up from the trade history, never by its raw market code.
        titles = {t.get("sym"): t.get("title") for t in store.read_jsonl(season["id"], c["id"], "trades") if t.get("title")}
        for r in st.get("realized", []):
            if r.get("kind") == "payout":
                continue   # a fund's cash payout is not a trade
            sym = str(r.get("sym", ""))
            if sym.endswith((":yes", ":no")):
                side, q = sym.rsplit(":", 1)[1].upper(), (titles.get(sym) or sym.rsplit(":", 1)[0]).replace("**", "")[:60]
                gains.append((r.get("gain", 0.0), c["name"], f'{side} on "{q}"'))
            else:
                gains.append((r.get("gain", 0.0), c["name"], sym))
        curve = [p.get("after_tax", p.get("equity", 0)) for p in store.read_jsonl(season["id"], c["id"], "equity")]
        if len(curve) > 2:
            low = min(curve)
            i = curve.index(low)
            if 0 < i < len(curve) - 1 and low > 0:
                comeback.append((curve[-1] / low - 1, c["name"], low))
    out = []
    if gains:
        g, who, what = max(gains)
        if g > 0:
            out.append({"emoji": "🎯", "award": "Best single trade", "name": who, "detail": f"made ${g:,.0f} on {what}"})
        g, who, what = min(gains)
        if g < 0:
            out.append({"emoji": "🍀", "award": "Unluckiest bet", "name": who, "detail": f"lost ${-g:,.0f} on {what}"})
    if comeback:
        up, who, low = max(comeback)
        if up > 0.02:
            out.append({"emoji": "🔄", "award": "Biggest comeback", "name": who, "detail": f"climbed {up:.0%} from its low of ${low:,.0f}"})
    calm = min(players, key=lambda c: (c.get("n_trades", 0), -c["after_tax"]))
    out.append({"emoji": "🧘", "award": "Most patient", "name": calm["name"], "detail": f"only {calm.get('n_trades', 0)} trade{'' if calm.get('n_trades', 0) == 1 else 's'} {'so far' if live else 'all season'}"})
    if bench:
        near = min(players, key=lambda c: abs(c["after_tax"] - bench["after_tax"]))
        out.append({"emoji": "📈", "award": "Closest to the S&P 500", "name": near["name"],
                    "detail": ("level with it right now" if live else "finished level with it") if abs(near["after_tax"] - bench["after_tax"]) < 1 else
                    f"{'' if live else 'finished '}${abs(near['after_tax'] - bench['after_tax']):,.0f} {'ahead of' if near['after_tax'] >= bench['after_tax'] else 'behind'} it{' right now' if live else ''}"})
    return out


PRACTICE_RECORD = "practice_record.json"   # in the store root, next to site/: the practice result, frozen once final


def _practice_done(s: dict) -> bool:
    """True once a practice season is over and every account has its final result: an official close for stock
    accounts (arena.final), any final for prediction-market accounts."""
    if s.get("status") != "finished":
        return False
    for c in s["competitors"]:
        if not c.get("started") or c.get("pending"):
            continue
        f = c.get("final") or {}
        if not f or (f.get("source") != "official_close" and c.get("strategy") != "crystal"):
            return False
    return True


def _practice_rows(s: dict) -> list[dict]:
    """Each started account's after-tax value (its final result once it has one), best first."""
    start, rows = s.get("starting_cash", 100_000), []
    for c in s["competitors"]:
        if not c.get("started") or c.get("pending"):
            continue
        fin = c.get("final") if isinstance(c.get("final"), dict) else {}
        at = fin.get("after_tax", c["after_tax"])
        rows.append({"id": c["id"], "name": c["name"], "after_tax": round(at, 2), "return_pct": round(at / start - 1, 4),
                     "n_trades": c.get("n_trades", 0), "benchmark": bool(c.get("benchmark")),
                     **({"final": fin["source"]} if fin.get("source") else {})})
    return sorted(rows, key=lambda r: -r["after_tax"])


def _wrapup_text_ok(v) -> bool:
    return isinstance(v, dict) and isinstance(v.get("bugs", []), list) and isinstance(v.get("bots", {}), dict)


def practice_wrapup(built: list[dict]) -> dict | None:
    """The practice wrap-up screen (P-20261223-1): final practice standings for the bots and The League, the bugs
    practice caught and what changed for each bot. The standings come from the practice seasons ("rehearsal" mode)
    and are frozen in the store once every account has its official final, so the screen keeps showing the practice
    result after Season 1 starts (and even if a practice season file or a League player is later removed). Until
    then it is "practice so far", refreshed each update; a League player missing from today's roster keeps the row
    the last update saw. The words come from reports/practice_wrapup.json (content, so it can change without CI)."""
    path = store.root() / PRACTICE_RECORD
    prev = None
    if path.exists():
        try:
            prev = json.loads(path.read_text())
            if not isinstance(prev, dict) or not isinstance(prev.get("seasons"), list):
                prev = None
        except (OSError, ValueError):
            prev = None
    if prev and prev.get("frozen"):
        record = prev
    else:
        practice = [s for s in built if s.get("mode") == "rehearsal"]
        if not practice:
            if not prev:
                return None
            record = prev
        else:
            old = {x.get("id"): x for x in (prev or {}).get("seasons", []) if isinstance(x, dict)}
            out = []
            for s in practice:
                rows = _practice_rows(s)
                have = {r["id"] for r in rows}
                rows += [r for r in old.get(s["id"], {}).get("standings", []) if isinstance(r, dict) and r.get("id") not in have]
                rows.sort(key=lambda r: -r.get("after_tax", 0))
                out.append({"id": s["id"], "kind": "league" if s["id"].startswith("family") else "bots", "name": s["name"],
                            "start": s["start"], "end": s["end"], "status": s["status"], "official": _practice_done(s),
                            "standings": rows})
            out.sort(key=lambda x: (x["kind"] != "bots", x["id"]))   # the bots first, then The League
            record = {"frozen": all(x["official"] for x in out), "as_of": datetime.now().astimezone().isoformat(timespec="seconds"),
                      "seasons": out}
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, separators=(",", ":")))
    text = _load_optional(REPORTS_DIR / "practice_wrapup.json", {}, _wrapup_text_ok)
    names = {c["id"]: c["name"] for s in built for c in s.get("competitors", []) if isinstance(c, dict) and c.get("id")}
    names |= {r["id"]: r["name"] for x in record["seasons"] if x.get("kind") == "bots" for r in x.get("standings", [])}
    bots = [{"id": k, "name": names.get(k, k), "line": v} for k, v in (text.get("bots") or {}).items()
            if not k.startswith("_") and isinstance(v, str)]
    bugs = [b for b in text.get("bugs", []) if isinstance(b, dict) and isinstance(b.get("what"), str)]
    return {**record, "intro": text.get("intro") if isinstance(text.get("intro"), str) else None,
            "league_note": text.get("league") if isinstance(text.get("league"), str) else None,
            "text_updated": text.get("updated"), "bugs": bugs, "bots": bots}


PREVIEW_NOTE = "Past markets aren't a promise; this is a game with pretend money."
SHORT_TEST = 30   # fewer past stretches than this and a backtest is called short (Crystal Ball: a few months of markets)


def _one_in(p: float) -> str:
    """A share of past stretches in plain words: "about 1 in 8", "about 7 in 10"."""
    return f"about {round(p * 10)} in 10" if p >= 0.5 else f"about 1 in {max(2, round(1 / p))}"


def _money(v: float) -> str:
    """Dollars to the nearest $100."""
    r = round(v, -2)
    return f"${r:,.0f}"


def _vs_start(v: float, start: float) -> str:
    d = round(v - start, -2)
    return "about even" if d == 0 else f"{'up' if d > 0 else 'down'} ${abs(d):,.0f}"


def _personality(p: dict) -> str:
    """One sentence on a bot's personality: the first sentence of its card bio (two if the first is very short)."""
    import re
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z$])", (p.get("bio") or "").strip())
    out = parts[0] if parts else ""
    if len(out) < 40 and len(parts) > 1:
        out += " " + parts[1]
    return out


def preview(s1: dict | None = None) -> dict | None:
    """The Season 1 preview screen (P-20261225-2, owner-approved Dec 25): for each bot and the S&P 500, its goal, how
    often it reached that goal in past 3-month stretches, what a typical and a bad season looked like (after tax) and
    one sentence on its personality. Built from the nightly's files (data/backtest/results.json, odds.json) so it
    stays current; either file missing or unreadable still gives the goals and personalities, with the numbers left
    out. The chance is the goal odds from the start (odds.json, which checks stops against each day's low as live
    does) while that file is about this season from $100,000, else the official backtest's hit rate. Also picks the
    family card's preview box: the 3 likeliest to reach their goal and one long shot."""
    if s1 is None:
        s1 = next((s for s in seasons.all_seasons() if s.get("mode") == "official"), None)
    if not s1:
        return None
    start = s1.get("starting_cash", 100_000)
    res = _load_optional(config.DATA_DIR / "backtest" / "results.json", None,
                         lambda v: isinstance(v, dict) and isinstance(v.get("portfolios"), dict))
    odds = _load_optional(config.DATA_DIR / "backtest" / "odds.json", None,
                          lambda v: isinstance(v, dict) and isinstance(v.get("bots"), dict))
    pers = {k: v for k, v in config.doc("personalities.json").items() if isinstance(v, dict)}
    ports = (res or {}).get("portfolios", {})
    bench_id = next((cid for cid, c in s1["competitors"].items() if c.get("benchmark")), None)

    def stats(cid):
        w = (ports.get(cid) or {}).get("windows_all")
        return w if isinstance(w, dict) and isinstance(w.get("n"), int) and w["n"] > 0 else None

    def beat_bench(cid):
        """Share of the same past stretches in which this bot ended ahead of the S&P 500, after tax."""
        a, b = (stats(cid) or {}).get("windows"), (stats(bench_id) or {}).get("windows") if bench_id else None
        if not a or not b:
            return None
        by = {x.get("start"): x.get("after_tax") for x in b}
        pairs = [(x["after_tax"], by[x.get("start")]) for x in a if by.get(x.get("start")) is not None]
        return (sum(1 for m, s in pairs if m > s) / len(pairs), len(pairs)) if pairs else None

    rows = []
    for cid, comp in s1["competitors"].items():
        if comp.get("pending"):
            continue
        p, goal, w = pers.get(cid, {}), comp.get("goal"), None
        try:
            w = stats(cid)
            row = {"id": cid, "name": comp["name"].replace(" (buy & hold)", ""), "avatar": p.get("avatar", ""),
                   "tagline": p.get("tagline", ""), "personality": _personality(p), "goal": goal,
                   "benchmark": bool(comp.get("benchmark")), "p": None, "n": w["n"] if w else 0,
                   "short_test": bool(w and w["n"] < SHORT_TEST)}
            row["goal_text"] = (f"Goal: {_money(goal)} by the last day, from {_money(start)}." if goal else
                                "No goal: it is the yardstick every bot is measured against." if comp.get("benchmark") else
                                "No dollar goal: it tries to beat the S&P 500.")
            o = ((odds or {}).get("bots") or {}).get(cid)
            fresh = (odds and odds.get("season") == s1["id"] and isinstance(o, dict) and o.get("value") == start
                     and isinstance(o.get("p"), (int, float)) and isinstance(o.get("n"), int) and o["n"] > 0)
            if goal and fresh:
                row["p"], row["n"], row["source"] = float(o["p"]), o["n"], "odds"
            elif goal and w and isinstance(w.get("hit_goal"), (int, float)):
                row["p"], row["source"] = float(w["hit_goal"]), "backtest"
            if cid == "claude" or comp.get("strategy") == "claude":
                row["chance_text"] = "Past markets can't say: Claude picks by judgment every night, so there is no backtest."
            elif not w:
                row["chance_text"] = "The nightly backtest isn't ready yet."
            elif goal and row["p"] is not None:
                k = round(row["p"] * row["n"])
                where = "in its short test" if row["short_test"] else "in past markets"
                row["chance_text"] = (f"Never reached its goal {where}: 0 of {row['n']} past 3-month stretches." if k == 0 else
                                      f"Reached its goal in {k} of {row['n']} past 3-month stretches, {_one_in(row['p'])}.")
            elif comp.get("benchmark"):
                row["chance_text"] = (f"Made money in {round(w['profit'] * w['n'])} of {w['n']} past 3-month stretches, {_one_in(w['profit'])}."
                                      if isinstance(w.get("profit"), (int, float)) else "It buys once and holds.")
            else:
                bb, sw = beat_bench(cid), stats(bench_id) if bench_id else None
                row["chance_text"] = (f"Beat the S&P 500 in {round(bb[0] * bb[1])} of {bb[1]} past 3-month stretches, {_one_in(bb[0])}."
                                      if bb and bb[0] > 0 else "Never beat the S&P 500 in past markets." if bb else
                                      "The nightly backtest isn't ready yet.")
                if bb:
                    row["beat_sp500"] = round(bb[0], 4)
                    if sw and isinstance(sw.get("median"), (int, float)) and isinstance(w.get("median"), (int, float)):
                        row["chance_text"] += (" Its typical season trails the S&P 500's." if w["median"] < sw["median"]
                                               else " Its typical season beats the S&P 500's.")
            if w and isinstance(w.get("median"), (int, float)) and isinstance(w.get("p10"), (int, float)):
                row["median"], row["p10"] = round(w["median"], 2), round(w["p10"], 2)
                row["typical_text"] = f"Typical season: ends near {_money(w['median'])} ({_vs_start(w['median'], start)})."
                row["bad_text"] = f"Bad season (1 in 10 did worse): {_money(max(0.0, w['p10']))} ({_vs_start(max(0.0, w['p10']), start)})."
            if row["short_test"]:
                first = min((x.get("start", "") for x in w.get("windows", []) if isinstance(x, dict)), default="")
                since = f", all starting after {datetime.fromisoformat(first).strftime('%B %Y')}" if first else ""
                row["note"] = (f"Its test is short: only {w['n']} past 3-month stretches{since}, because busy prediction markets "
                               "are new. Treat these numbers as a rough guess.")
        except (KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError) as e:
            tickctx.warn(f"the Season 1 preview skipped {cid}'s backtest numbers ({type(e).__name__})")
            row = {"id": cid, "name": comp["name"].replace(" (buy & hold)", ""), "avatar": p.get("avatar", ""),
                   "tagline": p.get("tagline", ""), "personality": _personality(p), "goal": goal,
                   "benchmark": bool(comp.get("benchmark")), "p": None, "n": 0, "short_test": False,
                   "chance_text": "The nightly backtest isn't ready yet."}
        rows.append(row)
    # Most likely first: bots with a goal by their chance (a short test after the rest), then no-goal bots, then the yardstick.
    order = {cid: i for i, cid in enumerate(s1["competitors"])}
    rows.sort(key=lambda r: (r["benchmark"], not r["goal"], r["short_test"], -(r["p"] or 0), order[r["id"]]))
    # Family card box: the 3 likeliest (a chance above zero, a full-length test), and the biggest goal left as the long shot.
    likely = [r["id"] for r in rows if r["goal"] and r["p"] and not r["short_test"]][:3]
    rest = [r for r in rows if r["goal"] and r["id"] not in likely and r["p"] is not None]
    long_shot = max(rest, key=lambda r: r["goal"])["id"] if rest else None
    stock = max([w["n"] for w in map(stats, s1["competitors"]) if w], default=0)   # the stock bots' stretches
    return {"season": s1["id"], "name": s1.get("name"), "start": s1.get("start"), "starting_cash": start,
            "generated": (res or {}).get("generated"), "data_end": (res or {}).get("data_end"),
            "odds_generated": (odds or {}).get("generated"), "stretches": stock, "note": PREVIEW_NOTE,
            "bots": rows, "card": {"likely": likely, "long_shot": long_shot}}


def _add_sp_base(season: dict, comps: list) -> None:
    """Each competitor's fair S&P 500 yardstick (Dec 25: League players who joined after the S&P 500's first day all
    showed the same "loss", the S&P 500's gain from before they joined). sp_base is the S&P 500's after-tax value at
    the competitor's first saved update, so the page compares each one with what the S&P 500 did since it started."""
    bench = next((c for c in comps if c.get("benchmark") and c.get("started")), None)
    if not bench:
        return
    sp = [(r["t"], r["after_tax"]) for r in store.read_jsonl(season["id"], bench["id"], "equity") if "after_tax" in r]
    if not sp:
        return
    for c in comps:
        if c.get("benchmark") or not c.get("started"):
            continue
        rows = store.read_jsonl(season["id"], c["id"], "equity")
        if not rows:
            continue
        first = rows[0]["t"]
        base = next((v for t, v in reversed(sp) if t <= first), sp[0][1])
        c["sp_base"] = round(base, 2)


# ---------------------------------------------------------------- The League board (owner, Dec 29)
# Standings with places moved since the previous close, a few "since last time" lines and witty commentary (pools of
# lines, the page picks one per pool by the New York date so a daily visit reads fresh), category crowns, and each
# player's recipe change with how it has gone since. Computed from the built summaries' daily closes, which come from
# the players' own equity ledgers on the data branch, so the per-day ranks need no extra file.

def stop_watch(acct, params: dict) -> dict | None:
    """The holding closest to a League player's safety net (recipe "trailing_stop"): how far its price is above the
    level that would sell it (a short: below the level that would buy it back). None without a stop."""
    stop = float((params or {}).get("trailing_stop", 1.0) or 1.0)
    if stop >= 1.0:
        return None
    basis, best = (params or {}).get("stop_basis", "trailing"), None
    for sym, q in acct.positions().items():
        p = acct.s["last_prices"].get(sym)
        if " " in sym or not p or not q:
            continue
        if q < 0:
            lots = acct.s["shorts"].get(sym) or []
            ref = sum(l["qty"] * l["price"] for l in lots) / -q if basis == "purchase" else (acct.s.get("troughs") or {}).get(sym)
            gap = ref * (1 + stop) / p - 1 if ref else None
        else:
            lots = acct.s["lots"].get(sym) or []
            ref = sum(l["qty"] * l["cost"] for l in lots) / q if basis == "purchase" else (acct.s.get("peaks") or {}).get(sym)
            gap = p / (ref * (1 - stop)) - 1 if ref else None
        if gap is not None and (best is None or gap < best["gap"]):
            best = {"sym": sym, "gap": round(gap, 4)}
    return best


def recipe_change(season: dict, cid: str) -> dict | None:
    """A player's latest recipe change (FAMILY.md: a monthly change waits in the roster's "next" until its change day;
    an optional "changes" list [{"effective", "params"}] keeps older ones): the day, the new recipe in words and the
    old one. None without a change. Read from the roster as written, before "next" is applied."""
    from .strategies import describe_recipe
    try:
        raw = (json.loads(seasons.roster_source(season)[0] or "{}").get("competitors") or {}).get(cid)
    except (ValueError, TypeError, AttributeError):
        return None
    if not isinstance(raw, dict):
        return None
    steps = [x for x in (raw.get("changes") if isinstance(raw.get("changes"), list) else []) if isinstance(x, dict)]
    if isinstance(raw.get("next"), dict):
        steps.append({**raw["next"], "was": raw.get("params")})
    steps = sorted((x for x in steps if isinstance(x.get("effective"), str) and isinstance(x.get("params"), dict)),
                   key=lambda x: x["effective"])
    if not steps:
        return None
    last = steps[-1]
    was = last.get("was") if isinstance(last.get("was"), dict) else (steps[-2]["params"] if len(steps) > 1 else None)

    def words(p):
        try:
            return re.sub(r"^Buys at the opening bell: ", "", describe_recipe(p))[:300] if p else None
        except (KeyError, TypeError, ValueError, AttributeError):
            return None
    return {"effective": last["effective"][:10], "words": words(last["params"]), "was": words(was), "n": len(steps)}


def _trading_closes(c: dict) -> dict:
    """A summary's after-tax value at each NYSE trading day's close (weekends and holidays dropped)."""
    from datetime import date
    from . import calendar as cal
    out = {}
    for row in c.get("daily") or []:
        try:
            if cal.is_trading_day(date.fromisoformat(row[0])):
                out[row[0]] = float(row[2])
        except (TypeError, ValueError, IndexError):
            continue
    return out


def _ranks(vals: dict) -> dict:
    return {cid: i + 1 for i, cid in enumerate(sorted(vals, key=lambda k: -vals[k]))}


_POOLS = {
    "change": ["Lead change! {L} takes the top spot from {T}.", "New name at the top: {L}. {T} would like a word.",
               "{L} slipped past {T} for first. Somebody check the replay."],
    "tie": ["Dead heat at the top: {L} and {T} are level. Nobody blink.", "{L} and {T} are all square. Bring snacks."],
    "close": ["{L} leads by a whisker, {G}. {T} can hear the footsteps.", "Too close to call: {L} is {G} ahead of {T}. One good day flips it.",
              "{L} is out front by {G}, and {T} is close enough to read the label."],
    "blowout": ["{L} is running away with it, {G} clear. {T} is rereading the rulebook.", "{L} has a {G} cushion. {T} needs a comeback for the ages.",
                "{G} clear at the top: {L} is waving from a long way ahead."],
    "lead": ["{L} sets the pace, {G} ahead of {T}. Nothing is safe yet.", "{L} leads by {G}; {T} is plotting a reply.",
             "{L} is out front by {G}. {T} is just warming up."],
    "streak": ["{L} has led {N} closes running. Comfortable up there?", "{N} closes in a row at the top for {L}. The crown is starting to fit.",
               "{L}: first place, {N} closes running. Everyone else is taking notes."],
    "up": ["{P} climbed {n} to #{r}. Somebody's portfolio ate its vegetables.", "Up {n}: {P} is now #{r}. Smooth move.",
           "{P} jumps {n} to #{r}. The elevator is going up."],
    "down": ["{P} slipped {n} to #{r}. Plenty of season left.", "{P} drops {n} to #{r}. Even the best take a breather.",
             "{P} is down {n} to #{r} and already planning the comeback."],
    "hot": ["{P} is up {N} closes in a row. Hot hand.", "{N} straight up days for {P}. Someone tell it to cool off.",
            "{P} has gone up {N} closes running. Is it the shoes?"],
    "cold": ["{P} is down {N} closes in a row. Every streak ends.", "{N} red closes running for {P}. The only way is up."],
    "stop": ["Safety net watch: {P}'s {H} is {X} above its stop.", "{P}'s {H} is {X} from its safety net. Fingers crossed.",
             "Tightrope alert: {H} is {X} above {P}'s stop."],
    "sp": ["Nobody is beating the S&P 500 yet. The index is smug about it.", "The S&P 500 is still the one to beat. It is not being humble.",
           "Everyone is chasing the S&P 500 so far. It is enjoying the view."],
    "quiet": ["No places changed since the last close. Everyone's holding their breath.", "Same order as the last close. The calm before the storm?"],
}


def _pool(key: str, **kw) -> list:
    out = []
    for line in _POOLS[key]:
        for k, v in kw.items():
            line = line.replace("{" + k + "}", str(v))
        out.append(line)
    return out


def _usd(v: float) -> str:
    return f"${abs(v):,.0f}"


def _sym_name(sym: str, profile: dict | None) -> str:
    lab = ((profile or {}).get("labels") or {}).get(sym)
    if lab:
        return lab.split(":")[0].strip()[:40]
    info = _symbols().get(sym)
    return (info[0] if isinstance(info, list) and info else sym)[:40]


_SYMS: dict = {}


def _symbols() -> dict:
    if not _SYMS:
        _SYMS.update(_load_optional(config.CONFIG_DIR / "symbol_info.json", {}, lambda v: isinstance(v, dict)))
    return _SYMS


def _crown(key, icon, title, how, scores: dict, best, text) -> dict | None:
    """A category crown: every player tied at the best score shares it."""
    if not scores:
        return None
    top = best(scores.values())
    ids = sorted(k for k, v in scores.items() if abs(v - top) < 1e-9)
    return {"key": key, "icon": icon, "title": title, "how": how, "ids": ids, "text": text(ids[0], top)}


def _earnings() -> dict:
    """data/earnings.json's {symbol: next earnings date} (nightly job, scripts/fetch_earnings.py); {} when missing."""
    ev = _load_optional(EARNINGS_FILE or config.ROOT / "data" / "earnings.json", {}, lambda v: isinstance(v, dict))
    e = ev.get("earnings") if isinstance(ev.get("earnings"), dict) else {}
    return {s: d for s, d in e.items() if isinstance(s, str) and isinstance(d, str) and len(d) == 10}


def coming_up(comps: list, today: str | None = None, days: int = 7) -> dict:
    """What's coming for each League player's holdings in the next `days` days (backlog L12, Dec 28): earnings dates
    for stocks it holds (data/earnings.json) and the Fed and CPI days (data/events.json), soonest first.
    {"market": [events], "players": {id: [{"date", "kind": "earnings", "sym", "weight"}]}}. Holdings come from the
    player's positions; a stock under 1% of the account is left out. Never names a person."""
    from datetime import date, timedelta
    t = date.fromisoformat(today) if today else date.today()
    lo, hi = t.isoformat(), (t + timedelta(days=days)).isoformat()
    earn = {s: d for s, d in _earnings().items() if lo <= d <= hi}
    market = [{"date": e["date"], "kind": e["kind"], "label": str(e.get("label", ""))[:60]}
              for e in _event_list() if lo <= e["date"] <= hi and e["kind"] in ("fed", "cpi")]
    players = {}
    for c in comps:
        if c.get("owner") != "family" or not c.get("started"):
            continue
        rows = [{"date": earn[p["sym"]], "kind": "earnings", "sym": p["sym"], "weight": round(float(p.get("weight") or 0), 4)}
                for p in c.get("positions") or [] if p.get("sym") in earn and float(p.get("weight") or 0) >= 0.01]
        if rows:
            players[c["id"]] = sorted(rows, key=lambda r: (r["date"], -r["weight"]))[:6]
    return {"from": lo, "to": hi, "market": sorted(market, key=lambda e: e["date"])[:4], "players": players}


def _close_streaks(closes: dict, days: list) -> dict:
    """Each player's current run of up (+n) or down (-n) trading-day closes; flat days (under 0.01%) are skipped."""
    runs = {}
    for cid, v in closes.items():
        vals = [v[d] for d in days if d in v]
        ch = [b - a for a, b in zip(vals, vals[1:]) if abs(b - a) > 0.0001 * abs(a)]
        n = 0
        for x in reversed(ch):
            if ch and (x > 0) == (ch[-1] > 0):
                n += 1
            else:
                break
        if ch:
            runs[cid] = n if ch[-1] > 0 else -n
    return runs


def _board_lines(by: dict, order: list, before: dict, level: bool, prev, start: float, table: list, lead_n: int,
                 gap: float, runs: dict, players: list, bench, vs_sp: dict) -> list:
    """The commentary pools for today, in order: the lead (change, tie, streak, close race, blowout or plain lead),
    the biggest climber and faller (or a quiet day), hot and cold streaks, the safety-net watch, nobody beating the
    S&P 500."""
    name = lambda cid: by[cid]["name"]   # noqa: E731
    lead, second, g = name(order[0]), name(order[1]), _usd(gap)
    lines = []
    prev_lead = min(before, key=before.get) if before and not level else None
    if prev_lead and prev_lead != order[0] and prev_lead in by:
        lines.append(_pool("change", L=lead, T=name(prev_lead)))
    elif gap < 1:
        lines.append(_pool("tie", L=lead, T=second))
    elif lead_n >= 3:
        lines.append(_pool("streak", L=lead, N=lead_n))
    else:
        lines.append(_pool("close" if gap < 0.005 * start else "blowout" if gap > 0.05 * start else "lead", L=lead, T=second, G=g))
    moves = [r for r in table if r["move"]]
    if moves:
        up = max(moves, key=lambda r: r["move"])
        dn = min(moves, key=lambda r: r["move"])
        word = lambda n: f"{abs(n)} place{'s' if abs(n) > 1 else ''}"   # noqa: E731
        if up["move"] > 0 and not (prev_lead and up["id"] == order[0]):   # a lead change already says so
            lines.append(_pool("up", P=name(up["id"]), n=word(up["move"]), r=up["rank"]))
        if dn["move"] < 0:
            lines.append(_pool("down", P=name(dn["id"]), n=word(dn["move"]), r=dn["rank"]))
    elif prev and not level:
        lines.append(_pool("quiet"))
    if runs:
        hot, cold = max(runs, key=runs.get), min(runs, key=runs.get)
        if runs[hot] >= 3:
            lines.append(_pool("hot", P=name(hot), N=runs[hot]))
        if runs[cold] <= -3:
            lines.append(_pool("cold", P=name(cold), N=-runs[cold]))
    near = sorted((c for c in players if (c.get("stop_watch") or {}).get("gap") is not None and c["stop_watch"]["gap"] < 0.03),
                  key=lambda c: c["stop_watch"]["gap"])
    if near:
        c = near[0]
        lines.append(_pool("stop", P=c["name"], H=_sym_name(c["stop_watch"]["sym"], c.get("profile")),
                           X=f"{max(0.0, c['stop_watch']['gap']) * 100:.1f}%"))
    if bench and max(vs_sp.values()) < 0:
        lines.append(_pool("sp"))
    return lines


def _board_crowns(players: list, by: dict, closes: dict, days: list, day_rank: dict, rank: dict, now: dict,
                  start: float, vs_sp: dict, runs: dict) -> list:
    """Category crowns, each from the race's own numbers; ties share the crown."""
    from datetime import date, timedelta
    cats = []
    picks = {}
    for c in players:
        for p in c.get("positions") or []:
            if " " not in p["sym"] and p.get("cost") and abs(p.get("weight") or 0) > 0.005:
                gain = p["unrealized"] / abs(p["cost"])
                if c["id"] not in picks or gain > picks[c["id"]][0]:
                    picks[c["id"]] = (gain, p["sym"])
    if picks and max(v[0] for v in picks.values()) > 0:
        cats.append(_crown("picker", "🎯", "Best stock picker", "Biggest gain on one holding since it was bought",
                           {k: round(v[0], 4) for k, v in picks.items()}, max,
                           lambda cid, v: f"{_sym_name(picks[cid][1], by[cid].get('profile'))} +{v * 100:.1f}%"))
    # Drops, swings, bounces and trade counts only for players with 3 closes or more (a newcomer can't win "Steadiest"
    # on its first day).
    ok = {cid for cid, v in closes.items() if len(v) >= 3}
    dd = {c["id"]: c["max_dd"] for c in players if c["id"] in ok and isinstance(c.get("max_dd"), (int, float))}
    if dd:
        cats.append(_crown("steady", "🧘", "Steadiest", "Smallest worst drop from a high", dd, max,
                           lambda cid, v: "no drop yet" if v > -0.0005 else f"worst drop {v * 100:.1f}%"))
    swings = {}
    for cid, v in closes.items():
        if cid not in ok:
            continue
        vals = [(d, v[d]) for d in days if d in v]
        for (_, a), (d, b) in zip(vals, vals[1:]):
            if a and (cid not in swings or abs(b / a - 1) > abs(swings[cid][0])):
                swings[cid] = (b / a - 1, d)
    if swings and max(abs(x[0]) for x in swings.values()) >= 0.0005:
        sw = {k: round(abs(v[0]), 4) for k, v in swings.items()}
        cats.append(_crown("swing", "🎢", "Biggest swing", "Largest one-day move, up or down", sw, max,
                           lambda cid, v: f"{swings[cid][0] * 100:+.1f}% on {date.fromisoformat(swings[cid][1]).strftime('%b %-d')}"))
    if vs_sp:
        cats.append(_crown("twin", "🪞", "Closest to the S&P 500", "Nearest the S&P 500 over the same days",
                           {k: round(abs(v), 2) for k, v in vs_sp.items()}, min, lambda cid, v: f"{_usd(v)} apart"))
    last = date.fromisoformat(days[-1]) if days else None
    wk = [d for d in days if last and d <= (last - timedelta(days=7)).isoformat()]
    base = wk[-1] if wk else (days[0] if len(days) >= 3 else None)
    then = [v[base] for v in closes.values() if base in v] if base else []
    if then and max(then) - min(then) >= 1:   # not when everyone was still level (a season's first days)
        gains = {cid: day_rank[base][cid] - rank[cid] for cid in by if cid in day_rank[base]}
        if gains and max(gains.values()) > 0:
            cats.append(_crown("improved", "📈", "Most improved", "Most places climbed in a week", gains, max,
                               lambda cid, v: f"up {v} place{'s' if v > 1 else ''}"))
    bounce = {cid: round(now[cid] / min(v.values()) - 1, 4) for cid, v in closes.items() if cid in ok and min(v.values()) < start}
    if bounce and max(bounce.values()) >= 0.005:
        cats.append(_crown("comeback", "🔄", "Comeback kid", "Biggest bounce off its own low", bounce, max,
                           lambda cid, v: f"+{v * 100:.1f}% off its low"))
    tr = {c["id"]: int(c.get("n_trades") or 0) for c in players if c["id"] in ok}
    if len(set(tr.values())) > 1:
        cats.append(_crown("diamond", "💎", "Diamond hands", "Fewest trades since the start", tr, min,
                           lambda cid, v: f"{v} trade{'s' if v != 1 else ''}"))
    if runs and max(runs.values()) >= 2:
        cats.append(_crown("fire", "🔥", "On fire", "Most up closes in a row right now", {k: v for k, v in runs.items() if v > 0}, max,
                           lambda cid, v: f"{v} up closes running"))
    return cats


def _recipe_changes(players: list, closes: dict, days: list, now: dict, bench, today) -> dict:
    """Each player's recipe change, with how it has done since against the S&P 500 over the same days."""
    changes = {}
    bcl = _trading_closes(bench) if bench else {}
    for c in players:
        ch = c.get("change")
        if not ch:
            continue
        row = dict(ch)
        b0 = [d for d in days if d < ch["effective"] and d in closes[c["id"]]]
        if b0 and ch["effective"] <= (today or days[-1]) and closes[c["id"]][b0[-1]]:
            row["since"] = round(now[c["id"]] / closes[c["id"]][b0[-1]] - 1, 4)
            if bench and bcl.get(b0[-1]):
                row["sp"] = round(float(bench["after_tax"]) / bcl[b0[-1]] - 1, 4)
        changes[c["id"]] = row
    return changes


def league_board(comps: list, start: float, today: str | None = None) -> dict | None:
    """The League board for one season's built competitors (see the section comment). None before two players have
    traded. Text names players by nickname only; the page fills nothing in but picks one line from each pool."""
    players = [c for c in comps if c.get("started") and not c.get("benchmark") and c.get("owner") == "family"]
    if len(players) < 2:
        return None
    bench = next((c for c in comps if c.get("benchmark") and c.get("started")), None)
    by = {c["id"]: c for c in players}
    closes = {c["id"]: _trading_closes(c) for c in players}
    days = sorted({d for v in closes.values() for d in v})
    now = {cid: float(c["after_tax"]) for cid, c in by.items()}
    rank = _ranks(now)
    order = sorted(now, key=lambda k: rank[k])
    day_rank = {d: _ranks({cid: v[d] for cid, v in closes.items() if d in v}) for d in days}
    prev = days[-2] if len(days) >= 2 else None
    # Has the latest close's order "settled"? The latest close is the current value, so compare with the one before.
    before = day_rank.get(prev, {})
    level = prev is not None and max(closes[c].get(prev, start) for c in before) - min(closes[c].get(prev, start) for c in before) < 1
    sp = lambda c: (float(bench["after_tax"]) * (c.get("after_tax") / (1 + (c.get("return_pct") or 0))) / c["sp_base"]
                    if c.get("sp_base") else float(bench["after_tax"])) if bench else None   # noqa: E731
    vs_sp = {cid: round(c["after_tax"] - sp(c), 2) for cid, c in by.items()} if bench else {}
    lead_n = 0
    for d in reversed(days):
        if day_rank[d] and min(day_rank[d], key=day_rank[d].get) == order[0]:
            lead_n += 1
        else:
            break
    table = [{"id": cid, "rank": rank[cid], "move": None if level or cid not in before else before[cid] - rank[cid],
              "vs_sp": vs_sp.get(cid)} for cid in order]
    gap = now[order[0]] - now[order[1]]
    runs = _close_streaks(closes, days)
    lines = _board_lines(by, order, before, level, prev, start, table, lead_n, gap, runs, players, bench, vs_sp)
    cats = _board_crowns(players, by, closes, days, day_rank, rank, now, start, vs_sp, runs)
    changes = _recipe_changes(players, closes, days, now, bench, today)
    return {"asof": days[-1] if days else None, "prev": prev, "table": table, "gap": round(gap, 2), "lead_n": lead_n,
            "lines": lines, "cats": [x for x in cats if x], "changes": changes}


def build(tick_report: dict | None = None) -> dict:
    now = datetime.now().astimezone()
    if tick_report:
        public_ids = {s["id"] for s in seasons.all_seasons() if seasons.is_public(s)}
        tick_report = {**tick_report, "seasons": [r for r in tick_report.get("seasons", []) if r["id"] in public_ids]}
    out = {"generated": now.isoformat(timespec="seconds"), "tick": tick_report, "seasons": []}
    _BET_NOTES.clear()
    _HISTORY_CLOSE.clear()
    for s in seasons.all_seasons():
        if not seasons.is_public(s):
            continue  # private leagues are never published
        status = "upcoming" if now < s["start_dt"] else "finished" if now > s["end_dt"] else "live"
        comps = []
        for cid, comp in s["competitors"].items():
            if comp.get("pending"):
                start = s["starting_cash"]
                comps.append({"id": cid, "name": comp["name"], "goal": comp.get("goal"), "owner": comp.get("owner"),
                              "color_slot": comp.get("color_slot"), "benchmark": False, "strategy": comp["strategy"],
                              "pending": comp["pending"], "started": False, "equity": start, "after_tax": start,
                              "return_pct": 0.0})
                continue
            summary, detail = _competitor(s, cid, comp)
            comps.append(summary)
            if detail:
                store.write_site(f"{s['id']}/{cid}.json", detail)
        _add_sp_base(s, comps)
        entry = {"id": s["id"], "name": s["name"], "mode": s["mode"], "start": s["start"],
                 "end": s["end"], "status": status, "starting_cash": s["starting_cash"], "competitors": comps}
        if (s.get("rules") or {}).get("entries_close"):
            entry["entries_close"] = s["rules"]["entries_close"]
        if isinstance((s.get("rules") or {}).get("change_days"), list):   # the League's monthly change days (L13, L15)
            entry["change_days"] = [str(d)[:10] for d in s["rules"]["change_days"]][:12]
        if any(c.get("owner") == "family" for c in comps):
            board = _guarded("the League standings board could not be built ({e})", league_board, comps, s["starting_cash"])
            if board:
                entry["board"] = board
            ahead = _guarded("the League's coming-up list could not be built ({e})", coming_up, comps)
            if ahead and (ahead["players"] or ahead["market"]):
                entry["coming_up"] = ahead
        if status == "finished":
            entry["awards"] = awards(s, comps)
        elif status == "live":   # award race (Dec 22): who is leading each award right now
            race = awards(s, comps, live=True)
            if race:
                entry["award_race"] = race
        out["seasons"].append(entry)
    out["seasons"] += _combined_views(out["seasons"])
    wrap = practice_wrapup([x for x in out["seasons"] if x.get("mode") != "combined"])
    if wrap:
        store.write_site("practice_wrapup.json", wrap)   # the About tab's "Practice wrap-up" (#practice) reads it
    _drop_recipe_prices()
    out["report"] = _latest_report()
    out["league_week"] = _league_week_headlines()
    out["rivals_daily"] = _rivals_daily()
    out["league_rivalries"] = _league_rivalries()
    out["market"] = _market()
    out["market_day"] = market_day(now)   # the Leaderboard's holiday / half-day / weekend banner
    out["events"] = _events()
    out["event_marks"] = _events(days=200, back=120)
    out["fed_days"] = _fed_days()
    out["cpi_days"] = _fed_days("cpi")   # past and coming Fed and CPI days, for chart markers
    out["moves"] = _moves([x for x in out["seasons"] if x.get("mode") != "combined"])
    from . import coinflip
    out["coin_lesson"] = coinflip.lesson()   # the Learn card on bold bets (P-20261222-3)
    out["weeks"] = _weeks([x for x in out["seasons"] if x.get("mode") != "combined"])
    odds = _load_optional(config.DATA_DIR / "backtest" / "odds.json", None)
    if odds is not None:
        out["odds"] = odds
    rv, out["rivals_rule"] = rivals.load_config(config.CONFIG_DIR / "rivals.json")
    out["rivals"] = [{"name": r["name"]} for r in rv]
    out["team_name"] = rivals.our_name()
    out["cup_entry"] = rivals.cup_entry()
    out["rivals_pending"] = rivals.pending_names()   # their scoreboards are fetched here, into rivals.json
    charters = json.loads((config.CONFIG_DIR / "charters.json").read_text())
    notes = _load_optional(REPORTS_DIR / "bot_notes.json", {}, lambda v: isinstance(v, dict))
    changes = [c for c in _load_optional(REPORTS_DIR / "changes.json", [], lambda v: isinstance(v, list))
               if isinstance(c, dict) and isinstance(c.get("bot"), str)]
    strat = config.strategies()
    s1 = next((s for s in seasons.all_seasons() if s.get("mode") == "official"), None)
    out["bots"] = {}
    for cid, comp in (s1["competitors"].items() if s1 else []):
        params = {k: v for k, v in strat.get(comp["strategy"], {}).items() if not k.startswith("_") and not isinstance(v, (list, dict))}
        params.update(_extra_settings(comp["strategy"], strat.get(comp["strategy"], {}), comp.get("goal"), s1.get("starting_cash", 100000)))
        out["bots"][cid] = {"charter": {k: v for k, v in charters.get(cid, {}).items()}, "notes": notes.get(cid, {}),
                            "settings": params, "changes": [c for c in changes if c["bot"] in (cid, "all")][-40:][::-1]}
    out["symbols"] = {k: v for k, v in json.loads((config.CONFIG_DIR / "symbol_info.json").read_text()).items() if k != "_doc"}
    out["classes"] = {k: v.get("class", "stock") for k, v in config.universe().items()}   # for the allocation donut
    out["personalities"] = {k: v for k, v in config.doc("personalities.json").items() if k != "_doc"}
    diaries = sorted((REPORTS_DIR / "diary").glob("20*.json"))
    if diaries:
        lines = _load_optional(diaries[-1], None)
        if lines is not None:
            out["diary"] = {"date": diaries[-1].stem, "lines": lines}
    try:
        from . import claude_pick
        pk = claude_pick.load()
        out["claude_pick"] = {"as_of": pk["as_of"], "reasoning": pk["reasoning"], "targets": pk["targets"]}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if out["tick"] is not None and tickctx.peek():   # unreadable content files, on the site's health line too
        out["tick"] = {**out["tick"], "warnings": [*out["tick"].get("warnings", []), *tickctx.peek()]}
    out["league_profiles"] = share_profiles(out["seasons"])
    # The bots' change logs (14 KB) go to their own file, which only the Bots tab and the monthly card read (Dec 29).
    store.write_site("bot_changes.json", {cid: b["changes"] for cid, b in out["bots"].items()})
    slim = slim_finished_practice(
        {**out, "bots": {cid: {k: v for k, v in b.items() if k != "changes"} for cid, b in out["bots"].items()}}, now)
    # Each race's latest moves (15 KB in practice, more once Season 1 trades) go to their own file too (Jan 1,
    # summary.json budget): the Latest moves panel loads it, and each bot's own file has its full trade list.
    store.write_site("moves.json", slim.pop("moves", {}))
    store.write_site("summary.json", slim)
    rivals.publish(store.root() / "site", rivals.pick_season(out["seasons"]), config.CONFIG_DIR / "rivals.json")
    pv = _guarded("the Season 1 preview could not be built ({e})", preview, s1)
    if pv:
        store.write_site("preview.json", pv)   # the Season 1 preview screen (#preview) and the family card read it
    bt = _backtest()
    if bt:
        store.write_site("backtest.json", bt)
    return out


if __name__ == "__main__":
    # Rebuild the dashboard JSON from saved state, keeping the last tick's health report.
    prev = store.root() / "site" / "summary.json"
    last_tick = json.loads(prev.read_text()).get("tick") if prev.exists() else None
    build(last_tick)
    print("site rebuilt")
