"""One live tick: real quotes in, simulated trades out.

Run by GitHub Actions every 15 minutes. For every active season and
competitor it:
  1. marks the account to market at live quotes
  2. checks trailing stops and margin
  3. once per trading day (first regular-hours tick after 9:45 ET) asks the
     strategy for target weights, using daily closes through yesterday,
     exactly as the backtest does, and rebalances
  4. appends trades and an equity point to the ledger, saves state
Then rebuilds the dashboard JSON. Crypto keeps trading on weekends/nights;
stocks and ETFs only trade during regular hours.

tick() reads top to bottom: load_states, collect_symbols, fetch_quotes, then per
stock account run_competitor (option_context for Moonshot, step.guard,
plan_for_today, apply_plan, record), _tick_prediction for Crystal Ball, publish.

Blast radius (architecture review M1, Dec 23): each competitor runs inside `_isolated`, so one bot's error skips
only that bot (its last saved state and ledgers stay as they were, with a warning in the run log) and every other
bot still trades and saves. A failed site build keeps the website's last files and still writes the run log. The
whole tick shares one time budget (arena.tickctx) so it finishes well inside the job's timeout. The process exits
non-zero only when nothing could be saved.
"""
from __future__ import annotations

import json
import math
import sys
import time as _time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from . import calendar as cal
from . import config, entries, season as seasons, site, step, store, tickctx
from .backtest import after_tax_value
from .broker import Account
from .data import load_dividends, load_panel, live_quotes, option_chain
from .strategies import band_for, latest_targets

DECISION_TIME = time(9, 45)


def _strategy_targets(panel, params: dict, today=None) -> dict:
    # Whale Watcher picks a new month's stocks on that month's first trading day, before the price history
    # has a bar for it (Dec 23; strategies._insider_latest).
    if today is not None and params.get("type") == "insider":
        from .strategies import _insider_latest
        return _insider_latest(panel, params, today)
    return latest_targets(panel, params)


def _meta(panel, syms) -> dict:
    adv, vol = panel.adv().iloc[-1], panel.vol().iloc[-1]
    out = {}
    for s in syms:
        a, v = adv.get(s, float("nan")), vol.get(s, float("nan"))
        out[s] = {"adv": float(a) if math.isfinite(a) else None, "vol": float(v) if math.isfinite(v) else None}
    return out


def _insider_data_ok() -> bool:
    from .strategies import insider_purchases
    try:
        insider_purchases()
        return True
    except FileNotFoundError:
        return False


def _blind(acct: Account, quotes: dict, share: float = 0.25) -> list[str]:
    """Held symbols (an option's underlying) with no live quote, when they are over `share` of the account's value.
    Trading then would use stale or model prices for much of the book, so the bot holds still for this update
    (price-feed outage test, Dec 21). A small holding that has lost its quote for good (a stock bought out or
    halted) must not freeze the bot for the rest of the season, so below that share it trades as usual."""
    from .options import is_option, parse
    under = lambda k: parse(k)[0] if is_option(k) else k
    missing = sorted({under(k) for k in acct.positions() if under(k) not in quotes})
    if not missing:
        return []
    mv = acct.market_value()
    gross = sum(abs(v) for v in mv.values()) or 1.0
    lost = sum(abs(v) for k, v in mv.items() if under(k) in missing)
    return missing if lost / gross > share else []


def _who(s: dict, cid: str, comp: dict) -> str:
    """How a competitor is named in warnings, which reach public Action logs, the run log and the site:
    League players (roster ids p01, p02 ...) and anyone in a private season by id, bots by name."""
    if not seasons.is_public(s) or seasons.ROSTER_ID.match(cid):
        return cid
    return comp.get("name", cid)


def public_report(rep: dict) -> dict:
    """The tick report with private seasons left out (their season results and options health), for anything
    public: the printed Action log, the run log on the data branch and the site's tick report."""
    public_ids = {s["id"] for s in seasons.all_seasons() if seasons.is_public(s)}
    out = {**rep, "seasons": [r for r in rep.get("seasons", []) if r["id"] in public_ids]}
    if rep.get("options"):
        out["options"] = {k: v for k, v in rep["options"].items() if k.split("/", 1)[0] in public_ids}
        if not out["options"]:
            del out["options"]
    return out


@dataclass
class Tick:
    """What every competitor in one tick shares: the clock, the price panel, live quotes and the report."""
    now: datetime
    regular: bool
    panel: object
    quotes: dict
    tradable: dict
    report: dict
    payouts: dict = field(default_factory=dict)   # {(symbol, ex-date): dollars per share}, the last two weeks'

    @property
    def ts(self) -> str:
        return self.now.isoformat(timespec="seconds")

    @property
    def today(self) -> str:
        return self.now.date().isoformat()


def _pool_syms(p: dict) -> set:
    """Symbols a strategy may rotate into, besides what it already holds."""
    return (set(p.get("risk_on_pool", [])) | set(p.get("risk_off_pool", [])) | set(p.get("assets", []))
            | set(p.get("pool", [])) | ({p["idle"]} if p.get("idle") else set()))


