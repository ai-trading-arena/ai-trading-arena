"""Insights for each bot's page (owner request, Dec 22): what drove its results and how it is deciding.

Everything here is read from the ledgers, the saved account state, the price history and the bots' real settings.
Nothing changes what a bot does. arena/site.py puts the result in each bot's own detail file (loaded only when its
page opens), so summary.json stays small. Sentences in `decides` and `rules` are shown as written: plain words,
no em dashes.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

from . import calendar as cal
from . import config

# ---------------------------------------------------------------- shared helpers


def _day(t: str) -> str:
    return str(t)[:10]


def _today_et() -> date:
    """Today's New York date (the site is rebuilt in the evening, when the UTC date is already tomorrow)."""
    return datetime.now(cal.ET).date()


def _market_day(t: str) -> str | None:
    """The New York date of an equity point taken on a trading day at or after the 9:30 AM open, else None.
    Off-hours ticks write a point every 30 minutes at night and on weekends; those don't make a day "today"."""
    try:
        dt = datetime.fromisoformat(str(t))
    except ValueError:
        return None
    dt = dt.replace(tzinfo=cal.ET) if dt.tzinfo is None else dt.astimezone(cal.ET)
    if cal.is_trading_day(dt.date()) and dt.time() >= time(9, 30):
        return dt.date().isoformat()
    return None


def _last_market_day(equity: list[dict]) -> str:
    """The last trading day with a point after the open; the last point's date when there is none yet."""
    for p in reversed(equity):
        d = _market_day(p["t"])
        if d:
            return d
    return _day(equity[-1]["t"])


def _qty(lots: list[dict]) -> float:
    return sum(l["qty"] for l in lots)


def _payout(t: dict) -> bool:
    """A cash payout row (dividend) in the trades ledger: not a trade, no change in shares."""
    return str(t.get("side", "")).upper() == "DIVIDEND"


def _signed(t: dict) -> tuple[float, float]:
    """(change in quantity, cash paid out) for one stock-style trade; a sale pays cash in, so it is negative. A cash
    payout pays cash in and leaves the shares alone, so it counts toward that holding's gain."""
    q, px, fee = float(t.get("qty", 0)), float(t.get("price", 0)), float(t.get("fees", 0) or 0)
    if _payout(t):
        return 0.0, -q * px   # a short's owed payout has a negative quantity: cash paid out
    if str(t.get("side", "")).upper() in ("BUY", "COVER"):   # COVER: a League short bought back (Dec 24)
        return q, q * px + fee
    return -q, -(q * px - fee)   # SELL, EXPIRE, or SHORT (borrowed shares sold)


def held_qty(st: dict) -> dict[str, float]:
    """Shares held per symbol, negative for a League short."""
    out = {s: _qty(l) for s, l in (st.get("lots") or {}).items()}
    for s, l in (st.get("shorts") or {}).items():
        out[s] = out.get(s, 0.0) - _qty(l)
    return out


def _history_file(s: str):
    return config.HISTORY_DIR / f"{s.replace('^', '_')}.csv"


def _panel_closes(syms: list[str]):
    """The tick's loaded panel (tickctx.using_panel) and the symbols of `syms` that have a history file, when the
    panel holds exactly what _closes would read from those files; else (None, None). The panel's columns for
    load_panel's default symbols come from the same CSVs on the SPY calendar, so the closes are the same numbers;
    a panel built any other way (rows not in date order, a missing SPY close) is not used."""
    from . import tickctx
    panel = tickctx.panel()
    if panel is None:
        return None, None
    present = [s for s in dict.fromkeys(syms) if _history_file(s).exists()]
    default = set(config.universe()) | {"^VIX"}
    c = panel.close
    if (any(s not in default or s not in c.columns for s in present) or "SPY" not in c.columns
            or not c.index.is_unique or not c.index.is_monotonic_increasing):
        return None, None
    return panel, present


def _closes(syms: list[str]):
    """Daily closes from data/history for these symbols (missing files are skipped); None when SPY is missing.
    Inside a tick's site build, read from the tick's panel instead of the files (performance scan P7, Dec 24)."""
    import pandas as pd
    panel, present = _panel_closes(syms)
    if panel is not None:
        if "SPY" not in present:
            return None
        c = panel.close
        return c.loc[c["SPY"].notna().to_numpy(), present]
    cols = {}
    for s in syms:
        f = _history_file(s)
        if f.exists():
            c = pd.read_csv(f, index_col=0, parse_dates=True)["Close"].dropna()
            cols[s] = c[~c.index.duplicated()]
    if "SPY" not in cols:
        return None
    df = pd.concat(cols, axis=1, sort=True)
    return df[df.index.isin(cols["SPY"].index)]


def _prev_close(syms: list[str], before: str) -> dict:
    """Each symbol's close on the last trading day before `before` (YYYY-MM-DD), if that day is recent."""
    df = _closes(sorted(set(syms) | {"SPY"}))
    if df is None:
        return {}
    df = df[df.index < before]
    if df.empty or (date.fromisoformat(before) - df.index[-1].date()).days > 6:
        return {}
    row = df.iloc[-1]
    return {s: float(v) for s, v in row.items() if v == v}


# ---------------------------------------------------------------- stock, fund, option and crypto accounts


def symbol_gains(st: dict) -> list[dict]:
    """Gain per symbol since the start: realized (sold) plus unrealized (still held), best first."""
    out: dict[str, dict] = {}
    for r in st.get("realized", []):
        g = out.setdefault(r["sym"], {"sym": r["sym"], "gain": 0.0, "open": False})
        g["gain"] += float(r.get("gain", 0))
    for sym, lots in (st.get("lots") or {}).items():
        q = _qty(lots)
        if abs(q) < 1e-9:
            continue
        cost = sum(l["qty"] * l["cost"] for l in lots)
        g = out.setdefault(sym, {"sym": sym, "gain": 0.0, "open": False})
        g["gain"] += q * float(st.get("last_prices", {}).get(sym, 0)) - cost
        g["open"] = True
    for sym, lots in (st.get("shorts") or {}).items():   # a short gains what it sold for minus the buy-back price
        q = _qty(lots)
        if q < 1e-9:
            continue
        g = out.setdefault(sym, {"sym": sym, "gain": 0.0, "open": False})
        g["gain"] += sum(l["qty"] * l["price"] for l in lots) - q * float(st.get("last_prices", {}).get(sym, 0))
        g["open"] = True
    rows = [{**g, "gain": round(g["gain"], 2)} for g in out.values()]
    return sorted(rows, key=lambda g: -g["gain"])


