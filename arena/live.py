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
from datetime import datetime, time, timedelta

from . import calendar as cal
from . import config, season as seasons, site, step, store
from .backtest import after_tax_value
from .broker import Account
from .data import load_panel, live_quotes, option_chain
from .strategies import band_for, latest_targets

DECISION_TIME = time(9, 45)


def _strategy_targets(panel, params: dict) -> dict:
    return latest_targets(panel, params)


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
        acct.s["final"] = {**point, "source": "live"}   # kept by arena.final (settlement decides)
    new_trades = acct.s["trades"][n_trades:]
    store.append(s["id"], cid, "trades", new_trades)
    store.append(s["id"], cid, "equity", [point])
    acct.s["trades"] = acct.s["trades"][-300:]
    store.save_state(s["id"], cid, acct.to_dict())
    return {"equity": point["equity"], "after_tax": point["after_tax"], "new_trades": len(new_trades)}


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
                opt.settle_expired(acct, quotes, now.date(), ts, now=now)
                opt_tgt = opt.align_with_held(dict(opt_tgt), acct, quotes, now.date(), p.get("options", {}))
                held = {k for k in acct.positions() if opt.is_option(k)}
                # Real listed contracts and their bid/ask where Alpaca has them; the model fills any gap (Dec 21).
                chain, dte = {}, p.get("options", {}).get("dte", 30)
                for u in sorted({opt.parse(k)[0] for k in set(opt_tgt) | held if opt.is_option(k)}):
                    if quotes.get(u):
                        chain.update(option_chain(u, now.date(), now.date() + timedelta(days=dte + 20), quotes[u]))
                opt_tgt = opt.snap_to_listed(opt_tgt, chain, held)
                keys = {k for k in opt_tgt if opt.is_option(k)} | held
                op_px = opt.price_options(keys, quotes, v20, now.date())
                real = opt.market_prices(chain, keys)
                # Model check: how far the backtest's pricing model is from real quotes, on every listed contract
                # near the pick (the health log keeps it, to calibrate the backtest later).
                otm = p.get("options", {}).get("otm", 0.15)
                near = sorted((k for k in chain if k not in keys and quotes.get(opt.parse(k)[0])),
                              key=lambda k: abs(opt.parse(k)[3] / quotes[opt.parse(k)[0]] - 1 - otm))[:40]
                ref = opt.market_prices(chain, near)
                mod = opt.price_options(ref, quotes, v20, now.date())
                gaps = sorted(ref[k] / mod[k] - 1 for k in ref if mod.get(k, 0) > 0.05)
                op_px.update(real)
                acct.s["option_prices"] = {k: "market" if k in real else "model" for k in sorted(keys)}
                report.setdefault("options", {})[f"{s['id']}/{cid}"] = {"listed": len(chain), "market_priced": len(real), "model_priced": len(keys) - len(real),
                                                                     "model_gap_median": round(gaps[len(gaps) // 2], 3) if gaps else None, "model_gap_n": len(gaps)}
                q_here = {**quotes, **op_px}
                t_here = {**tradable, **(op_px if regular else {})}
            meta = _meta(panel, set(acct.positions()) | set(p.get("risk_on_pool", [])) | set(p.get("risk_off_pool", [])) | set(p.get("assets", [])) | set(p.get("pool", [])) | ({p["idle"]} if p.get("idle") else set()))
            blind = _blind(acct, quotes)
            if blind and not ended:
                report["warnings"].append(f"{_who(s, cid, comp)} held off trading: no live price for {', '.join(blind[:4])}")
            if ended or blind:
                acct.mark(q_here, ts)
            else:
                step.guard(acct, q_here, t_here, ts, meta, p, margin_px={**q_here, **t_here})
                tgt = None
                if regular and now.time() >= DECISION_TIME and acct.s.get("last_decision") != today:
                    tgt = dict(opt_tgt) if opt_tgt is not None else _strategy_targets(panel, p)
                    if p.get("type") == "claude_pick":
                        # A stale or broken pick means hold: selling everything into SPY and buying it back the
                        # next night would pay two rounds of costs and short-term tax (review, Dec 22).
                        from . import claude_pick
                        tgt = claude_pick.fresh(p, now.date())
                        if tgt is None and acct.positions():
                            report["warnings"].append(f"{comp.get('name', cid)} held: no fresh pick")
                        elif tgt is None:
                            tgt = dict(claude_pick.FIRST_DAY)   # first day with nothing to hold: start in the market
                    if p.get("type") == "insider" and not _insider_data_ok():
                        # The insider-data download failed: its fallback (all SPY) would sell every whale pick.
                        report["warnings"].append(f"{_who(s, cid, comp)} waited: insider data didn't download")
                        tgt = None
                    gap = sum(w for k, w in tgt.items() if k != "_roll" and w > 0 and k not in t_here) if tgt is not None else 0
                    if gap > 0.25:   # most of the plan has no price: wait for the next tick instead of deciding blind
                        report["warnings"].append(f"{_who(s, cid, comp)} waited: no live price for {gap:.0%} of its plan")
                        tgt = None
                if tgt is not None:
                    # A changed strategy (a family member's new monthly recipe, a new Claude's Pick) gets one full rebalance.
                    sig = json.dumps(p, sort_keys=True)
                    band = band_for(p, today, acct.s.get("last_decision")) if acct.s.get("params_sig", sig) == sig else 0.01
                    acct.s["params_sig"] = sig
                    tgt = step.decide(acct, tgt, t_here, q_here, ts, today, p, comp.get("goal"), meta, band, s.get("rules"))
                    acct.s["last_targets"] = {k: round(v, 4) for k, v in tgt.items()}
                    acct.s["last_decision"] = today
                    eq = acct.equity()
                    mv = acct.market_value()
                    store.append(s["id"], cid, "holdings", [{"d": today, "w": {k: round(v / eq, 4) for k, v in mv.items() if eq and v / eq > 0.002}}])
            at, tax = after_tax_value(acct)
            point = {"t": ts, "equity": round(acct.equity(), 2), "after_tax": round(at, 2),
                     "cash": round(acct.cash, 2), "tax": tax["total"]}
            if ended:
                acct.s["final"] = {**point, "source": "live"}   # provisional: arena.final replaces it with official closes
            new_trades = acct.s["trades"][n_trades:]
            store.append(s["id"], cid, "trades", new_trades)
            store.append(s["id"], cid, "equity", [point])
            acct.s["trades"] = acct.s["trades"][-300:]  # full history lives in the ledger
            store.save_state(s["id"], cid, acct.to_dict())
            srep["competitors"][cid] = {"equity": point["equity"], "after_tax": point["after_tax"],
                                        "new_trades": len(new_trades)}
        report["seasons"].append(srep)

    report["seconds"] = round(_time.time() - t0, 1)
    pub = public_report(report)
    site.build(pub)
    store.log_run({"t": report["time"], "session": sess, "seconds": report["seconds"], "source": report.get("quote_source"),
                   "trades": sum(c.get("new_trades", 0) for r in report["seasons"] for c in r["competitors"].values() if isinstance(c, dict)),
                   "warnings": pub["warnings"], **({"options": pub["options"]} if pub.get("options") else {})})
    return report


if __name__ == "__main__":
    import json

    when = datetime.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else None
    rep = tick(when)
    # Action logs are public: leave private leagues out of the printed report (warnings name League players by id).
    print(json.dumps(public_report(rep), indent=1))