def recent_payouts(today) -> dict:
    """Cash payouts with an ex-date in the last two weeks, up to today, from the nightly's payouts file:
    {(symbol, ex-date): dollars per share}. step.payouts pays each one once (owner approved Dec 23)."""
    lo, hi = (today - timedelta(days=14)).isoformat(), today.isoformat()
    d = load_dividends()
    d = d[(d["date"] >= lo) & (d["date"] <= hi)]
    out: dict = {}
    for day, sym, amt in zip(d["date"], d["symbol"], d["amount"]):
        out[(sym, day)] = out.get((sym, day), 0.0) + float(amt)
    return out


def load_states(active: list) -> dict:
    """Saved state of every competitor in the active seasons, keyed by (season id, competitor id)."""
    return {(s["id"], cid): store.load_state(s["id"], cid) for s in active for cid in seasons.competitors(s)}


def collect_symbols(active: list, panel, states: dict, today=None) -> list:
    """Everything any competitor might touch, for one batched quote request."""
    syms = {"SPY", "BIL"}
    for s in active:
        for cid, comp in seasons.competitors(s).items():
            p = seasons.strategy_params(comp)
            syms |= _pool_syms(p) | set(p.get("holdings", {})) | {leg.get("under") for leg in _legs(p)}
            if p.get("type") in ("insider", "claude_pick"):
                syms |= set(_strategy_targets(panel, p, today))   # this month's whale picks need live quotes too
            st = states[(s["id"], cid)]
            if st and st.get("kind") != "event":
                held = Account(state=st).positions()
                syms |= set(held) | {k.split(" ")[0] for k in held if " " in k and _legs(p)}
    return sorted(x for x in syms if x and " " not in x)


def _legs(p: dict) -> list:
    """A League recipe's option legs (owner decision Dec 24), or []."""
    legs = p.get("option_legs") if p.get("type") == "recipe" else None
    return [leg for leg in legs if isinstance(leg, dict)] if isinstance(legs, list) else []


def fetch_quotes(syms: list, regular: bool, report: dict) -> tuple[dict, dict]:
    """Live quotes for `syms` (warnings for a backup source or missing prices go in the report), and the subset
    that can trade now: everything in regular hours, only crypto outside them."""
    with tickctx.timed("quotes"):   # Alpaca and Yahoo's own shares are "quotes_alpaca" and "quotes_yahoo"
        quotes, src = live_quotes(syms)   # looked up at call time, so tests and the dry run can swap the feed
    report["quote_source"] = src
    if src == "yahoo (backup)":
        report["warnings"].append("Alpaca prices failed, so this update used Yahoo's (about 15 minutes behind) as a backup")
    if not quotes:
        report["warnings"].append("no prices from any source, so nobody traded this update")
    missing = [x for x in syms if x not in quotes]
    if missing:
        report["warnings"].append(f"no quote for {', '.join(missing[:8])}{'...' if len(missing) > 8 else ''}")
    tradable = {k: v for k, v in quotes.items() if regular or config.sym_info(k)["class"] == "crypto"}
    return quotes, tradable