def contributions(st: dict, trades: list[dict], equity: list[dict], since: str, prev_px: dict,
                  start_cash: float) -> dict | None:
    """What moved the account's value (before tax) from the last close before `since` to now, per holding.

    For each symbol: value now - value at the start - money put in since (buys minus sales, fees included), so a
    holding bought today counts only its move after the purchase. Prices at the start come from the nightly price
    history. A holding with no price there (an option) gets what is left of the total, when it is the only one."""
    after = [p for p in equity if _day(p["t"]) >= since]
    if not after:
        return None
    before = [p for p in equity if _day(p["t"]) < since]
    start_eq = before[-1]["equity"] if before else start_cash
    total = after[-1]["equity"] - start_eq
    last = st.get("last_prices") or {}
    flows: dict[str, list[float]] = {}
    for t in trades:
        if _day(t.get("time", "")) >= since:
            dq, cash = _signed(t)
            f = flows.setdefault(t["sym"], [0.0, 0.0])
            f[0] += dq
            f[1] += cash
    held = held_qty(st)
    syms = {s for s, q in held.items() if abs(q) > 1e-9} | set(flows)
    rows, unknown = [], []
    for s in syms:
        q_now = held.get(s, 0.0)
        dq, cash = flows.get(s, [0.0, 0.0])
        q0 = q_now - dq
        if abs(q0) > 1e-6 and s not in prev_px:
            unknown.append(s)
            continue
        pnl = q_now * float(last.get(s, 0)) - (q0 * prev_px[s] if abs(q0) > 1e-6 else 0.0) - cash
        rows.append({"sym": s, "pnl": round(pnl, 2)})
    other = total - sum(r["pnl"] for r in rows)
    if len(unknown) == 1:
        rows.append({"sym": unknown[0], "pnl": round(other, 2)})
        other = 0.0
    rows = [r for r in rows if abs(r["pnl"]) >= 1]
    rows.sort(key=lambda r: -abs(r["pnl"]))
    return {"since": since, "total": round(total, 2), "rows": rows[:5],
            "other": round(other, 2) if abs(other) >= 1 else 0.0}


def trade_extremes(realized: list[dict]) -> dict:
    """Its biggest single winning and losing sale (a sale can close part of a holding). Cash payouts are not sales."""
    out = {}
    realized = [r for r in realized if r.get("kind") not in ("payout", "short_payout")]
    if realized:
        best = max(realized, key=lambda r: r.get("gain", 0))
        worst = min(realized, key=lambda r: r.get("gain", 0))
        if best.get("gain", 0) > 0:
            out["best"] = {"sym": best["sym"], "gain": round(best["gain"], 2), "date": best.get("date")}
        if worst.get("gain", 0) < 0:
            out["worst"] = {"sym": worst["sym"], "gain": round(worst["gain"], 2), "date": worst.get("date")}
    return out


def hold_days(trades: list[dict], lots: dict, today: str) -> dict:
    """How long it holds: days between buying and selling (first bought, first sold), weighted by dollars, and the
    average age of what it holds now."""
    queues: dict[str, list[list]] = {}
    closed_d, closed_w = 0.0, 0.0
    n_sales = 0
    for t in sorted((t for t in trades if not _payout(t)), key=lambda t: t.get("time", "")):
        d, q = date.fromisoformat(_day(t["time"])), float(t.get("qty", 0))
        if str(t.get("side", "")).upper() == "BUY":
            queues.setdefault(t["sym"], []).append([d, q, float(t.get("price", 0))])
            continue
        n_sales += 1
        qu = queues.get(t["sym"], [])
        while q > 1e-9 and qu:
            take = min(q, qu[0][1])
            w = take * qu[0][2] or take     # dollars paid (an expired option's sale price is 0)
            closed_d += (d - qu[0][0]).days * w
            closed_w += w
            qu[0][1] -= take
            q -= take
            if qu[0][1] <= 1e-9:
                qu.pop(0)
    out = {"sales": n_sales}
    if closed_w:
        out["sold_after_days"] = round(closed_d / closed_w, 1)
    td, ages, wts = date.fromisoformat(today), 0.0, 0.0
    for lst in lots.values():
        for l in lst:
            w = abs(l["qty"] * l["cost"])
            ages += (td - date.fromisoformat(_day(l.get("date", today)))).days * w
            wts += w
    if wts:
        out["held_for_days"] = round(ages / wts, 1)
    return out


def trade_pace(trades: list[dict], equity: list[dict]) -> dict:
    """Trades, trading days it has run (nights, weekends and holidays don't count) and days it traded."""
    days = {d for d in (_market_day(p["t"]) for p in equity) if d}
    trades = [t for t in trades if not _payout(t)]
    busy = sorted({_day(t["time"]) for t in trades})
    return {"trades": len(trades), "days": len(days), "trade_days": len(busy)}


# ---------------------------------------------------------------- how each bot is deciding (plain sentences)


def _pct(x: float, d: int = 0) -> str:
    return f"{'+' if x > 0 else ''}{x * 100:.{d}f}%"


def _money(x: float) -> str:
    return f"${x:,.0f}" if abs(x) >= 10 else f"${x:,.2f}"


def _md(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%b} {d.day}"


def _names(syms: list[str]) -> str:
    syms = list(syms)
    if len(syms) <= 1:
        return "".join(syms)
    return ", ".join(syms[:-1]) + " and " + syms[-1]


def _panel(syms: list[str]):
    from .data import Panel
    syms = sorted(set(syms))
    c = _closes(syms)
    if c is None or len(c) < 60:
        return None
    tick, present = _panel_closes(syms)
    if (tick is not None and len(c) == len(tick.dates)
            and all((s in present) == (s in tick.close.columns) for s in syms)):
        # Every row and every asked-for symbol is in the tick's panel: use it whole, so features() comes from the
        # panel's memo (the bot's own trade computed the same signals this tick). Signals are per column, and the
        # momentum lines read only these symbols, so the numbers are the same.
        return tick
    return Panel(open=c, high=c, low=c, close=c, volume=c)


