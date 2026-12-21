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
"""
from __future__ import annotations

import json
import math
import sys
import time as _time
from datetime import datetime, time

from . import calendar as cal
from . import config, season as seasons, site, store
from .backtest import after_tax_value
from .broker import Account
from .data import load_panel, live_quotes
from .strategies import apply_exits, apply_lock_in, band_for, features, park_proceeds, target_series, targets_at

DECISION_TIME = time(9, 45)


def _strategy_targets(panel, params: dict) -> dict:
    if params.get("type") == "claude_pick":
        from . import claude_pick
        return claude_pick.targets(params)
    if params.get("type") in ("buy_hold", "recipe", "insider", "multi_asset", "swing", "options_momentum"):
        return target_series(panel, params)[-1]
    return targets_at(features(panel, params), len(panel.dates) - 1, params)


def _meta(panel, syms) -> dict:
    adv, vol = panel.adv().iloc[-1], panel.vol().iloc[-1]
    out = {}
    for s in syms:
        a, v = adv.get(s, float("nan")), vol.get(s, float("nan"))
        out[s] = {"adv": float(a) if math.isfinite(a) else None, "vol": float(v) if math.isfinite(v) else None}
    return out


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
    try:
        held = sorted({k.split(":")[0] for k in acct.s["positions"]})
        q = kalshi.by_ticker(held) if held else {}
        prices = {}
        for key in list(acct.s["positions"]):
            t, side = key.split(":")
            m = q.get(t)
            if not m:
                continue
            if m["result"] in ("yes", "no"):
                acct.settle(key, m["result"] == side, ts)
            elif m["yes_bid"] is not None and m["yes_ask"] is not None:
                prices[key] = m["yes_bid"] if side == "yes" else 1 - m["yes_ask"]   # what it could sell for now
        acct.mark(prices)
        r = rules()
        st_ = r["strategy"]
        # Keep looking through the day: each tick scans another random slice of the markets (2 minutes can't cover
        # them all), so over a day it sees about what the backtest sees in one full-market pass (Dec 21).
        if not ended and st_["decide_after_hour_et"] <= now.hour < st_.get("scan_until_hour_et", 16):
            before = len(acct.s["trades"])
            series = kalshi.series_in(r["allowed_categories"])
            try:   # one sweep of markets closing in the window; the old series-by-series scan is the fallback
                mk = kalshi.closing_soon(series, st_["min_hours_to_close"], st_["max_days_to_close"], st_.get("sweep_seconds", 45))
            except Exception:
                mk = []
            if not mk:
                mk = kalshi.markets(series, budget_s=st_.get("scan_seconds", 120))
            decide(acct, mk, now, comp.get("goal") or 1e12, ts, r)
            first_today = acct.s.get("last_decision") != today
            acct.s["last_decision"] = today
            if first_today or len(acct.s["trades"]) > before:
                eq = acct.equity()
                store.append(s["id"], cid, "holdings", [{"d": today, "w": {p["title"][:40]: round(acct.value_of(k, p) / eq, 4)
                                                                            for k, p in acct.s["positions"].items() if eq}}])
    except Exception as e:   # never let prediction-market data trouble stop the other bots' tick
        report["warnings"].append(f"Crystal Ball skipped this update: prediction-market data problem ({type(e).__name__})")
    at, tax = acct.after_tax()
    point = {"t": ts, "equity": round(acct.equity(), 2), "after_tax": round(at, 2), "cash": round(acct.cash, 2), "tax": tax["total"]}
    if ended:
        acct.s["final"] = point
    new_trades = acct.s["trades"][n_trades:]
    store.append(s["id"], cid, "trades", new_trades)
    store.append(s["id"], cid, "equity", [point])
    acct.s["trades"] = acct.s["trades"][-300:]
    store.save_state(s["id"], cid, acct.to_dict())
    return {"equity": point["equity"], "after_tax": point["after_tax"], "new_trades": len(new_trades)}


def _blind(acct: Account, quotes: dict) -> list[str]:
    """Held symbols (an option's underlying) with no live quote. Trading on them would use stale or model prices,
    so the bot holds still for this update (price-feed outage test, Dec 21)."""
    from .options import is_option, parse
    need = {parse(k)[0] if is_option(k) else k for k in acct.positions()}
    return sorted(x for x in need if x not in quotes)


def tick(now: datetime | None = None) -> dict:
    t0 = _time.time()
    now = (now or datetime.now(cal.ET)).astimezone(cal.ET)
    sess = cal.session(now)
    active = seasons.active(now)
    report = {"time": now.isoformat(timespec="seconds"), "session": sess, "seasons": [], "warnings": []}
    if not active:
        report["warnings"].append("no active season")
        site.build(report)
        return report

    needs_insiders = any(seasons.strategy_params(c).get("type") == "insider"
                         for s in active for c in seasons.competitors(s).values())
    panel = load_panel(insiders=needs_insiders)
    last_bar = panel.dates[-1].date()
    if (now.date() - last_bar).days > 4:
        report["warnings"].append(f"price history is stale (last bar {last_bar})")

    # One batched quote request for everything any competitor might touch.
    syms = {"SPY", "BIL"}
    states = {}
    for s in active:
        for cid, comp in seasons.competitors(s).items():
            p = seasons.strategy_params(comp)
            syms |= set(p.get("risk_on_pool", [])) | set(p.get("risk_off_pool", [])) | set(p.get("holdings", {})) | set(p.get("assets", [])) | set(p.get("pool", [])) | ({p["idle"]} if p.get("idle") else set())
            if p.get("type") in ("insider", "claude_pick"):
                syms |= set(_strategy_targets(panel, p))   # this month's whale picks need live quotes too
            st = store.load_state(s["id"], cid)
            states[(s["id"], cid)] = st
            if st and st.get("kind") != "event":
                syms |= set(Account(state=st).positions())
    syms = sorted(x for x in syms if " " not in x)
    quotes, src = live_quotes(syms)
    report["quote_source"] = src
    if src == "yahoo (backup)":
        report["warnings"].append("Alpaca prices failed, so this update used Yahoo's (about 15 minutes behind) as a backup")
    if not quotes:
        report["warnings"].append("no prices from any source, so nobody traded this update")
    missing = [x for x in syms if x not in quotes]
    if missing:
        report["warnings"].append(f"no quote for {', '.join(missing[:8])}{'...' if len(missing) > 8 else ''}")

    regular = sess == "regular"
    tradable = {k: v for k, v in quotes.items() if regular or config.sym_info(k)["class"] == "crypto"}
    ts = now.isoformat(timespec="seconds")
    today = now.date().isoformat()

    for s in active:
        srep = {"id": s["id"], "competitors": {}}
        started = now >= s["start_dt"]
        ended = now > s["end_dt"]
        for cid, comp in seasons.competitors(s).items():
            st = states[(s["id"], cid)]
            if seasons.strategy_params(comp).get("type") == "prediction":
                srep["competitors"][cid] = _tick_prediction(s, cid, comp, st, now, started, ended, ts, today, report)
                continue
            acct = Account(cash=s["starting_cash"], state=st) if st else Account(s["starting_cash"])
            acct.s.setdefault("meta", {"season": s["id"], "competitor": cid, "created": ts})
            n_trades = len(acct.s["trades"])
            if not started:
                srep["competitors"][cid] = "waiting for opening bell"
                continue
            if ended and acct.s.get("final"):
                continue
            p = seasons.strategy_params(comp)
            q_here, t_here, opt_tgt = quotes, tradable, None
            if p.get("type") == "options_momentum":
                # Options are priced from the live underlying quote with the same model the backtest uses.
                from . import options as opt
                opt_tgt = _strategy_targets(panel, p)
                v20 = {k: float(v) for k, v in panel.vol().iloc[-1].items() if v == v}
                opt.settle_expired(acct, quotes, now.date(), ts)
                opt_tgt = opt.align_with_held(dict(opt_tgt), acct, quotes, now.date(), p.get("options", {}))
                held = {k for k in acct.positions() if opt.is_option(k)}
                op_px = opt.price_options({k for k in opt_tgt if opt.is_option(k)} | held, quotes, v20, now.date())
                q_here = {**quotes, **op_px}
                t_here = {**tradable, **(op_px if regular else {})}
            acct.mark(q_here, ts)
            meta = _meta(panel, set(acct.positions()) | set(p.get("risk_on_pool", [])) | set(p.get("risk_off_pool", [])) | set(p.get("assets", [])) | set(p.get("pool", [])) | ({p["idle"]} if p.get("idle") else set()))
            blind = _blind(acct, quotes)
            if blind and not ended:
                report["warnings"].append(f"{comp.get('name', cid)} held off trading: no live price for {', '.join(blind[:4])}")
            if not ended and not blind:
                stops = acct.check_stops(t_here, p.get("trailing_stop", 1.0), ts, meta, p.get("stop_basis", "trailing"),
                                         skip=(p["park_in"],) if p.get("park_in") else ())
                park_proceeds(acct, stops, p, t_here, ts, meta)
                acct.enforce_margin({**q_here, **t_here}, ts, meta)
                tgt = None
                if regular and now.time() >= DECISION_TIME and acct.s.get("last_decision") != today:
                    tgt = dict(opt_tgt) if opt_tgt is not None else _strategy_targets(panel, p)
                    locked = apply_lock_in(tgt, after_tax_value(acct)[0], comp.get("goal"), p, acct.equity())
                    acct.s["locked_in"] = locked is not tgt
                    tgt = apply_exits(locked, acct.s, p, today)
                    gap = sum(w for k, w in tgt.items() if k != "_roll" and w > 0 and k not in t_here)
                    if gap > 0.25:   # most of the plan has no price: wait for the next tick instead of deciding blind
                        report["warnings"].append(f"{comp.get('name', cid)} waited: no live price for {gap:.0%} of its plan")
                        tgt = None
                if tgt is not None and regular and now.time() >= DECISION_TIME and acct.s.get("last_decision") != today:
                    if "_roll" in tgt:
                        from .options import freeze_held_options
                        tgt = freeze_held_options(tgt, acct, q_here)
                    acct.s["last_targets"] = {k: round(v, 4) for k, v in tgt.items()}
                    # A changed strategy (a family member's new monthly recipe, a new Claude's Pick) gets one full rebalance.
                    sig = json.dumps(p, sort_keys=True)
                    band = band_for(p, today, acct.s.get("last_decision")) if acct.s.get("params_sig", sig) == sig else 0.01
                    acct.s["params_sig"] = sig
                    acct.rebalance(tgt, t_here, ts, band, meta)
                    acct.s["last_decision"] = today
                    eq = acct.equity()
                    mv = acct.market_value()
                    store.append(s["id"], cid, "holdings", [{"d": today, "w": {k: round(v / eq, 4) for k, v in mv.items() if eq and v / eq > 0.002}}])
            at, tax = after_tax_value(acct)
            point = {"t": ts, "equity": round(acct.equity(), 2), "after_tax": round(at, 2),
                     "cash": round(acct.cash, 2), "tax": tax["total"]}
            if ended:
                acct.s["final"] = point
            new_trades = acct.s["trades"][n_trades:]
            store.append(s["id"], cid, "trades", new_trades)
            store.append(s["id"], cid, "equity", [point])
            acct.s["trades"] = acct.s["trades"][-300:]  # full history lives in the ledger
            store.save_state(s["id"], cid, acct.to_dict())
            srep["competitors"][cid] = {"equity": point["equity"], "after_tax": point["after_tax"],
                                        "new_trades": len(new_trades)}
        report["seasons"].append(srep)

    report["seconds"] = round(_time.time() - t0, 1)
    site.build(report)
    store.log_run({"t": report["time"], "session": sess, "seconds": report["seconds"], "source": report.get("quote_source"),
                   "trades": sum(c.get("new_trades", 0) for r in report["seasons"] for c in r["competitors"].values() if isinstance(c, dict)),
                   "warnings": report["warnings"]})
    return report


if __name__ == "__main__":
    import json

    when = datetime.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else None
    rep = tick(when)
    # Action logs are public: leave private leagues out of the printed report.
    public_ids = {s["id"] for s in seasons.all_seasons() if seasons.is_public(s)}
    rep["seasons"] = [r for r in rep["seasons"] if r["id"] in public_ids]
    print(json.dumps(rep, indent=1))