def option_context(t: Tick, s: dict, cid: str, acct: Account, p: dict) -> tuple[dict, dict, dict]:
    """Moonshot's options for this tick: settle expired contracts, align today's pick with what is held, snap new
    picks to real listed contracts, and price them from real quotes only (options.real_quote_marks: a contract
    trades only with a live quote, at the ask or bid). Records how far the backtest's model is from real quotes in
    the report. Returns (marks, tradable, targets)."""
    from . import options as opt
    now, quotes = t.now, t.quotes
    opt_tgt = _strategy_targets(t.panel, p)
    v20 = {k: float(v) for k, v in t.panel.vol().iloc[-1].items() if v == v}
    opt.settle_expired(acct, quotes, now.date(), t.ts, now=now)
    legs = _legs(p)
    if legs:   # a League recipe's calls and puts (Dec 24): same contracts, chain, prices and settlement as Moonshot
        from .strategies import tier2_on   # spreads and LEAPS on margin from the League's tier 2 date (Dec 29)
        opt_tgt = opt.recipe_options(dict(opt_tgt), acct, quotes, now.date(), legs, tier2=tier2_on(now.date()))
        o = {"dte": round(max(float(leg.get("months", 1)) for leg in legs) * opt.DAYS_PER_MONTH),
             "otm": legs[0].get("otm", 0.15)}
    else:
        o = p.get("options", {})
        opt_tgt = opt.align_with_held(dict(opt_tgt), acct, quotes, now.date(), o)
    held = {k for k in acct.positions() if opt.is_option(k)}
    # Real listed contracts and their bid/ask where Alpaca has them; the model fills any gap (Dec 21). Calls and puts
    # are listed separately: each underlying's chain is fetched for every type it holds or wants (Dec 29: before,
    # only calls were fetched, so a League put never had a quote).
    chain, dte = {}, o.get("dte", 30)
    # A League recipe asks only for expiries near each contract: the whole range up to a 4-month or longer pick is more
    # than the page cap for funds with daily expiries (QQQ), which cut off the far end (Dec 29).
    windows = set()
    for k in opt.plan_syms(opt_tgt) | held:
        u, exp, kind, _ = opt.parse(k)
        near_days = timedelta(days=0 if k in held else opt.snap_days(exp, now.date()))
        windows.add((u, kind, max(now.date(), exp - near_days), exp + near_days) if legs
                    else (u, kind, now.date(), now.date() + timedelta(days=dte + 20)))
    for u, kind, first, last in sorted(windows):
        if quotes.get(u):
            chain.update(option_chain(u, first, last, quotes[u], kind))
    opt_tgt = opt.snap_to_listed(opt_tgt, chain, held, now.date())
    if opt_tgt.get("_spreads"):
        opt_tgt["_spreads"] = opt.snap_spreads(opt_tgt["_spreads"], chain, now.date())
    keys = opt.plan_syms(opt_tgt) | held
    # Real quotes only (Season 1 rules with the rival arenas, owner accepted Dec 28): never the model in live trading.
    op_px, real, labels = opt.real_quote_marks(keys, chain, acct.s.setdefault("option_last_real", {}), quotes, now.date())
    acct.quotes_now = {k: chain[k] for k in real}   # this update's bid and ask: Account.trade fills options there
    # Model check: how far the backtest's pricing model is from real quotes, on every listed contract
    # near the pick (the health log keeps it, to calibrate the backtest later).
    otm = o.get("otm", 0.15)
    near = sorted((k for k in chain if k not in keys and quotes.get(opt.parse(k)[0])),
                  key=lambda k: abs(opt.parse(k)[3] / quotes[opt.parse(k)[0]] - 1 - otm))[:40]
    ref = opt.market_prices(chain, near)
    mod = opt.price_options(ref, quotes, v20, now.date())
    gaps = sorted(ref[k] / mod[k] - 1 for k in ref if mod.get(k, 0) > 0.05)
    acct.s["option_prices"] = labels
    t.report.setdefault("options", {})[f"{s['id']}/{cid}"] = {"listed": len(chain), "market_priced": len(real), "model_priced": 0,
                                                           "unquoted": len(keys) - len(real),
                                                           "model_gap_median": round(gaps[len(gaps) // 2], 3) if gaps else None, "model_gap_n": len(gaps)}
    return {**quotes, **op_px}, {**t.tradable, **(real if t.regular else {})}, opt_tgt


def plan_for_today(t: Tick, s: dict, cid: str, comp: dict, acct: Account, p: dict,
                   opt_tgt: dict | None, tradable: dict) -> tuple[dict | None, str | None]:
    """Today's target weights, or None when there is nothing to decide this tick (not regular hours, before
    DECISION_TIME, already decided today) or the bot should wait. Also returns the warning for a wait: Claude's
    Pick with no fresh pick, Whale Watcher without insider data, or most of the plan without a live price."""
    if not (t.regular and t.now.time() >= DECISION_TIME and acct.s.get("last_decision") != t.today):
        return None, None
    tgt = dict(opt_tgt) if opt_tgt is not None else _strategy_targets(t.panel, p, t.now.date())
    if p.get("type") == "claude_pick":
        # A stale or broken pick means hold: selling everything into SPY and buying it back the
        # next night would pay two rounds of costs and short-term tax (review, Dec 22).
        from . import claude_pick
        tgt = claude_pick.fresh(p, t.now.date())
        if tgt is None and acct.positions():
            return None, f"{comp.get('name', cid)} held: no fresh pick"
        elif tgt is None:
            tgt = dict(claude_pick.FIRST_DAY)   # first day with nothing to hold: start in the market
    if p.get("type") == "insider" and not _insider_data_ok():   # looked up at call time (tests patch it)
        # The insider-data download failed: its fallback (all SPY) would sell every whale pick.
        return None, f"{_who(s, cid, comp)} waited: insider data didn't download"
    # An option it already holds but can't trade this update (no real quote: Season 1 rules, Dec 28) is simply held;
    # only what it would actually need to trade counts, so one unquotable contract can't freeze the whole plan.
    held_opts = {k for k in acct.positions() if " " in k}
    gap = sum(abs(w) for k, w in tgt.items() if not k.startswith("_") and k not in tradable and k not in held_opts)
    if gap > 0.25:   # most of the plan has no price: wait for the next tick instead of deciding blind
        return None, f"{_who(s, cid, comp)} waited: no live price for {gap:.0%} of its plan"
    return tgt, None


def catch_up(t: Tick, acct: Account, p: dict, tradable: dict, meta: dict) -> int:
    """A League recipe's holding that had no live price at the day's decision (thin over-the-counter shares such as
    VWDRY, SBGSY and LVMUY often have none at 9:45) is bought at a later market-hours update once it has one, instead
    of waiting in cash for the next monthly rebalance (Dec 28: Do Better's LVMH and Goody Two Shoes' Vestas sat in
    cash). Only the missing holdings trade: everything held keeps its weight, nothing is sold, no borrowing. Returns
    the number of holdings bought."""
    if p.get("type") != "recipe" or not t.regular or t.now.time() < DECISION_TIME or not acct.s.get("last_decision"):
        return 0
    held, resting = set(acct.positions()), set(acct.s.get("stopped") or {}) | set(acct.s.get("parked") or {})
    missing = {k: w for k, w in (acct.s.get("last_targets") or {}).items()
               if not k.startswith("_") and w > 0.01 and k not in held and k not in resting and tradable.get(k)}
    eq = acct.equity(tradable) if missing else 0.0
    if eq <= 0:
        return 0
    # Buy straight from cash (not a rebalance, which would also reset stop and park records): never more than the cash.
    scale = min(1.0, max(0.0, acct.cash * 0.99) / (eq * sum(missing.values())))
    bought = 0
    for k in sorted(missing):
        amt = missing[k] * scale * eq
        if amt > 50:
            m = meta.get(k, {})
            if acct.trade(k, amt / tradable[k], tradable[k], t.ts, "entry", m.get("adv"), m.get("vol")):
                bought += 1
    return bought


def apply_plan(t: Tick, s: dict, cid: str, comp: dict, acct: Account, p: dict, tgt: dict,
               marks: dict, tradable: dict, meta: dict) -> None:
    """Rebalance toward today's targets and record the day's decision and holdings."""
    today = t.today
    # A changed strategy (a family member's new monthly recipe, a new Claude's Pick) gets one full rebalance.
    sig = json.dumps(p, sort_keys=True)
    band = band_for(p, today, acct.s.get("last_decision")) if acct.s.get("params_sig", sig) == sig else 0.01
    acct.s["params_sig"] = sig
    tgt = step.decide(acct, tgt, tradable, marks, t.ts, today, p, comp.get("goal"), meta, band, s.get("rules"))
    acct.s["last_targets"] = {k: round(v, 4) for k, v in tgt.items()}
    acct.s["last_decision"] = today
    eq = acct.equity()
    mv = acct.market_value()
    store.append(s["id"], cid, "holdings", [{"d": today, "w": {k: round(v / eq, 4) for k, v in mv.items() if eq and abs(v) / eq > 0.002}}])


def record(s: dict, cid: str, acct, after_tax: tuple, n_trades: int, ended: bool, ts: str) -> dict:
    """Append the new trades and an equity point to the ledgers, save the state, and return the report line.
    At the season's end the point is kept as a provisional final (arena.final replaces it with official results)."""
    at, tax = after_tax
    point = {"t": ts, "equity": round(acct.equity(), 2), "after_tax": round(at, 2),
             "cash": round(acct.cash, 2), "tax": tax["total"]}
    if ended:
        acct.s["final"] = {**point, "source": "live"}
        # The crypto prices at this first update after the final bell (about 4:00 PM ET on a weekday end): the Season 1
        # rules value crypto then (v5), and arena.final uses them when this ran within 30 minutes of the end.
        from . import config
        held = acct.positions() if hasattr(acct, "positions") else {}   # prediction accounts hold no coins
        crypto = {k: round(float(v), 6) for k, v in acct.s.get("last_prices", {}).items()
                  if k in held and config.sym_info(k)["class"] == "crypto" and v}
        if crypto:
            acct.s["close_quotes"] = {"t": ts, "px": crypto}
    new_trades = acct.s["trades"][n_trades:]
    store.append(s["id"], cid, "trades", new_trades)
    store.append(s["id"], cid, "equity", [point])
    acct.s["trades"] = acct.s["trades"][-300:]  # full history lives in the ledger
    store.save_state(s["id"], cid, acct.to_dict())
    paid = [x for x in new_trades if x.get("side") == "DIVIDEND"]
    out = {"equity": point["equity"], "after_tax": point["after_tax"], "new_trades": len(new_trades) - len(paid)}
    if paid:
        out["payouts"] = round(sum(x.get("amount", 0.0) for x in paid), 2)
    return out


def run_competitor(t: Tick, s: dict, cid: str, comp: dict, st: dict | None, started: bool, ended: bool):
    """One stock account's tick: mark, guard (stops, margin), decide once a day, record. Returns its report line,
    or None for an account whose season ended and already has its final result."""
    acct = Account(cash=s["starting_cash"], state=st) if st else Account(s["starting_cash"])
    acct.s.setdefault("meta", {"season": s["id"], "competitor": cid, "created": t.ts})
    n_trades = len(acct.s["trades"])
    if not started:
        return "waiting for opening bell"
    if ended and acct.s.get("final"):
        return None
    p = seasons.strategy_params(comp)
    marks, tradable, opt_tgt = t.quotes, t.tradable, None
    if p.get("type") == "options_momentum" or _legs(p):
        # Options are priced from the live underlying quote with the same model the backtest uses.
        marks, tradable, opt_tgt = option_context(t, s, cid, acct, p)
    meta = _meta(t.panel, set(acct.positions()) | _pool_syms(p))
    blind = _blind(acct, t.quotes)
    if blind and not ended:
        t.report["warnings"].append(f"{_who(s, cid, comp)} held off trading: no live price for {', '.join(blind[:4])}")
    if not ended:
        step.payouts(acct, t.payouts, t.today, t.ts)   # before anything trades: what it held at the last close
    if ended or blind:
        acct.mark(marks, t.ts)
    else:
        step.guard(acct, marks, tradable, t.ts, meta, p, margin_px={**marks, **tradable})
        tgt, warning = plan_for_today(t, s, cid, comp, acct, p, opt_tgt, tradable)
        if warning:
            t.report["warnings"].append(warning)
        if tgt is not None:
            apply_plan(t, s, cid, comp, acct, p, tgt, marks, tradable, meta)
        elif not warning:
            catch_up(t, acct, p, tradable, meta)
    return record(s, cid, acct, after_tax_value(acct), n_trades, ended, t.ts)


def _short(e: BaseException, public: bool = True) -> str:
    """An error in a few words for a warning: its type, plus the first line of its message for public seasons
    (a private League's error text could name a player's holdings or settings, so those show the type only)."""
    msg = str(e).strip().splitlines()[0][:80] if public and str(e).strip() else ""
    return f"{type(e).__name__}: {msg}" if msg else type(e).__name__


def _ledger_marks(sid: str, cid: str) -> dict:
    """Size of each of a competitor's ledger files now (None for a file not there yet), to undo a half-written update."""
    d = store.season_dir(sid) / "ledger" / cid
    return {k: ((d / f"{k}.jsonl").stat().st_size if (d / f"{k}.jsonl").exists() else None) for k in ("trades", "equity", "holdings")}


def _ledger_rollback(sid: str, cid: str, marks: dict) -> None:
    """Put a competitor's ledgers back as they were before its failed update, so they still match its saved state."""
    d = store.season_dir(sid) / "ledger" / cid
    for k, size in marks.items():
        f = d / f"{k}.jsonl"
        if not f.exists():
            continue
        if size is None:
            f.unlink()
        elif f.stat().st_size > size:
            with f.open("r+b") as fh:
                fh.truncate(size)


def _isolated(report: dict, s: dict, cid: str, comp: dict, fn, *args):
    """Run one competitor's update. On any error: undo its ledger lines from this update, keep its last saved state
    (nothing new is saved), add "<bot> skipped this update: <short error>" to the warnings, and carry on with the
    others. Returns (report line, ok)."""
    marks = _ledger_marks(s["id"], cid)
    try:
        return fn(*args), True
    except Exception as e:   # noqa: BLE001 - one bot must never stop the others (review M1)
        public = seasons.is_public(s)
        if public:   # Action logs are public: a private League's traceback could show a player's settings
            traceback.print_exc()
        _ledger_rollback(s["id"], cid, marks)
        report["warnings"].append(f"{_who(s, cid, comp)} skipped this update: {_short(e, public)}")
        return "skipped (error)", False


def _site_files() -> dict:
    """Every JSON file the site build writes, as it is now, so a failed build can put the last good ones back."""
    d = store.root() / "site"
    return {f: f.read_bytes() for f in d.rglob("*.json")} if d.exists() else {}


def _restore_site(before: dict) -> None:
    d = store.root() / "site"
    for f in (d.rglob("*.json") if d.exists() else []):
        if f not in before:
            f.unlink()
    for f, b in before.items():
        f.parent.mkdir(parents=True, exist_ok=True)
        if not f.exists() or f.read_bytes() != b:
            f.write_bytes(b)


def publish(report: dict, sess: str, panel=None) -> None:
    """Rebuild the site from the public report and append the tick to the run log. A failed build keeps the
    website's last files (a warning says so) and the run log is still written (review M1, Dec 23)."""
    pub = public_report(report)
    before = _site_files()
    try:
        with tickctx.timed("site_build"):   # includes "rivals" (their scoreboards, fetched at most hourly)
            with tickctx.using_panel(panel):   # Insights read closes from the tick's panel (P7, Dec 24)
                site.build(pub)
        report["site_built"] = True
    except Exception as e:   # noqa: BLE001
        traceback.print_exc()
        _restore_site(before)
        report["site_built"] = False
        report["warnings"].append(f"the website kept its last version this update: the site build failed ({_short(e)})")
    for w in tickctx.drain():   # raised below the report: unreadable content files, rivals or scans skipped for time
        if w not in report["warnings"]:
            report["warnings"].append(w)
    pub = public_report(report)
    store.log_run({"t": report["time"], "session": sess, "seconds": report["seconds"], "source": report.get("quote_source"),
                   "trades": sum(c.get("new_trades", 0) for r in report["seasons"] for c in r["competitors"].values() if isinstance(c, dict)),
                   "warnings": pub["warnings"], **({"options": pub["options"]} if pub.get("options") else {}),
                   **({"kalshi_seconds": report["kalshi_seconds"]} if "kalshi_seconds" in report else {}),
                   "phases": tickctx.phases(), **({"counts": tickctx.counts()} if tickctx.counts() else {}),
                   **({"entries": report["entries"]} if report.get("entries") else {})})


def _tick_prediction(s, cid, comp, st, now, started, ended, ts, today, report):
    """Crystal Ball: settle finished markets, mark open ones, and between 10 AM and 4 PM ET look for new bold-play bets."""
    from . import kalshi
    from .predict import EventAccount, decide, rules
    acct = EventAccount(state=st) if st else EventAccount(s["starting_cash"])
    acct.s.setdefault("meta", {"season": s["id"], "competitor": cid, "created": ts})
    if not started:
        return "waiting for opening bell"
    if ended and acct.s.get("final"):
        return "final"
    n_trades = len(acct.s["trades"])
    t_k = _time.time()
    try:
        with tickctx.timed("kalshi_settle_mark"):
            _settle_and_mark_bets(acct, kalshi, ts)
        _unhide_bet_records(acct, s["id"], cid)
        r = rules()
        st_ = r["strategy"]
        # Keep looking through the day: each tick scans another random slice of the markets (2 minutes can't cover
        # them all), so over a day it sees about what the backtest sees in one full-market pass (Dec 21).
        scan_hours = st_["decide_after_hour_et"] <= now.hour < st_.get("scan_until_hour_et", 16)
        if not ended and scan_hours and tickctx.left() < SCAN_RESERVE_S + 10:
            tickctx.warn("Crystal Ball skipped its market scan: this update was running low on time")
        elif not ended and scan_hours:
            before = len(acct.s["trades"])
            with tickctx.timed("kalshi_series"):
                series = _series_today(kalshi, r["allowed_categories"], today)
            try:   # one sweep of markets closing in the window; the old series-by-series scan is the fallback
                with tickctx.timed("kalshi_sweep"):
                    mk = kalshi.closing_soon(series, st_["min_hours_to_close"], st_["max_days_to_close"],
                                             tickctx.cap(st_.get("sweep_seconds", 45), SCAN_RESERVE_S))
            except Exception:
                mk = []
            if not mk:
                fallback = tickctx.cap(st_.get("scan_seconds", 120), SCAN_RESERVE_S)
                if fallback >= 5:
                    with tickctx.timed("kalshi_scan_fallback"):
                        mk = kalshi.markets(series, budget_s=fallback)
                else:   # budget_s=0 would mean "no limit" to kalshi.markets
                    tickctx.warn("Crystal Ball looked at fewer markets: this update was running low on time")
            tally: dict = {}
            decide(acct, mk, now, comp.get("goal") or 1e12, ts, r, tally=tally)
            _save_scan(acct, tally, today, ts)
            first_today = acct.s.get("last_decision") != today
            acct.s["last_decision"] = today
            if first_today or len(acct.s["trades"]) > before:
                eq = acct.equity()
                store.append(s["id"], cid, "holdings", [{"d": today, "w": {p["title"][:40]: round(acct.value_of(k, p) / eq, 4)
                                                                            for k, p in acct.s["positions"].items() if eq}}])
    except Exception as e:   # never let prediction-market data trouble stop the other bots' tick
        report["warnings"].append(f"Crystal Ball skipped this update: prediction-market data problem ({type(e).__name__})")
    _note_kalshi_seconds(report, _time.time() - t_k)
    return record(s, cid, acct, acct.after_tax(), n_trades, ended, ts)


SCAN_RESERVE_S = 45   # tick time kept back from the Kalshi scan for the bots after it, the site build and the run log


def _series_today(kalshi, categories, today: str) -> dict:
    """Kalshi's series list (ticker -> category), fetched once a day and kept in data/cache/kalshi_series.json:
    it barely changes, and fetching it every tick cost requests and time (review S3, Dec 23). A missing or
    unreadable cache just means one fresh fetch. The cache stays out of the store (data branch): it is Kalshi's
    raw list, nothing the site shows, and in the store the private-words guard blocked every tick on a word in
    it (Dec 23). An old copy left in the store is removed. The tick sets KALSHI_CACHE_DIR to a folder with its own
    Actions cache entry per New York day (tick.yml, Dec 24), so the list survives from one update to the next."""
    import os
    from pathlib import Path
    f = Path(os.environ.get("KALSHI_CACHE_DIR") or (config.DATA_DIR / "cache")) / "kalshi_series.json"
    old = store.root() / KALSHI_SERIES_CACHE
    if old.exists() and old.resolve() != f.resolve():
        try:
            old.unlink()
        except OSError:
            pass
    try:
        c = json.loads(f.read_text())
        if c.get("date") == today and c.get("categories") == categories and isinstance(c.get("series"), dict) and c["series"]:
            return c["series"]
    except (OSError, ValueError, AttributeError):
        pass
    series = kalshi.series_in(categories)
    if series:
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"date": today, "categories": categories, "series": series}, separators=(",", ":"), sort_keys=True))
        except OSError:
            pass
    return series