def _momentum_lines(p: dict, label: str) -> list[str]:
    """Tempo and Moonshot: the trend signal and the momentum ranking it is reading, from the last close."""
    import numpy as np
    from .strategies import features
    panel = _panel(list(set(p["risk_on_pool"]) | set(p["risk_off_pool"]) | {"QQQ", "SPY", "^VIX"}))
    if panel is None:
        return []
    f = features(panel, p)
    i = len(panel.dates) - 1
    risk_on = bool(f["regime"].iloc[i])
    mom, above = f["mom"].iloc[i], f["above"].iloc[i]
    pool = p["risk_on_pool"] if risk_on else p["risk_off_pool"]
    ok = [s for s in pool if s in mom.index and np.isfinite(mom[s]) and s != "BIL" and mom[s] > 0 and bool(above[s])]
    ok.sort(key=lambda s: -mom[s])
    out = []
    c = panel.close
    qqq_ok = bool(c["QQQ"].iloc[i] > c["QQQ"].rolling(p["trend_sma"]).mean().iloc[i])
    if risk_on:
        out.append(f"Market trend signal is on: the Nasdaq-100 is above its {p['trend_sma']}-day average, so it picks from its "
                   f"{len(p['risk_on_pool'])} {label}.")
    else:
        why = (f"the Nasdaq-100 is below its {p['trend_sma']}-day average" if not qqq_ok
               else "the S&P 500 is more than 3% below its 200-day average")
        out.append(f"Market trend signal is off: {why}, so it only picks from its safe list: {_names(p['risk_off_pool'])}.")
    if ok:
        out.append("Top climbers it can pick right now (blended recent climb): "
                   + ", ".join(f"{s} {_pct(float(mom[s]), 1)}" for s in ok[:4]) + ".")
    else:
        out.append("None of those is both climbing and above its trend line right now, so it waits in T-bills (BIL).")
    left = [s for s in pool if s in mom.index and np.isfinite(mom[s]) and s != "BIL" and s not in ok]
    if left:
        out.append(f"Skipped because they are falling or below their trend line: {_names(left[:6])}{' and more' if len(left) > 6 else ''}.")
    return out


def _steady(p: dict, st: dict, pos: dict) -> list[str]:
    return _momentum_lines(p, "growth funds")


# ---------------------------------------------------------------- Claude's Pick diary (P-20261222-1)


def _next_trading_day(d: date) -> date:
    d += timedelta(days=1)
    while not cal.is_trading_day(d):
        d += timedelta(days=1)
    return d


def day_move(equity: list[dict], day: date, start_cash: float, now: datetime | None = None) -> float | None:
    """After-tax change on one trading day: from the last point before its 9:30 AM open (the starting cash when the
    race began that day) to its last point by 30 minutes after the close. None while the day isn't over, when it
    has no points, or when the race began after it."""
    now = (now or datetime.now(cal.ET)).astimezone(cal.ET)
    close = datetime.combine(day, cal.close_time(day), cal.ET)
    if now < close or not equity:
        return None
    opening = datetime.combine(day, time(9, 30), cal.ET)
    pts = [(_et(q["t"]), float(q.get("after_tax", q.get("equity", 0)))) for q in equity]
    before = [v for t, v in pts if t < opening]
    during = [v for t, v in pts if opening <= t <= close + timedelta(minutes=30)]
    if not during:
        return None
    if before:
        base = before[-1]
    elif min(t for t, _ in pts).date() == day:
        base = float(start_cash)
    else:
        return None
    return round(during[-1] / base - 1, 5) if base else None


def pick_diary(pick: dict, equity: list[dict], start_cash: float, bench: list[dict] | None = None,
               now: datetime | None = None, limit: int = 60) -> list[dict]:
    """Claude's Pick diary: one entry per nightly pick, newest first, with the mix, the reason and how the bot (and
    the S&P 500) did the next trading day, from the equity ledgers. Picks made before the race began are left out."""
    seen, rows = set(), []
    for e in [pick, *reversed(pick.get("history") or [])]:
        d = e.get("as_of") if isinstance(e, dict) else None
        if not d or d in seen or not isinstance(e.get("targets"), dict):
            continue
        seen.add(d)
        rows.append(e)
    rows.sort(key=lambda e: e["as_of"], reverse=True)
    first = min((_et(q["t"]).date() for q in equity), default=None)
    out = []
    for e in rows[:limit]:
        nxt = _next_trading_day(date.fromisoformat(e["as_of"]))
        if first and nxt < first:
            continue
        row = {"d": e["as_of"], "w": {k: round(float(v), 4) for k, v in e["targets"].items() if float(v) > 0},
               "why": str(e.get("reasoning", "")), "day": nxt.isoformat(), "chg": day_move(equity, nxt, start_cash, now)}
        if bench:
            row["sp"] = day_move(bench, nxt, start_cash, now)
        out.append(row)
    return out


# ---------------------------------------------------------------- Moonshot's options bet (P-20261222-2)


def _et(t: str) -> datetime:
    dt = datetime.fromisoformat(str(t))
    return dt.replace(tzinfo=cal.ET) if dt.tzinfo is None else dt.astimezone(cal.ET)


def option_bets(p: dict, trades: list[dict], equity: list[dict], start_cash: float, goal: float | None) -> list[tuple[dict, float, float]]:
    """(trade, rule's share, share spent) for each call option Moonshot bought. The rule's share is
    strategies.bold_fraction (the formula the trading step uses) at the after-tax value just before the buy (the
    starting cash before the first point); the share spent is what the buy cost over the account's value then,
    which is lower when the account's borrowing limit scaled the whole mix down."""
    from .options import is_option
    from .strategies import bold_fraction
    o = p.get("options") or {}
    if not (o.get("bold") and goal):
        return []
    pts = sorted(((_et(q["t"]), float(q.get("after_tax", q.get("equity", 0))), float(q.get("equity", q.get("after_tax", 0))))
                  for q in equity), key=lambda x: x[0])
    out, j, val, eq = [], 0, float(start_cash), float(start_cash)
    buys = [t for t in trades if str(t.get("side", "")).upper() == "BUY" and is_option(t.get("sym", ""))]
    for t in sorted(buys, key=lambda t: _et(t["time"])):
        when = _et(t["time"])
        while j < len(pts) and pts[j][0] < when:
            _, val, eq = pts[j]
            j += 1
        f = bold_fraction(o, val, goal)
        if f is not None:
            spent = float(t.get("qty", 0)) * float(t.get("price", 0)) / eq if eq > 0 else f
            if when.date().isoformat() < BOLD_SINCE:
                # Bought under the old fixed share (bold sizing started Dec 22, 2026): report what it spent, not a
                # bold-play share it wasn't using (research/02, Dec 23 check).
                out.append(({**t, "_pre_bold": True}, round(spent, 4), round(spent, 4)))
            else:
                out.append((t, round(f, 4), round(spent, 4)))
    return out