def _note_kalshi_seconds(report: dict, seconds: float) -> None:
    """Time spent on Kalshi data this tick (settling, marking and the market scan), for the run log."""
    report["kalshi_seconds"] = round(report.get("kalshi_seconds", 0.0) + seconds, 1)


KALSHI_SERIES_CACHE = "cache/kalshi_series.json"   # where the store used to keep it; removed on sight (Dec 23)


def _save_scan(acct, tally: dict, today: str, ts: str) -> None:
    """Keep a small record of the latest market scan in the account state (Dec 22, for the "how it picked"
    insight): counts per skip reason and up to 5 example titles each (none for off-limits topics), plus how many
    scans and bets there were today. Recording only: it never changes what the bot bets on."""
    prev = acct.s.get("scan") or {}
    same = prev.get("date") == today
    acct.s["scan"] = {"date": today, "time": ts, "scans": (prev.get("scans", 0) if same else 0) + 1,
                      "bought_today": (prev.get("bought_today", 0) if same else 0) + tally.get("bought", 0),
                      "looked": tally.get("looked", 0), "fits": tally.get("fits", 0), "bought": tally.get("bought", 0),
                      "skipped": tally.get("skipped", {}), "examples": tally.get("examples", {})}


def _unhide_bet_records(acct, season_id: str, cid: str) -> None:
    """Undo "(hidden)" in bet records from before Kalshi's own text was allowed through (owner, Dec 23): the
    state's trade list and the trades ledger get each bet's market code and question back from the state's
    positions (codes are position keys, which the guard never renamed). A ledger row is matched to its state
    trade by time and quantity. Without this the books check (replay) sees a bet under "(hidden)"."""
    H = "(hidden)"
    titles = {k: p.get("title") for k, p in acct.s["positions"].items() if p.get("title") and p.get("title") != H}
    for t in acct.s["trades"]:
        if t.get("title") == H and titles.get(t.get("sym")):
            t["title"] = titles[t["sym"]]
    _unhide_holdings(acct, season_id, cid)
    rows = store.read_jsonl(season_id, cid, "trades")
    if not any(r.get("sym") == H or r.get("title") == H for r in rows):
        return
    by_fill = {(t.get("time"), t.get("qty")): t for t in acct.s["trades"]}
    changed = False
    for r in rows:
        t = by_fill.get((r.get("time"), r.get("qty")))
        if not t:
            continue
        for k in ("sym", "title"):
            if r.get(k) == H and t.get(k) and t[k] != H:
                r[k], changed = t[k], True
    if changed:
        p = store.season_dir(season_id) / "ledger" / cid / "trades.jsonl"
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
        tmp.replace(p)