BOLD_SINCE = "2026-12-22"   # Moonshot's bold-play sizing started with the Dec 22 nightly (commit 1f0c429)


def pre_bold_words(spent: float, short: bool = False) -> str:
    """An option bought before bold sizing began: its fixed share then, and what happens from the next swap."""
    pct = f"{spent * 100:.0f}%"
    if short:
        return f"Options bet: {pct} of its money (its fixed share before bold play started on Dec 22)."
    return (f"Options bet: {pct} of its money when it bought this option, its fixed share before bold play started "
            f"on Dec 22. From its next swap the bet follows how far it is from its goal.")


def bet_words(frac: float, goal: float, low: float, short: bool = False, lead: str = "Options bet", when: str = "",
              spent: float | None = None) -> str:
    """Moonshot's options bet in plain words. `short` is the Latest moves line; the long form is its profile's."""
    pct = f"{frac * 100:.0f}%"
    if frac <= low + 0.005:
        why, brief = f"it's close to its {_money(goal)} goal, so this is its smallest bet", "close to the goal, so it bets the least"
    elif frac >= 0.5:
        why, brief = f"it's far from its {_money(goal)} goal", "far from the goal, so it bets big"
    else:
        why, brief = f"it's getting closer to its {_money(goal)} goal", "closer to the goal, so it bets less"
    cut = (f" It spent {spent * 100:.0f}%: its limit on borrowed money trimmed the whole mix."
           if spent is not None and frac - spent >= 0.03 else "")
    if short:
        return f"Options bet: {pct} of its money ({brief}).{cut}"
    return f"{lead}: {pct} of its money{when}, because {why}; the bet shrinks as it gets closer, never under {low * 100:.0f}%.{cut}"


def _bet_line(p: dict, st: dict, goal: float | None, bets: list[tuple[dict, float]], now_value: float | None = None) -> str | None:
    """The bet at its latest option buy, or what it would bet now when it holds none (P-20261222-2)."""
    from .strategies import bold_fraction
    o = p.get("options") or {}
    b = o.get("bold")
    if not (b and goal):
        return None
    low = b.get("min", 0.1)
    held = any(" " in s for s in (st.get("lots") or {}))
    if held and bets:
        t, f, spent = bets[-1]
        if t.get("_pre_bold"):
            return pre_bold_words(spent)
        return bet_words(f, goal, low, when=f" when it bought this option on {_md(_day(t['time']))}", spent=spent)
    f = bold_fraction(o, now_value or _equity(st), goal)
    return None if f is None else bet_words(f, goal, low, lead="Next options bet")


def _moonshot(p: dict, st: dict, pos: dict, bet: str | None = None) -> list[str]:
    from . import options as opt
    out = []
    eq = _equity(st)
    for sym, q in pos.items():
        if not opt.is_option(sym):
            continue
        u, exp, kind, k = opt.parse(sym)
        s_px = float(st["last_prices"].get(u, 0))
        days = (exp - _today_et()).days
        val = q * float(st["last_prices"].get(sym, 0))
        if s_px:
            need = k / s_px - 1
            out.append(f"Its {u} call option pays off only above ${k:g} at expiry. {u} is at {_money(s_px)} now, so it needs to "
                       + (f"climb {need * 100:.0f}% in {days} days (it expires {exp:%b} {exp.day})." if need > 0 else
                          f"stay above ${k:g} for {days} more days (it is already {-need * 100:.0f}% above).")
                       + (f" That option is {val / eq * 100:.0f}% of the account now." if eq else ""))
    if not out:
        out.append("No call option right now. It buys one on its strongest climber when it next swaps.")
    if bet:
        out[-1] += " " + bet
    return out + _momentum_lines(p, "fast movers")[:2]


def _equity(st: dict) -> float:
    lp = st.get("last_prices", {})
    return float(st.get("cash", 0)) + sum(q * float(lp.get(s, 0)) for s, q in held_qty(st).items())


def _aggressive(p: dict, st: dict, pos: dict) -> list[str]:
    import numpy as np
    from .strategies import _rsi
    c = _closes(list(p["pool"]) + ["SPY"])
    if c is None or len(c) < p.get("trend_sma", 200):
        return []
    c = c[[s for s in p["pool"] if s in c.columns]]
    rsi = _rsi(c, p.get("rsi_n", 2)).iloc[-1]
    trend = c.rolling(p.get("trend_sma", 200)).mean().iloc[-1]
    last = c.iloc[-1]
    up = [s for s in c.columns if np.isfinite(trend[s]) and last[s] > trend[s]]
    down = [s for s in c.columns if s not in up]
    out = [f"It buys a 3x fund only after a sharp 2-day drop (its 2-day RSI, a 0 to 100 dip gauge, falls under "
           f"{p.get('entry_rsi', 10)}) while the fund is still above its {p.get('trend_sma', 200)}-day average."]
    swings = [s for s in pos if s in p["pool"]]
    if swings:
        out.append(f"Open swing trades: {_names(swings)}. Each one sells on the bounce (RSI over {p.get('exit_rsi', 70)} or a close "
                   f"above its {p.get('exit_sma', 5)}-day average) or after {p.get('max_hold', 10)} trading days.")
    near = sorted((s for s in up if s not in swings and np.isfinite(rsi[s])), key=lambda s: rsi[s])
    if near:
        out.append("Closest to a buy signal: " + ", ".join(f"{s} (RSI {rsi[s]:.0f})" for s in near[:3])
                   + f". It needs under {p.get('entry_rsi', 10)}.")
    if down:
        out.append(f"Below their long trend, so off its list for now: {_names(down)}.")
    if p.get("idle") and p["idle"] in pos:
        out.append(f"While it waits, spare money sits in {p['idle']} (the Nasdaq-100).")
    return out


def _cautious(p: dict, st: dict, pos: dict) -> list[str]:
    import numpy as np
    assets = [a for a in p["assets"]]
    c = _closes(assets + ["SPY"])
    n = p.get("trend_sma", 200)
    if c is None or len(c) < n:
        return []
    c = c[[a for a in assets if a in c.columns]]
    sma = c.rolling(n).mean().iloc[-1]
    last = c.iloc[-1]
    ok = [a for a in c.columns if a != "BIL" and np.isfinite(sma[a]) and last[a] > sma[a]]
    no = [a for a in c.columns if a != "BIL" and a not in ok]
    out = [f"It holds every fund that is above its {n}-day average, sized so each one adds the same amount of bumpiness."]
    if ok:
        out.append(f"Above the line now (it can hold these): {_names(ok)}.")
    if no:
        out.append(f"Below the line (left out, that money waits in T-bills): {_names(no)}.")
    if p.get("max_weight"):
        out.append(f"No single fund may be more than {p['max_weight'] * 100:.0f}% of the account, and it re-checks the mix "
                   f"{'every week' if p.get('refresh') == 'weekly' else 'every month'}.")
    return out


def _whale(p: dict, st: dict, pos: dict) -> list[str]:
    fb = p.get("fallback")
    eq = _equity(st)
    lp = st.get("last_prices", {})
    picks = [s for s in pos if s != fb]
    filler = pos.get(fb, 0) * float(lp.get(fb, 0)) / eq if fb and eq else 0
    out = [f"It follows insider clusters: {p.get('min_insiders', 2)} or more company bosses buying their own stock, "
           f"{_money(p.get('min_usd', 1e6))} or more in total, within {p.get('lookback_days', 30)} days. It picks new ones "
           f"on the first trading day of each month, up to {p.get('top_n', 8)}."]
    if picks:
        out.append(f"Following now: {_names(picks)}.")
    else:
        out.append("No company met that bar when it last picked, so it is not following any cluster yet.")
    if fb and filler > 0.005:
        out.append(f"{filler * 100:.0f}% of its money waits in the S&P 500 ({fb}) for empty slots.")
    clusters = _clusters(p, picks)
    if clusters:
        out.append("Insider buying behind its picks: " + "; ".join(clusters) + ".")
    return out


def _clusters(p: dict, picks: list[str]) -> list[str]:
    """Insider buying in the last lookback window for the stocks it follows (only when the data is downloaded)."""
    if not picks:
        return []
    try:
        import pandas as pd
        from .strategies import insider_purchases
        df = insider_purchases()
    except (FileNotFoundError, OSError, ValueError, KeyError):
        return []
    win = df[(df["filed"] > pd.Timestamp(date.today()) - pd.Timedelta(days=p.get("lookback_days", 30))) & df["ticker"].isin(picks)]
    g = win.groupby("ticker").agg(n=("owner", "nunique"), usd=("value", "sum"))
    return [f"{t}: {int(r.n)} insiders, {_money(float(r.usd))}" for t, r in g.sort_values("usd", ascending=False).iterrows()]


def _claude(p: dict, st: dict, pos: dict) -> list[str]:
    try:
        from . import claude_pick
        pk = claude_pick.load()
    except (OSError, ValueError, KeyError, TypeError):
        return []
    tg = pk.get("targets") or {}
    out = []
    if tg:
        top = max(tg, key=tg.get)
        out.append(f"Its plan of {_md(pk['as_of'])}: {len(tg)} holdings, biggest {top} at {tg[top] * 100:.0f}%. "
                   f"{100 - sum(tg.values()) * 100:.0f}% stays in cash." if sum(tg.values()) < 0.995 else
                   f"Its plan of {_md(pk['as_of'])}: {len(tg)} holdings, biggest {top} at {tg[top] * 100:.0f}%.")
    prev = next((h for h in reversed(pk.get("history") or []) if h.get("as_of") != pk.get("as_of")), None)
    if prev and tg:
        pt = prev.get("targets") or {}
        add = [s for s in tg if s not in pt]
        drop = [s for s in pt if s not in tg]
        moved = [s for s in tg if s in pt and abs(tg[s] - pt[s]) >= 0.01]
        if not (add or drop or moved):
            out.append(f"No change from its {_md(prev['as_of'])} plan.")
        else:
            bits = ([f"added {_names(add)}"] if add else []) + ([f"dropped {_names(drop)}"] if drop else []) \
                + ([f"resized {_names(moved)}"] if moved else [])
            out.append(f"Since its {_md(prev['as_of'])} plan it {', '.join(bits)}.")
    out.append(f"No fixed rules: Claude rereads the market each night. A plan older than {p.get('stale_days', 5)} days means it just holds.")
    return out


def _sp500(p: dict, st: dict, pos: dict, trades: list[dict]) -> list[str]:
    buy = next((t for t in trades if str(t.get("side", "")).upper() == "BUY"), None)
    now = float(st.get("last_prices", {}).get("SPY", 0))
    if not buy or not now:
        return []
    d = date.fromisoformat(_day(buy["time"]))
    return [f"It bought the S&P 500 fund (SPY) once, on {d:%b} {d.day} at {_money(buy['price'])} a share, and never trades again. "
            f"SPY is at {_money(now)} now ({_pct(now / buy['price'] - 1, 1)}).",
            "Every other bot is measured against this line: if a bot can't beat it, its trading isn't helping."]


def _recipe(p: dict, st: dict, pos: dict) -> list[str]:
    """A League player's borrowing, shorts, options and margin calls in plain words (owner decision Dec 24)."""
    out = []
    lp = st.get("last_prices") or {}
    short_v = sum(-q * float(lp.get(s, 0)) for s, q in pos.items() if q < 0)
    loan = max(0.0, short_v - float(st.get("cash", 0)))
    if loan > 1:
        rate = config.arena()["margin"]["annual_rate"]
        out.append(f"It is borrowing {_money(loan)} on margin, at {rate:.2%} a year "
                   f"(about {_money(loan * rate / 12)} a month in interest at this size).")
    for s, q in sorted(pos.items()):
        if q < 0:
            out.append(f"It owes {-q:,.0f} shares of {s} (a short worth {_money(-q * float(lp.get(s, 0)))} now): "
                       f"it gains if {s} falls and loses if it rises, with no limit on the loss.")
        elif " " in s:
            u, exp, kind, k = s.split(" ")
            out.append(f"It holds a {u} {'call' if kind == 'C' else 'put'} option with a ${float(k):g} strike that ends "
                       f"{_md(exp)}: it pays off only if {u} is {'above' if kind == 'C' else 'below'} ${float(k):g} then, "
                       "and can expire worthless.")
    if st.get("margin_calls"):
        n = st["margin_calls"]
        out.append(f"It has had {n} margin call{'s' if n != 1 else ''}: the broker forced sales (or bought back "
                   "shorts) because the account fell too far for what it borrowed.")
    return out