def _unhide_holdings(acct, season_id: str, cid: str) -> None:
    """The daily holdings ledger keys bets by question (first 40 letters), so a hidden question left a "(hidden)" key
    (found by the Jan 4 reset rehearsal). On a day's row, the hidden key is the one bet open that day whose question
    is missing from the row; it is filled in only when exactly one bet fits."""
    H = "(hidden)"
    p = store.season_dir(season_id) / "ledger" / cid / "holdings.jsonl"
    if not p.exists() or f'"{H}"' not in p.read_text():
        return
    buys = [(t.get("time", "")[:10], (t.get("title") or "")[:40], t.get("sym")) for t in acct.s["trades"]
            if str(t.get("side", "")).lower() == "buy" and t.get("title") and t.get("title") != H]
    closed = {t.get("sym"): t.get("time", "")[:10] for t in acct.s["trades"]
              if str(t.get("side", "")).lower() in ("settle", "sell")}
    closed_at = {t.get("sym"): t.get("time", "") for t in acct.s["trades"]
                 if str(t.get("side", "")).lower() in ("settle", "sell")}
    bought_at = {(t.get("title") or "")[:40]: t.get("time", "") for t in acct.s["trades"]
                 if str(t.get("side", "")).lower() == "buy" and t.get("title") and t.get("title") != H}
    rows, changed = store.read_jsonl(season_id, cid, "holdings"), False
    for r in rows:
        w = r.get("w") or {}
        if H not in w:
            continue
        d = r.get("d", "")
        fits = {title for day, title, sym in buys if day <= d and closed.get(sym, "9999") >= d and title not in w}
        # The row was saved after every bet it lists was bought, so a bet that closed before the latest of those buys
        # can't be the hidden one (Dec 28: a game settled at 1:36 AM vs a row holding bets bought at 10:00 AM).
        after = max((bought_at.get(k, "") for k in w if bought_at.get(k, "").startswith(d)), default="")
        if len(fits) > 1 and after:
            fits = {title for day, title, sym in buys if title in fits and closed_at.get(sym, "9999") > after}
        if len(fits) == 1:
            w[fits.pop()] = w.pop(H)
            changed = True
    if changed:
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
        tmp.replace(p)