_EVERY = {"daily": "every trading day", "weekly": "every week", "monthly": "every month", "quarterly": "every quarter"}


def _mix(p: dict, st: dict, pos: dict) -> list[str]:
    """A Claude-owned bot that holds a set mix (Distortion, started from the owner's recipe, Jan 1): the mix, how
    often it is put back, and how far each piece has drifted since."""
    hold = {s: float(w) for s, w in (p.get("holdings") or {}).items() if float(w)}
    if not hold:
        return []
    when = _EVERY.get(str(p.get("rebalance", "")).lower(), "on a schedule")
    mix = ", ".join(f"{w * 100:.0f}% {s}" for s, w in sorted(hold.items(), key=lambda kv: (-kv[1], kv[0])))
    out = [f"It keeps a set mix ({mix}) and puts it back to those shares {when}: it sells some of whatever grew past "
           "its share and buys more of whatever shrank."]
    eq, lp = _equity(st), st.get("last_prices") or {}
    if eq > 0 and pos:
        now = {s: q * float(lp.get(s, 0)) / eq for s, q in pos.items()}
        drift = sorted(((s, now.get(s, 0.0) - w) for s, w in hold.items()), key=lambda kv: -abs(kv[1]))
        big = [(s, d) for s, d in drift if abs(d) >= 0.01]
        if big:
            out.append("Since the last tune-up: " + ", ".join(f"{s} is {abs(d) * 100:.0f} points {'over' if d > 0 else 'under'} its share"
                                                              for s, d in big[:3]) + ".")
    return out + _recipe(p, st, pos)


def decides(strategy: str, p: dict, st: dict, trades: list[dict], bet: str | None = None) -> list[str]:
    pos = {s: q for s, q in held_qty(st).items() if abs(q) > 1e-9}
    fn = {"steady": _steady, "aggressive": _aggressive, "cautious": _cautious,
          "whale": _whale, "claude": _claude, "recipe": _recipe}.get(strategy)
    if fn is None and p.get("type") == "recipe":
        fn = _mix
    try:
        if strategy == "sp500":
            return _sp500(p, st, pos, trades)
        if strategy == "moonshot":
            return _moonshot(p, st, pos, bet)
        return fn(p, st, pos) if fn else []
    except (OSError, ValueError, KeyError, TypeError, IndexError, ZeroDivisionError):
        return []      # an insight never stops the site from building


def stock_insights(strategy: str, p: dict, st: dict, trades: list[dict], equity: list[dict], start_cash: float,
                   goal: float | None = None) -> dict:
    """Every stock-style bot: best and worst holdings, what moved it today and this week, trade extremes, pace."""
    out: dict = {"kind": "stocks"}
    gains = symbol_gains(st)
    if gains:
        out["best"] = [g for g in gains if g["gain"] >= 1][:3]
        out["worst"] = [g for g in gains[::-1] if g["gain"] <= -1][:3]
    if equity:
        today = _last_market_day(equity)
        monday = (date.fromisoformat(today) - timedelta(days=date.fromisoformat(today).weekday())).isoformat()
        syms = sorted({s for s in (st.get("lots") or {})} | {t["sym"] for t in trades if _day(t["time"]) >= monday})
        plain = [s for s in syms if " " not in s]
        for key, since in (("today", today), ("week", monday)):
            if key == "week" and since == today:
                continue
            c = contributions(st, trades, equity, since, _prev_close(plain, since), start_cash)
            if c and (c["rows"] or c["total"]):
                out[key] = c
        if out.get("week") and out.get("today") and out["week"]["total"] == out["today"]["total"]:
            out.pop("week")
        out["hold"] = hold_days(trades, st.get("lots") or {}, _day(equity[-1]["t"]))
    out["trades"] = trade_extremes(st.get("realized", []))
    out["pace"] = trade_pace(trades, equity)
    paid = [r for r in st.get("realized", []) if r.get("kind") == "payout"]
    if paid:   # cash payouts from funds and stocks it held (owner approved Dec 23)
        by: dict[str, float] = {}
        for r in paid:
            by[r["sym"]] = by.get(r["sym"], 0.0) + float(r.get("gain", 0))
        out["payouts"] = {"total": round(sum(by.values()), 2), "n": len(paid),
                          "by": [{"sym": k, "amount": round(v, 2)} for k, v in sorted(by.items(), key=lambda kv: -kv[1])][:3]}
    bet = None
    if strategy == "moonshot":
        try:
            now = float(equity[-1].get("after_tax", equity[-1].get("equity", 0))) if equity else None
            bet = _bet_line(p, st, goal, option_bets(p, trades, equity, start_cash, goal), now)
        except (ValueError, KeyError, TypeError, ZeroDivisionError):
            bet = None
    lines = decides(strategy, p, st, trades, bet)
    if lines:
        out["decides"] = lines
    return out


# ---------------------------------------------------------------- Crystal Ball (prediction bets)

TOPIC_PREFIXES = [
    ("Sports", ("KXNFL", "KXNBA", "KXNHL", "KXMLB", "KXNCAA", "KXMLS", "KXEPL", "KXUCL", "KXLALIGA", "KXSERIEA", "KXBUNDES",
                "KXUFC", "KXPGA", "KXATP", "KXWTA", "KXF1", "KXNASCAR", "KXWNBA", "KXSOCCER", "KXMVE", "KXBOX", "KXTENNIS",
                "KXGOLF", "KXCFB", "KXCBB", "KXHEISMAN", "KXSUPERBOWL", "KXSB", "KXITF", "KXITA", "KXINDSL",
                "KXCHAMPIONS", "KXEUROPA", "KXLIGUE", "KXCRICKET", "KXDARTS", "KXCHESS")),
    ("Weather", ("KXHIGH", "KXLOW", "KXSNOW", "KXRAIN", "KXTEMP", "KXHURR", "KXTORNADO", "KXWEATHER")),
    ("Economy", ("KXAAAGAS", "KXGAS", "KXCPI", "KXFED", "KXGDP", "KXPAYROLL", "KXJOBLESS", "KXU3", "KXMORTGAGE",
                 "KXINFL", "KXPCE", "KXRATE", "KXUNEMP", "KXEGG")),
    ("Markets", ("KXINX", "KXNASDAQ", "KXBTC", "KXETH", "KXSOL", "KXXRP", "KXDOGE", "KXWTI", "KXOIL", "KXGOLD", "KXUSDJPY", "KXEURUSD")),
    ("Movies, music and TV", ("KXSPOTIFY", "KXNETFLIX", "KXBOXOFFICE", "KXRT", "KXOSCAR", "KXGRAMMY", "KXEMMY",
                              "KXBILLBOARD", "KXTOPSONG", "KXTOPALBUM", "KXGOLDEN", "KXSNL", "KXMOVIE")),
    ("Politics", ("KXTRUMP", "KXSENATE", "KXHOUSE", "KXELECT", "KXPRES", "KXGOV", "KXMAYOR", "KXCONGRESS", "KXSCOTUS", "KXEO")),
    ("Tech and science", ("KXAPPLE", "KXTESLA", "KXSPACEX", "KXAI", "KXOPENAI", "KXLAUNCH", "KXNASA")),
]
TOPIC_WORDS = [
    ("Sports", r"\b(wins?|points?|score[sd]?|game|beat|touchdowns?|goals?|match|championship|playoffs?|bowl|advances?|innings?)\b"),
    ("Weather", r"(temperature|\bsnow|\brain|°|degrees|weather|\bhigh temp|\blow temp)"),
    ("Economy", r"(gas prices?|inflation|\bcpi\b|\bfed\b|interest rate|\bjobs\b|unemployment|\bgdp\b)"),
    ("Markets", r"(bitcoin|ethereum|s&p|nasdaq|\bdow\b|stock|oil price|gold price)"),
]


def topic(ticker: str, title: str = "") -> str:
    """A plain topic for a Kalshi market, from its ticker's series prefix, else from words in its question."""
    t = ticker.upper()
    for name, prefixes in TOPIC_PREFIXES:
        if t.startswith(prefixes):
            return name
    low = title.lower()
    for name, pat in TOPIC_WORDS:
        if re.search(pat, low):
            return name
    return "Other"


def _bet(key: str, title: str, price: float, **extra) -> dict:
    return {"q": title.replace("**", "").strip()[:90], "side": key.rsplit(":", 1)[-1], "odds": round(price, 2), **extra}


def crystal_insights(st: dict, trades: list[dict], r: dict, goal: float | None) -> dict:
    """Crystal Ball: its biggest wins and losses, longshots, open bets that moved most, wins vs the crowd's odds,
    topics, the latest market scan (why markets were skipped) and its picking rules."""
    buys: dict[str, list[float]] = {}     # key -> [contracts, dollars paid before fees]
    title: dict[str, str] = {}
    topics: dict[str, dict] = {}
    for t in trades:
        k = t["sym"]
        title[k] = t.get("title") or title.get(k, k)
        if t.get("side") == "buy":
            b = buys.setdefault(k, [0.0, 0.0])
            b[0] += t["qty"]
            b[1] += t["qty"] * t["price"]
            tp = topics.setdefault(topic(k, title[k]), {"bets": 0, "staked": 0.0, "won": 0, "lost": 0, "net": 0.0})
            tp["bets"] += 1
            tp["staked"] += t["qty"] * t["price"] + (t.get("fees") or 0)
    odds = {k: v[1] / v[0] for k, v in buys.items() if v[0]}
    settled = []
    for t in trades:
        if str(t.get("reason", "")).startswith("settled") and t["sym"] in odds:
            won = t["reason"] == "settled: won"
            settled.append(_bet(t["sym"], title[t["sym"]], odds[t["sym"]], gain=round(t.get("gain", 0), 2), won=won,
                                date=_day(t["time"])))
            tp = topics.setdefault(topic(t["sym"], title[t["sym"]]), {"bets": 0, "staked": 0.0, "won": 0, "lost": 0, "net": 0.0})
            tp["won" if won else "lost"] += 1
            tp["net"] += t.get("gain", 0)
    out: dict = {"kind": "bets"}
    wins = [b for b in settled if b["won"]]
    losses = [b for b in settled if not b["won"]]
    if settled:
        out["record"] = {"n": len(settled), "won": len(wins), "avg_odds": round(sum(b["odds"] for b in settled) / len(settled), 3),
                         "net": round(sum(b["gain"] for b in settled), 2)}
    out["wins"] = sorted(wins, key=lambda b: -b["gain"])[:3]
    out["losses"] = sorted(losses, key=lambda b: b["gain"])[:3]
    out["longshots"] = sorted(wins, key=lambda b: b["odds"])[:3]
    opened = []
    for k, p in (st.get("positions") or {}).items():
        now = st.get("last_prices", {}).get(k)
        paid = odds.get(k, p["cost"] / p["qty"] if p.get("qty") else 0)
        if now is None:
            continue
        opened.append(_bet(k, p.get("title", k), paid, now=round(now, 2), worth=round(p["qty"] * now, 2),
                           change=round((now - paid) * p["qty"], 2), close=p.get("close_time")))
    out["movers"] = sorted((b for b in opened if abs(b["now"] - b["odds"]) >= 0.02), key=lambda b: -abs(b["now"] - b["odds"]))[:3]
    out["risky"] = sorted(opened, key=lambda b: b["now"])[:3]
    out["topics"] = sorted(({"topic": k, **{kk: round(vv, 2) if isinstance(vv, float) else vv for kk, vv in v.items()}}
                            for k, v in topics.items()), key=lambda x: -x["bets"])
    if st.get("scan"):
        out["scan"] = st["scan"]
    out["timeline"] = bet_timeline(st, trades)
    big = big_game(st, game_shares(st))
    if big:
        out["big_game"] = big
    out["rules"] = crystal_rules(r, goal)
    return out