def _settle_and_mark_bets(acct, kalshi, ts: str) -> None:
    """Settle held bets whose market has a result; mark the rest at what they could sell for now."""
    held = sorted({k.split(":")[0] for k in acct.s["positions"]})
    q = kalshi.by_ticker(held) if held else {}
    prices = {}
    for key in list(acct.s["positions"]):
        t, side = key.split(":")
        m = q.get(t)
        if not m:
            continue
        pos = acct.s["positions"][key]
        if pos.get("title") == "(hidden)" and m.get("title"):
            # Hidden by the private-words guard before Kalshi text was allowed through (owner, Dec 23): take
            # the market's own question back from Kalshi so the bet reads normally again.
            pos["title"] = m["title"]
        if m["result"] in ("yes", "no"):
            acct.settle(key, m["result"] == side, ts)
        elif m["yes_bid"] is not None and m["yes_ask"] is not None:
            prices[key] = m["yes_bid"] if side == "yes" else 1 - m["yes_ask"]   # what it could sell for now
    acct.mark(prices)


def tick(now: datetime | None = None) -> dict:
    try:
        return _tick(now)
    finally:
        entries.DAY = None   # the tick's date applies to this tick only


def _tick(now: datetime | None = None) -> dict:
    t0 = _time.time()
    tickctx.start()   # one time budget for every outside call in this tick (Kalshi, rivals, quotes)
    now = (now or datetime.now(cal.ET)).astimezone(cal.ET)
    sess = cal.session(now)
    report = {"time": now.isoformat(timespec="seconds"), "session": sess, "seasons": [], "warnings": []}
    # Entries close (P-20261223-6): the first tick after the deadline records who is in; later ticks keep the record
    # current (a monthly change switching on). Every load in this tick then judges the roster on this tick's date.
    entries.DAY = now.date().isoformat()
    try:
        notes = entries.record(entries.DAY)
        if notes:
            report["entries"] = notes   # e.g. "entries closed 2027-01-02: 3 player(s) recorded as in" (ids, counts)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        report["warnings"].append(f"the entries-close record could not be updated ({type(e).__name__})")
    active = seasons.active(now)
    for s in active:   # a typo in the League roster: its players sit out, and the site's health line says why
        if s.get("roster_error"):
            report["warnings"].append(f"{s['name']}: the player list (roster file) could not be read, so its players sat out this update")
        for cid, why in sorted((s.get("entries_refused") or {}).items()):   # ids only: the run log is public
            report["warnings"].append(f"{s['name']}: {cid} {why}, so it sits out")
    if not active:
        report["warnings"].append("no active season")
        # Logged like any tick (season walk, Dec 22): without the line, arena.health counted every market day
        # between seasons as a day with no updates at all, though it already expects (and skips) this warning.
        report["seconds"] = round(_time.time() - t0, 1)
        publish(report, sess)
        return report

    needs_insiders = any(seasons.strategy_params(c).get("type") == "insider"
                         for s in active for c in seasons.competitors(s).values())
    with tickctx.timed("panel"):
        panel = load_panel(insiders=needs_insiders)
    last_bar = panel.dates[-1].date()
    if (now.date() - last_bar).days > 4:
        report["warnings"].append(f"price history is stale (last bar {last_bar})")

    states = load_states(active)
    syms = collect_symbols(active, panel, states, now.date())
    regular = sess == "regular"
    quotes, tradable = fetch_quotes(syms, regular, report)
    t = Tick(now=now, regular=regular, panel=panel, quotes=quotes, tradable=tradable, report=report,
             payouts=recent_payouts(now.date()))

    saved = failed = 0
    t_bots = _time.perf_counter()
    for s in active:
        srep = {"id": s["id"], "competitors": {}}
        started = now >= s["start_dt"]
        ended = now > s["end_dt"]
        for cid, comp in seasons.competitors(s).items():
            st = states[(s["id"], cid)]
            if seasons.strategy_params(comp).get("type") == "prediction":
                res, ok = _isolated(report, s, cid, comp, _tick_prediction, s, cid, comp, st, now, started, ended, t.ts, t.today, report)
            else:
                res, ok = _isolated(report, s, cid, comp, run_competitor, t, s, cid, comp, st, started, ended)
            saved += ok
            failed += not ok
            if res is not None:
                srep["competitors"][cid] = res
        report["seasons"].append(srep)
    tickctx.add("competitors", _time.perf_counter() - t_bots)   # every bot's update, Kalshi and option chains included

    report["seconds"] = round(_time.time() - t0, 1)
    # Nothing saved: every competitor that ran failed. The job then goes red (status.json goes stale, which Claude's
    # scheduled checks notice and fix) instead of committing a tick in which no bot moved.
    report["nothing_saved"] = bool(failed) and not saved
    publish(report, sess, panel)
    return report


if __name__ == "__main__":
    when = datetime.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else None
    rep = tick(when)
    # Action logs are public: leave private leagues out of the printed report (warnings name League players by id).
    print(json.dumps(public_report(rep), indent=1))
    if rep.get("nothing_saved"):
        print("::error::every bot failed this update, so nothing was saved (see the warnings above)")
        sys.exit(1)