def bet_timeline(st: dict, trades: list[dict], limit: int = 40) -> list[dict]:
    """One row per bet, newest last: when it was placed, when it was decided (or when its question closes, if still
    open), the stake and how it ended. For the bet timeline that replaces Crystal Ball's holdings-over-time bars."""
    rows: dict[str, dict] = {}
    for t in trades:
        k = t["sym"]
        if t.get("side") == "buy":
            b = rows.setdefault(k, {"q": str(t.get("title") or k).replace("**", "").strip()[:90], "side": k.rsplit(":", 1)[-1],
                                    "start": t["time"], "stake": 0.0, "status": "open"})
            b["stake"] += t["qty"] * t["price"] + (t.get("fees") or 0)
        elif str(t.get("reason", "")).startswith("settled") and k in rows:
            rows[k].update(end=t["time"], status="won" if t["reason"] == "settled: won" else "lost", gain=round(t.get("gain", 0), 2))
    for k, b in rows.items():
        if b["status"] == "open":
            p = (st.get("positions") or {}).get(k)
            if not p:
                b["status"] = "gone"
            elif p.get("close_time"):
                b["close"] = p["close_time"]
        b["stake"] = round(b["stake"], 2)
    out = [b for b in rows.values() if b["status"] != "gone"]
    return sorted(out, key=lambda b: b["start"])[-limit:]


# P-20261223-2: the Insights box notes when one game or event holds more than this share of Crystal Ball's money.
# Its own plain-words threshold, not the trading cap (config/prediction_markets.json max_share_per_event).
BIG_GAME_SHARE = 0.25


def game_shares(st: dict, equity: float | None = None) -> dict[str, dict]:
    """How much of Crystal Ball's money rides on each open bet's game: the stake (cost) of every open bet on that game
    or event (predict.event_key), over the account's value at the latest update. Keyed by market, so every bet on one
    game carries the game's total. `is_game` says the key is a game (date plus teams) rather than another event."""
    from .predict import event_key
    pos = st.get("positions") or {}
    if equity is None:
        px = st.get("last_prices") or {}
        equity = float(st.get("cash") or 0) + sum(p["qty"] * px.get(k, p["cost"] / p["qty"] if p.get("qty") else 0)
                                                  for k, p in pos.items())
    if not pos or not equity or equity <= 0:
        return {}
    games: dict[str, list] = {}
    for k, p in pos.items():
        g = games.setdefault(event_key(k), [0.0, 0])
        g[0] += float(p.get("cost") or 0)
        g[1] += 1
    out = {}
    for k in pos:
        e = event_key(k)
        out[k] = {"share": round(games[e][0] / equity, 4), "bets": games[e][1],
                  "is_game": "-" not in e and e != k.split(":")[0]}
    return out


def big_game(st: dict, shares: dict[str, dict], limit: float = BIG_GAME_SHARE) -> dict | None:
    """The open game holding the most money, when it is more than `limit` of the account; else None."""
    if not shares:
        return None
    k = max(shares, key=lambda m: shares[m]["share"])
    g = shares[k]
    if g["share"] <= limit:
        return None
    title = str(((st.get("positions") or {}).get(k) or {}).get("title") or k).replace("**", "").strip()[:90]
    return {"share": g["share"], "bets": g["bets"], "is_game": g["is_game"], "q": title}


def crystal_rules(r: dict, goal: float | None) -> list[str]:
    """Its picking rules, one plain sentence each, straight from config/prediction_markets.json."""
    s = r["strategy"]
    band = f"{s['price_low'] * 100:.0f}% and {s['price_high'] * 100:.0f}%"
    in_band = s.get("side", "cheaper") == "in_band"
    caps = (f"never more than {s['max_share_of_volume'] * 100:.0f}% of a market's daily trading or less than "
            f"{_money(s['min_stake'])}.")
    return [
        f"Only questions that end within {s['max_days_to_close']} days, but not in the next {s['min_hours_to_close']} hours.",
        (f"Only questions where one side's odds are between {band}." if in_band
         else f"Only near coin flips: the crowd's odds must be between {band}."),
        f"Only busy markets: buyers and sellers within {s['max_spread'] * 100:.0f}¢ of each other, and at least "
        f"{s['min_volume_24h']:,} contracts traded in the last day.",
        ("It buys the side whose odds are in that range (the cheaper one if both are)." if in_band else
         "It always takes the cheaper side (YES when YES costs 50¢ or less, otherwise NO): the biggest payoff per dollar."),
        (f"Each bet is {s['stake_frac'] * 100:g}% of its account's value, but " + caps
         if s.get("sizing", "bold") == "fixed" else
         "Each bet is sized so that, if all its open bets win, it lands near its "
         + (f"{_money(goal)} goal" if goal else "goal") + ", but " + caps),
        *([f"All its open bets together never hold more than {s['max_open_share'] * 100:.0f}% of its account."]
          if s.get("max_open_share") else []),
        *([f"While its account is worth more than {_money(s['bank_above'])} after tax, it places no new bets."]
          if s.get("bank_above") else []),
        *([f"Once it reaches {_money(goal) if goal else 'its goal'} after tax, it stops placing new bets and lets the open ones finish."]
          if s.get("stop_at_goal") else []),
        f"At most {s['max_positions']} bets open at once, one per question. It looks for new ones from "
        f"{s['decide_after_hour_et'] % 12 or 12} AM to {s.get('scan_until_hour_et', 16) % 12 or 12} PM Eastern.",
        *([f"One bet per game or event: never two markets on the same game (like its winner and its point spread), so it "
           f"can't bet both ways on one game, and never more than {s['max_share_per_event'] * 100:.0f}% of its account on one game."]
          if s.get("max_bets_per_event") == 1 and s.get("max_share_per_event") else []),
        "Never questions about violence, crime or death, whatever the odds.",
    ]


def build(strategy: str, params: dict, st: dict, trades: list[dict], equity: list[dict], start_cash: float,
          goal: float | None) -> dict | None:
    """The insights block for one bot's detail file, or None when it hasn't started."""
    if not st:
        return None
    try:
        if st.get("kind") == "event":
            from . import predict
            return crystal_insights(st, trades, predict.rules(), goal)
        return stock_insights(strategy, params, st, trades, equity, start_cash, goal)
    except (OSError, ValueError, KeyError, TypeError, IndexError, ZeroDivisionError):
        return None
