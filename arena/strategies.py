"""Signal generation: target portfolio weights from daily closes.

All three portfolios share one engine (momentum + trend regime + volatility
sizing) with different aggressiveness, set in config/strategies.json:
  * pick the top-N assets by blended momentum that are above their trend line
  * when the market regime (QQQ vs its moving average) turns down, rotate to
    the risk-off pool (gold, bonds, inverse ETFs, T-bills)
  * size the book to a volatility target, capped by max gross leverage
The broker then enforces real margin limits on top of this.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import Panel


# The settings features() reads. Its result is kept on the panel per these (performance scan P7, Dec 24): a tick
# asked for the same full-history signals for a bot's trade, its option roll and its page's Insights box.
_FEATURE_KEYS = ("mom_windows", "mom_weights", "trend_sma", "risk_on_pool", "skip_drop", "skip_days", "true_cov",
                 "fed_day_scale", "trend_band")
_FEATURE_MEMO = 8   # parameter sets kept per panel (a backtest sweep over many settings must not hold them all)


def features(panel: Panel, p: dict) -> dict:
    """Full-history momentum signals for these settings. Callers must not modify the frames in the result."""
    import json
    from collections import OrderedDict
    key = json.dumps({k: p.get(k) for k in _FEATURE_KEYS}, sort_keys=True, default=str)
    memo = panel._cached(("features",), OrderedDict)
    if key in memo:
        memo.move_to_end(key)
    else:
        memo[key] = _features(panel, p)
        while len(memo) > _FEATURE_MEMO:
            memo.popitem(last=False)
    return dict(memo[key])


def _banded_above(c: pd.DataFrame, sma: pd.DataFrame, band: float) -> pd.DataFrame:
    """Trend test with a band around the line (research, Dec 26; off unless `trend_band` is set): a stock counts as
    above its trend once it closes more than `band` above the line, and stays above until it closes more than `band`
    below it, so a price sitting on the line doesn't flip the test (and the trade) every day."""
    cv, sv = c.to_numpy(), sma.to_numpy()
    out = np.zeros(cv.shape, dtype=bool)
    state = np.zeros(cv.shape[1], dtype=bool)
    for i in range(cv.shape[0]):
        x, m = cv[i], sv[i]
        ok = np.isfinite(x) & np.isfinite(m)
        up, down = x > m * (1 + band), x < m * (1 - band)
        state = np.where(ok, np.where(state, ~down, up), False)
        out[i] = state
    return pd.DataFrame(out, index=c.index, columns=c.columns)


def _features(panel: Panel, p: dict) -> dict:
    c = panel.close
    mom = sum(w * (c / c.shift(n) - 1) for n, w in zip(p["mom_windows"], p["mom_weights"]))
    sma = c.rolling(p["trend_sma"], min_periods=p["trend_sma"]).mean()
    vol = panel.vol(20)
    qqq_sma = c["QQQ"].rolling(p["trend_sma"]).mean()
    spy_200 = c["SPY"].rolling(200).mean()
    regime = (c["QQQ"] > qqq_sma) & (c["SPY"] > spy_200 * 0.97)
    pool = [s for s in p.get("risk_on_pool", []) if s in c.columns]
    breadth = (c[pool] > sma[pool]).mean(axis=1) if pool else None
    above = _banded_above(c, sma, p["trend_band"]) if p.get("trend_band") else c > sma
    out = {"mom": mom, "above": above, "vol": vol, "regime": regime, "vix": c.get("^VIX"), "breadth": breadth}
    if p.get("skip_drop"):
        out["short"] = c / c.shift(p.get("skip_days", 10)) - 1
    if p.get("true_cov"):
        out["rets"] = np.log(c).diff()
    if p.get("fed_day_scale"):
        out["fed"] = _fed_eve(c.index)
    return out


def _fed_eve(index) -> pd.Series:
    """True on the trading day before a Fed rate decision and on the day itself (research knob, Dec 21; dates
    from data/events.json, which starts in 2021)."""
    import json
    from . import config
    f = config.ROOT / "data" / "events.json"
    try:   # overlaid from main without CI (review M2): an unreadable calendar means no Fed days, never a crash
        days = {e["date"] for e in json.loads(f.read_text()).get("events", []) if e["kind"] == "fed"} if f.exists() else set()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        days = set()
    s = pd.Series(index.strftime("%Y-%m-%d").isin(days), index=index)
    return s | s.shift(-1, fill_value=False)


def targets_at(f: dict, i: int, p: dict) -> dict:
    """Target weights using data through row i (a close)."""
    mom, above, vol = f["mom"].iloc[i], f["above"].iloc[i], f["vol"].iloc[i]
    risk_on = bool(f["regime"].iloc[i])
    if p.get("breadth_min") and f.get("breadth") is not None and np.isfinite(f["breadth"].iloc[i]):
        risk_on = risk_on and f["breadth"].iloc[i] >= p["breadth_min"]   # most of its pool must be trending up too
    pool = p["risk_on_pool"] if risk_on else p["risk_off_pool"]
    cands = [s for s in pool if s in mom.index and np.isfinite(mom[s]) and np.isfinite(vol.get(s, np.nan))
             and (s == "BIL" or (mom[s] > 0 and bool(above[s])))]
    if p.get("skip_drop") and "short" in f:
        # Crash guard: skip a leader that just fell hard (momentum leaders tend to crash fastest).
        sh = f["short"].iloc[i]
        cands = [s for s in cands if s == "BIL" or not (np.isfinite(sh.get(s, np.nan)) and sh[s] < -p["skip_drop"])]
    if not cands:
        return {}
    ranked = sorted(cands, key=lambda s: -mom[s])
    picks = ranked[: p["top_n"]] if risk_on else ranked[:1]
    if not risk_on and picks[0] == "BIL" and len(ranked) > 1:
        picks = [s for s in ranked if s != "BIL"][:1] or picks
    # Inverse-vol weights, then scale the book to the vol target.
    iv = np.array([1 / max(vol[s], 0.05) for s in picks])
    w = iv / iv.sum()
    port_vol = float(np.dot(w, [vol[s] for s in picks]))  # assumes correlation 1: conservative
    if p.get("true_cov") and "rets" in f and i >= 60 and len(picks) > 1:
        win = f["rets"].iloc[i - 59:i + 1][picks].dropna()
        if len(win) >= 40:
            cov = win.cov().values * 252
            port_vol = float(np.sqrt(w @ cov @ w))   # real correlations: diversified picks may carry more size
    max_gross = p["max_gross"] if risk_on else min(1.0, p["max_gross"])
    gross = min(max_gross, p["vol_target"] / max(port_vol, 1e-6))
    vix = f["vix"]
    if vix is not None and np.isfinite(vix.iloc[i]) and vix.iloc[i] > p.get("vix_level", 35):
        gross *= p.get("vix_scale", 0.6)  # fear regime: cut size (defaults keep the original rule)
    if p.get("fed_day_scale") and "fed" in f and bool(f["fed"].iloc[i]):
        gross *= p["fed_day_scale"]       # research knob: smaller book into a Fed decision (off by default)
    out = {s: float(wi * gross) for s, wi in zip(picks, w)}
    if p.get("max_weight"):   # Real-Money rules (Dec 28): no single holding above max_weight (off by default)
        out = {s: min(v, p["max_weight"]) for s, v in out.items()}
    if p.get("cash_to_bil"):  # money the book doesn't use waits in T-bills instead of cash (off by default)
        spare = 0.99 - sum(out.values())
        if spare > 0.01:
            out["BIL"] = out.get("BIL", 0.0) + spare
    return out


def apply_lock_in(targets: dict, after_tax_value: float, goal: float | None, p: dict, equity: float | None = None) -> dict:
    """Goal reached: bank it. The goal amount moves to T-bills (BIL) and stays there; only the extra
    above the goal keeps trading, using the strategy's normal picks scaled down to that slice.
    (Owner's rule, Dec 20: don't stop at the goal, protect it and keep playing with the extra.)"""
    if not (goal and p.get("lock_in") and after_tax_value >= goal * p.get("lock_in_buffer", 1.0)):
        return targets
    eq = equity or after_tax_value
    safe = min(0.99, goal / eq)
    extra = max(0.0, 0.99 - safe)
    out = {s: w * extra for s, w in targets.items() if not s.startswith("_") and w * extra > 1e-4}
    if "_roll" in targets:
        out["_roll"] = targets["_roll"]
    out["BIL"] = out.get("BIL", 0.0) + safe
    return out


def bold_fraction(o: dict, after_tax_value: float, goal: float | None, default: float | None = None) -> float | None:
    """The bold-play options share for an account worth `after_tax_value` chasing `goal`: premium_frac x
    (needed gain / ref) ** power, clipped to [min, max]. None when `o` has no `bold` rule. The trading step
    (apply_bold_sizing) and the site's "Options bet" lines both use this one formula."""
    b = (o or {}).get("bold")
    if not (b and goal and after_tax_value > 0):
        return None
    need = max(0.0, goal / after_tax_value - 1.0)
    return min(b.get("max", 0.6), max(b.get("min", 0.1), o.get("premium_frac", default)
                                      * (need / b.get("ref", 9.0)) ** b.get("power", 0.5)))


def apply_bold_sizing(targets: dict, after_tax_value: float, goal: float | None, p: dict) -> dict:
    """Bold play for the options slice (research 02, Dec 21): on roll days, size the call-option slice by how far
    the account still is from its goal. Far away: bet the full slice; close: bet less, since a smaller win is enough.
    Optional `options.bold` = {"ref": 9.0, "power": 0.5, "min": 0.1, "max": 0.6}: slice = premium_frac *
    (needed gain / ref) ** power, clipped to [min, max]. Off when `bold` is missing."""
    from .options import is_option
    b = (p.get("options") or {}).get("bold")
    if not (b and goal and after_tax_value > 0 and targets.get("_roll")):
        return targets
    opts = [k for k in targets if not k.startswith("_") and is_option(k)]
    if len(opts) != 1:
        return targets
    k = opts[0]
    pf = targets[k]
    new = bold_fraction(p["options"], after_tax_value, goal, pf)
    rest = 1.0 - pf
    f = (1.0 - new) / rest if rest > 1e-9 else 0.0
    out = {s: (w if s.startswith("_") else w * f) for s, w in targets.items()}
    out[k] = new
    return out


def _momentum(panel: Panel, p: dict) -> list[dict]:
    f = features(panel, p)
    return [targets_at(f, i, p) for i in range(len(panel.dates))]


def _fixed(panel: Panel, p: dict) -> list[dict]:
    return [dict(p["holdings"]) for _ in range(len(panel.dates))]


def _claude_pick(panel: Panel, p: dict) -> list[dict]:
    raise ValueError("Claude's Pick is decided nightly by judgment and has no backtest")


def _registry() -> dict:
    """Strategy types (architecture review, Dec 21): one function per type, panel and params in, one target dict
    per trading day out. A new kind of bot is one new function and one line here; nothing else in the engine
    changes. A params dict without a type is the momentum engine (Steady). Prediction markets (Crystal Ball) run
    on their own simulator in arena/predict.py."""
    return {"momentum": _momentum, "buy_hold": _fixed, "recipe": _fixed, "insider": insider_targets,
            "multi_asset": multi_asset_targets, "swing": swing_targets, "options_momentum": options_targets,
            "crypto_breakout": crypto_breakout_targets, "rebound": rebound_targets,
            "portable_alpha": portable_alpha_targets, "claude_pick": _claude_pick}


def target_series(panel: Panel, p: dict) -> list[dict]:
    kind = p.get("type", "momentum")
    fn = _registry().get(kind)
    if fn is None:
        raise ValueError(f"unknown strategy type {kind!r}")
    return fn(panel, p)


def latest_targets(panel: Panel, p: dict) -> dict:
    """Today's targets from data through the last close (the live tick's decision)."""
    kind = p.get("type", "momentum")
    if kind == "claude_pick":
        from . import claude_pick
        return claude_pick.targets(p)
    if kind == "momentum":   # only the last row is needed: skip computing the whole history
        return targets_at(features(panel, p), len(panel.dates) - 1, p)
    fast = _LATEST.get(kind)
    if fast is not None:     # same answer as target_series(panel, p)[-1] (tests/test_latest_targets.py), less work
        return fast(panel, p)
    return target_series(panel, p)[-1]


# Fast paths for latest_targets (performance review, Dec 23). The live tick needs only today's row, but rebuilding
# every past day cost seconds per tick. Each function below gives exactly the last row of its full-history
# function, by doing only the work that row depends on, with the same full-panel signals.
def _last_period_start(dates, key) -> int:
    """Index of the first trading day in the last period (same month, same ISO week ...) of `dates`."""
    last = key(dates[-1])
    i = len(dates) - 1
    while i > 0 and key(dates[i - 1]) == last:
        i -= 1
    return i


def _insider_latest(panel: Panel, p: dict, today=None) -> dict:
    # insider_targets refreshes on the first day of each month and holds that until the month ends: only this
    # month's first day matters.
    # `today` (the live tick's date, Dec 23): on the first trading day of a month the price history still ends
    # last month, so without it the tick would buy last month's picks for one day and swap them out the next
    # (Season 1 starts on Jan 4, the first trading day of January). With it, a tick in a month the history has
    # not reached yet decides that month's picks now: filings through last night, liquidity from the last close.
    try:
        df = insider_purchases()
    except FileNotFoundError:
        return {p["fallback"]: 0.99} if p.get("fallback") else {}
    i = _last_period_start(panel.dates, lambda d: (d.year, d.month))
    day = panel.dates[i]
    last = panel.dates[-1]
    if today is not None and (today.year, today.month) > (last.year, last.month):
        i, day = len(panel.dates) - 1, pd.Timestamp(today)
    first = panel.close.apply(lambda c: c.first_valid_index()) if p.get("skip_ipo_days") else None
    picks = whale_picks(df, _recent_rows(panel.close).iloc[i], _recent_rows(panel.adv()).iloc[i], day, p, first)
    n = p.get("top_n", 8)
    cur = {t: 1.0 / n for t in picks}
    spare = 1.0 - sum(cur.values())
    if spare > 1e-6 and p.get("fallback"):
        cur[p["fallback"]] = cur.get(p["fallback"], 0) + spare * 0.99
    return dict(cur)


def _multi_asset_latest(panel: Panel, p: dict) -> dict:
    # multi_asset_targets builds its book from scratch on the first day of each week or month and holds it to
    # the next: only the last period's first day matters.
    assets, rets, ok = _multi_asset_signals(panel, p)
    i = _last_period_start(panel.dates, _refresh_key(p.get("refresh", "weekly")))
    return dict(_multi_asset_book(assets, rets, ok, i, p))


def _options_latest(panel: Panel, p: dict) -> dict:
    # options_targets: the momentum book for today, plus which call is held. The held call depends on every
    # earlier roll, but a roll only needs the momentum leader on the roll day, so momentum targets are computed
    # for roll days and today (about one day in 40) instead of every day. Same loop, same decisions.
    from datetime import timedelta
    from . import options as opt
    from .broker import margin_reqs
    o = p["options"]
    bp = {k: v for k, v in p.items() if k != "type"}
    f = features(panel, bp)
    last = len(panel.dates) - 1
    cur, roll = None, False
    for i, day in enumerate(panel.dates):
        d = day.date()
        roll = cur is None or (opt.parse(cur)[1] - d).days <= o.get("roll_dte", 7)
        if roll:
            t = targets_at(f, i, bp)
            leader = next((s for s, w in sorted(t.items(), key=lambda kv: -kv[1])
                           if s != "BIL" and not s.endswith("-USD") and s in o.get("underlyings", [s])), None)
            if leader:
                S = float(panel.close[leader].iloc[i])
                cur = opt.make_symbol(leader, opt.expiry_on_or_after(d + timedelta(days=o.get("dte", 45))), "C",
                                      opt.round_strike(S * (1 + o.get("otm", 0.1)), S))
            else:
                cur = None
    t = dict(targets_at(f, last, bp))
    pf = o.get("premium_frac", 0.25) if cur else 0.0
    t = {k: v * (1 - pf) for k, v in t.items()}
    cap = o.get("max_margin_use")
    if cap:
        used = sum(w * margin_reqs(k)[0] for k, w in t.items())
        if pf + used > cap and used > 0:
            f_ = max(0.0, cap - pf) / used
            t = {k: v * f_ for k, v in t.items()}
    if cur:
        t[cur] = pf
    t["_roll"] = roll
    return t


_LATEST = {"buy_hold": lambda panel, p: dict(p["holdings"]), "recipe": lambda panel, p: dict(p["holdings"]),
           "insider": _insider_latest, "multi_asset": _multi_asset_latest, "options_momentum": _options_latest,
           "swing": lambda panel, p: _swing_latest(panel, p)}


# ---------------------------------------------------------------- family recipes
# A recipe is a fixed portfolio someone describes in plain English, for example
# "half Apple, a quarter Disney, a quarter Bitcoin, sell anything down 15%":
#   {"type": "recipe", "holdings": {"AAPL": 0.5, "DIS": 0.25, "BTC-USD": 0.25},
#    "rebalance": "never" | "weekly" | "monthly" | "quarterly" | "drift",
#    "trailing_stop": 0.15 (or 1.0 for none), "stay_out_after_stop": true}
# Unassigned weight stays in cash. No code from users. Owner decision Dec 24 (The League): weights may add up to
# more than 100% (margin), be negative (a short), and "option_legs" buys calls and puts (arena/options.py).
REBALANCE_CHOICES = ("never", "weekly", "monthly", "quarterly", "drift")


def _period(day: str, how: str):
    y, m, d = (int(x) for x in day[:10].split("-"))
    if how == "monthly":
        return (y, m)
    if how == "quarterly":
        return (y, (m - 1) // 3)
    import datetime as _dt
    return _dt.date(y, m, d).isocalendar()[:2]  # weekly


def band_for(p: dict, day: str, prev_day: str | None) -> float:
    """Rebalance band for this decision. Recipes only rebalance on their schedule."""
    if p.get("type") == "portable_alpha":
        # Back to target on the first decision of each refresh period; in between, only a big drift trades.
        how = p.get("refresh", "weekly")
        if prev_day is None or _period(day, how) != _period(prev_day, how):
            return p.get("rebalance_band", 0.02)
        return p.get("drift_band", 0.15)
    if p.get("type") != "recipe":
        return p.get("rebalance_band", 0.05)
    how = p.get("rebalance", "never")
    if how == "never":
        return 1.0                      # buy once, then let it ride
    if how == "drift":
        return p.get("rebalance_band", 0.05)
    if prev_day is None or _period(day, how) != _period(prev_day, how):
        return 0.01                     # first decision of a new week/month/quarter
    return 1.0


def apply_exits(targets: dict, state: dict, p: dict, day: str | None = None) -> dict:
    """"Sell if it drops X%" means sold for good: keep stopped-out holdings out of a recipe.
    With park_in (e.g. SPY), a stopped holding's money waits in that fund and the holding comes back at the
    next scheduled rebalance."""
    if p.get("type") != "recipe":
        return targets
    if p.get("park_in"):
        how = p.get("rebalance", "never")
        cur = str(_period(day, how)) if day and how in ("weekly", "monthly", "quarterly") else "season"
        parked = state.setdefault("parked", {})
        for sym in state.get("stopped", {}):
            parked.setdefault(sym, cur)
        for sym in [s for s, per in parked.items() if per != cur]:
            parked.pop(sym)
            state.get("stopped", {}).pop(sym, None)   # next period: allowed back in at its target weight
        out = {k: v for k, v in targets.items() if k not in parked}
        moved = sum(v for k, v in targets.items() if k in parked)
        if moved:
            out[p["park_in"]] = out.get(p["park_in"], 0) + moved
        return out
    if not p.get("stay_out_after_stop", True):
        return targets
    exited = state.setdefault("exited", [])
    for sym in state.get("stopped", {}):
        if sym not in exited:
            exited.append(sym)
    return {k: v for k, v in targets.items() if k not in exited}


def park_proceeds(acct, fills: list, p: dict, prices: dict, when: str, meta: dict | None = None) -> None:
    """After a stop-loss sale, move the money straight into the recipe's parking fund (e.g. SPY)."""
    park = p.get("park_in")
    if not park or not fills or not prices.get(park):
        return
    cash = sum(abs(f["qty"]) * f["price"] - f.get("fees", 0) for f in fills if f)
    spend = min(cash, acct.cash) * 0.995
    if spend > 50:
        m = (meta or {}).get(park, {})
        acct.trade(park, spend / prices[park], prices[park], when, f"parked in {park} after a stop", m.get("adv"), m.get("vol"))


LEAGUE_SEASON = "family-league"
MAX_SHORT = 0.5          # one short at most 50% of the account (a sanity cap for a family game)
MAX_SHORTS = 1.0         # all shorts together at most 100%
MAX_OPTIONS = 0.6        # all option bets together at most 60% (Moonshot's biggest bet)
RESERVED = {"orders": "orders (limit, stop-loss and take-profit orders) are not available yet"}
# League tier 2 (owner approved Dec 29, "I approve jan 2"): defined-risk spreads (a "sell" leg paired with a "buy"
# leg) and LEAPS on margin ("margin": true) for recipes entered by the Jan 2 deadline, trading from the official
# League's first day. The one line to move: before this date recipes using them are refused ("available from ...")
# and the live tick does not trade them (the practice run, which ends Jan 3, never does). Backtests always may.
TIER2_FROM = "2027-01-04"
LEAGUE_START = "2027-01-04"   # when a recipe entered now first trades (config/seasons/family-league.json "start")


def tier2_from() -> str:
    return TIER2_FROM


def tier2_on(day) -> bool:
    """Are spreads and LEAPS on margin switched on for a recipe trading on `day` (a date or YYYY-MM-DD)?"""
    return str(day)[:10] >= tier2_from()


def recipe_start(today=None) -> str:
    """The first day a recipe entered today trades: the League's opening day, or today once it is under way."""
    from datetime import date
    return max(str(today or date.today())[:10], LEAGUE_START)


def _tier2_word() -> str:
    from datetime import date
    d = date.fromisoformat(tier2_from())
    return f"{d.strftime('%b')} {d.day}"


def league_rules() -> dict:
    """The League's season rules (config/seasons/family-league.json), used to check a recipe."""
    import json
    from . import config
    f = config.CONFIG_DIR / "seasons" / f"{LEAGUE_SEASON}.json"
    return json.loads(f.read_text()).get("rules", {}) if f.exists() else {}


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x


def recipe_legs(p: dict) -> list:
    legs = p.get("option_legs") if isinstance(p, dict) else None
    return legs if isinstance(legs, list) else []


def _short_initial(sym: str) -> float:
    """Reg T and FINRA 4210 for a short at $5 a share or more: the initial requirement as a share of its value."""
    from . import config
    m = config.arena()["margin"]
    lev = abs(config.sym_info(sym).get("leverage", 1) or 1)
    return max(m["initial_req"], min(1.0, m["short_maint_req"] * lev))


def margin_use(p: dict) -> float:
    """Share of the account a recipe needs as margin on day one (Reg T): 50% of each stock or fund bought (more for
    a leveraged fund, 100% for crypto), 50% of each short (more for a leveraged fund), 100% of each option (options
    have no loan value; a LEAPS bought on margin 75%; a spread its maximum loss, which is its weight). Over 100% is
    more than the broker allows."""
    from .broker import margin_reqs
    from .options import LEAPS_REQ
    h = p.get("holdings") or {}
    used = sum(w * margin_reqs(k)[0] if w > 0 else -w * _short_initial(k) for k, w in h.items() if _num(w))
    return used + sum(float(l["weight"]) * (LEAPS_REQ if l.get("margin") is True else 1.0) for l in recipe_legs(p)
                      if isinstance(l, dict) and _num(l.get("weight")) and str(l.get("side", "buy")).lower() != "sell")


def leg_problems(leg, universe: dict, name: str = "") -> list[str]:
    """Problems with one option bet; `name` (the underlying, or "" for logs that must not name symbols) prefixes them."""
    who = f"option on {name}" if name else "an option"
    if not isinstance(leg, dict):
        return ["each option must be a JSON object"]
    errs = []
    side = leg.get("side", "buy")
    if side not in ("buy", "sell"):
        errs.append(f'{who}: side must be "buy" or "sell"')
    sell = side == "sell"
    u = leg.get("under")
    info = universe.get(u) if isinstance(u, str) else None
    if info is None:
        errs.append(f"{who}: its stock or fund is not in config/universe.json")
    elif info.get("class") in ("crypto", "cash"):
        errs.append(f"{who}: options are only on stocks and funds (not crypto or T-bills)")
    if str(leg.get("kind", "call")).lower() not in ("call", "put"):
        errs.append(f'{who}: kind must be "call" or "put"')
    otm = leg.get("otm", 0.0)
    if not _num(otm) or not -0.5 <= otm <= (0.9 if str(leg.get("kind")).lower() == "put" else 1.0):
        errs.append(f"{who}: otm (how far from today's price) must be from -0.5 to 1.0 (0.9 for puts)")
    months = leg.get("months", 1)
    if not _num(months) or not 0.5 <= months <= 12:
        errs.append(f"{who}: months must be from 0.5 to 12")
    w = leg.get("weight")
    if sell:
        if "weight" in leg:
            errs.append(f"{who}: a sold leg has no weight of its own (the bought leg's weight is the spread's most it can lose)")
    elif not _num(w) or not 0 < w <= MAX_OPTIONS:
        errs.append(f"{who}: weight must be above 0 and at most {MAX_OPTIONS:.0%}")
    if "margin" in leg and not isinstance(leg["margin"], bool):
        errs.append(f"{who}: margin must be true or false")
    elif leg.get("margin") is True:
        if sell:
            errs.append(f"{who}: only a bought option (a LEAPS) can be bought on margin")
        elif not _num(months) or months < 9:
            errs.append(f"{who}: only LEAPS (more than 9 months to expiry: months 9 or more) can be bought on margin")
    roll = leg.get("roll", "expiry")
    if roll != "expiry" and not (isinstance(roll, int) and not isinstance(roll, bool) and 0 < roll <= 30
                                 and _num(months) and roll < months * 30.4):
        errs.append(f'{who}: roll must be "expiry" or a number of days before expiry (1 to 30, inside its life)')
    return errs


def spread_problems(legs: list, on: str | None = None, named: bool = True) -> list[str]:
    """Problems with a recipe's sold legs and LEAPS margin (League tier 2, owner Dec 29), in plain English. A sold
    leg must be one half of a defined-risk spread: paired with a bought leg of the same type, underlying and months
    (so the same expiry and number of contracts) that fully covers it; naked short options are refused. `on`: the
    first day the recipe would trade (before tier2_from() these are refused). `named` False words them without
    symbols (the roster check's public logs)."""
    legs = [l for l in legs if isinstance(l, dict)]
    errs = []
    who = (lambda l: f"option on {l.get('under', '?')}") if named else (lambda l: "an option")
    sells = [l for l in legs if l.get("side") == "sell"]
    margin = [l for l in legs if l.get("margin") is True]
    if (sells or margin) and on is not None and on < tier2_from():
        errs.append(f"selling options (spreads) and LEAPS on margin are available from {_tier2_word()}")
    seen = set()
    for s in sells:
        key = (s.get("under"), str(s.get("kind", "call")).lower())
        if key in seen:
            errs.append(f"{who(s)}: two sold {key[1]}s on the same stock (a spread has one sold leg)")
        seen.add(key)
        buys = [l for l in legs if l.get("side", "buy") == "buy" and (l.get("under"), str(l.get("kind", "call")).lower()) == key]
        if not buys:
            errs.append(f"{who(s)}: a sold {key[1]} needs a bought {key[1]} on the same stock and expiry to cover it "
                        "(selling options on their own, naked, is not allowed)")
            continue
        b = buys[0]
        if b.get("months", 1) != s.get("months", 1):
            errs.append(f"{who(s)}: the sold and bought {key[1]}s must end on the same date (the same months)")
        if s.get("roll", b.get("roll", "expiry")) != b.get("roll", "expiry"):
            errs.append(f"{who(s)}: the sold leg rolls with the bought one (leave out its roll, or make it the same)")
        if _num(b.get("otm", 0.0)) and _num(s.get("otm", 0.0)) and abs(float(b.get("otm", 0.0)) - float(s.get("otm", 0.0))) < 0.02:
            errs.append(f"{who(s)}: the two strikes must be at least 2% apart (otm)")
        if b.get("margin") is True:
            errs.append(f"{who(s)}: a spread's bought leg can't be on margin (a spread is paid in cash)")
    return errs


def check_recipe(p: dict, universe: dict, rules: dict | None = None, on: str | None = None) -> list[str]:
    """Problems with a recipe, in plain English (empty list = OK). `rules`: the season's rules (The League's by
    default). Owner decision Dec 24: The League allows margin (weights over 100%), shorts (negative weights) and
    bought calls and puts ("option_legs"), within the same Reg T limit the bots' broker uses. Tier 2 (Dec 29):
    defined-risk spreads and LEAPS on margin, refused if `on` (the first day it trades: by default the League's
    opening day, or today once it is under way) is before tier2_from()."""
    rules = league_rules() if rules is None else rules
    on = recipe_start() if on is None else on
    errs = []
    h = p.get("holdings") or {}
    legs = recipe_legs(p)
    if p.get("type") != "recipe":
        errs.append("type must be 'recipe'")
    if not h and not legs:
        errs.append("needs at least one holding")
    for k, why in RESERVED.items():
        if k in p:
            errs.append(why)
    for sym, w in h.items():
        if sym not in universe:
            errs.append(f"{sym} is not in config/universe.json yet (add it, then let the nightly job fetch its history)")
        if not _num(w) or w == 0:
            errs.append(f"{sym} needs a weight: a positive number to buy, negative to sell short")
        elif w < 0:
            if rules.get("allow_short") is not True:
                errs.append(f"{sym}: this season does not allow shorts (negative weights)")
            elif universe.get(sym, {}).get("class") == "crypto":
                errs.append(f"{sym}: crypto can't be sold short")
            elif w < -MAX_SHORT:
                errs.append(f"{sym}: a short can be at most {MAX_SHORT:.0%} of the account")
    nums = {k: w for k, w in h.items() if _num(w)}
    longs = sum(w for w in nums.values() if w > 0)
    shorts = -sum(w for w in nums.values() if w < 0)
    opt_w = sum(float(l["weight"]) for l in legs if isinstance(l, dict) and _num(l.get("weight"))
                and l.get("side", "buy") != "sell")
    if shorts > MAX_SHORTS + 1e-4:
        errs.append(f"shorts add up to more than {MAX_SHORTS:.0%}")
    if p.get("option_legs") is not None and not isinstance(p.get("option_legs"), list):
        errs.append("option_legs must be a list")
    if legs and rules.get("allow_options") is False:
        errs.append("this season does not allow options")
    seen = set()
    for leg in legs:
        errs += leg_problems(leg, universe, leg.get("under", "?") if isinstance(leg, dict) else "?")
        if isinstance(leg, dict) and leg.get("side", "buy") == "buy":
            key = (leg.get("under"), str(leg.get("kind", "call")).lower())
            if key in seen:
                errs.append(f"{key[0]}: two {key[1]} bets on the same stock (make it one, with the weights added)")
            seen.add(key)
    errs += spread_problems(legs, on)
    if opt_w > MAX_OPTIONS + 1e-4:
        errs.append(f"option bets add up to more than {MAX_OPTIONS:.0%}")
    if rules.get("allow_margin") is False and longs + opt_w > 1.0001:
        errs.append("weights add up to more than 100% (recipes can't borrow in this season)")
    cap = rules.get("max_gross")
    if rules.get("allow_margin") is False and longs + opt_w > 1.0001:
        pass   # already said: no borrowing in this season
    elif cap is not None and longs + shorts + opt_w > cap + 1e-4:
        errs.append(f"longs, shorts and options add up to more than {cap:.0%} of the account (the season's limit)")
    if rules.get("allow_margin") is not False:
        used = margin_use(p)
        if used > 1.0001:
            errs.append(f"needs {used:.0%} of the account as margin; the broker allows 100% (Reg T: borrow up to "
                        "half of what stocks and funds cost, less for leveraged funds and shorts, nothing for options "
                        "or crypto)")
    if p.get("rebalance", "never") not in REBALANCE_CHOICES:
        errs.append(f"rebalance must be one of {', '.join(REBALANCE_CHOICES)}")
    stop = p.get("trailing_stop", 1.0)
    if not (0.02 <= stop <= 1.0):
        errs.append("trailing_stop must be between 0.02 and 1.0 (1.0 = no stop)")
    if p.get("stop_basis", "trailing") not in ("trailing", "purchase"):
        errs.append("stop_basis must be trailing or purchase")
    if p.get("park_in") and p["park_in"] not in universe:
        errs.append(f"park_in {p['park_in']} is not in the universe")
    return errs


def margin_call_drop(p: dict) -> float | None:
    """How far everything the recipe owns would have to fall together, from day one, before a margin call (equity
    under FINRA's 25% maintenance of what it owns, more for leveraged funds). None when it doesn't borrow."""
    from .broker import margin_reqs
    h = {k: w for k, w in (p.get("holdings") or {}).items() if _num(w) and w > 0}
    opt_w = sum(float(l["weight"]) for l in recipe_legs(p) if isinstance(l, dict) and _num(l.get("weight")))
    L = sum(h.values())
    if L + opt_w <= 1.0 + 1e-9 or L <= 0:
        return None
    m = sum(w * margin_reqs(k)[1] for k, w in h.items()) / L
    # equity after a drop d (options at zero): 1 - opt_w - L*d ... must stay above m * L * (1 - d)
    d = (1 - opt_w - m * L) / (L * (1 - m))
    return max(0.0, min(1.0, d))


def short_call_rise(w: float, sym: str) -> float:
    """How far one short's price would have to rise (everything else flat) before its margin call."""
    from . import config
    m = min(1.0, config.arena()["margin"]["short_maint_req"] * abs(config.sym_info(sym).get("leverage", 1) or 1))
    s_ = -w
    return (1 - m * s_) / ((1 + m) * s_)


def _risk_lines(p: dict) -> list[str]:
    """Kid-friendly words for borrowing, shorts and options (owner decision Dec 24)."""
    from . import config
    cfg = config.arena()["margin"]
    cash0 = config.arena()["starting_cash"]
    h = {k: w for k, w in (p.get("holdings") or {}).items() if _num(w)}
    legs = [l for l in recipe_legs(p) if isinstance(l, dict)]
    longs = sum(w for w in h.values() if w > 0)
    opt_w = sum(float(l.get("weight", 0)) for l in legs if _num(l.get("weight")))
    out = []
    loan = longs + opt_w - 1.0
    if loan > 0.005:
        d = margin_call_drop(p)
        out.append(f"It borrows about ${loan * cash0:,.0f} on margin ({loan:.0%} of the account). Borrowing costs "
                   f"{cfg['annual_rate']:.2%} a year in interest (about ${loan * cash0 * cfg['annual_rate'] / 12:,.0f} a month). "
                   "Gains and losses both get bigger."
                   + (f" If everything it owns fell about {d:.0%} together, the broker would force sales to cover "
                      "the loan (a margin call)." if d is not None else ""))
    for sym, w in sorted(((k, w) for k, w in h.items() if w < 0), key=lambda kv: kv[1]):
        r = short_call_rise(w, sym)
        out.append(f"Sells {sym} short ({-w:.0%}): it borrows shares and sells them, so it makes money if {sym} falls "
                   f"and loses if it rises. A price can rise without limit, so a short can lose more than you put in. "
                   f"It pays a borrow fee ({cfg['short_borrow_rate']:.1%} a year) and pays the lender any dividend. "
                   f"If {sym} rose about {r:.0%}, the broker would buy it back for you (a margin call).")
    from .options import split_legs
    singles, pairs = split_legs(legs)

    def where(leg):
        call, otm = str(leg.get("kind", "call")).lower() != "put", float(leg.get("otm", 0))
        return ("at today's price" if abs(otm) < 0.005 else
                f"{abs(otm):.0%} {'above' if (otm > 0) == call else 'below'} today's price")

    def again(leg, what="it buys new ones"):
        roll = leg.get("roll", "expiry")
        return (f"when they expire {what} the same way" if roll == "expiry"
                else f"{roll} days before they expire it closes them and {what.replace('it ', '')} the same way")

    for leg in singles:
        call = str(leg.get("kind", "call")).lower() != "put"
        months = float(leg.get("months", 1))
        line = (f"Buys {'calls' if call else 'puts'} on {leg.get('under')} worth {float(leg.get('weight', 0)):.0%} of the "
                f"account, with a strike {where(leg)}, ending about {months:g} month{'s' if months != 1 else ''} out; {again(leg)}. "
                f"{'Calls' if call else 'Puts'} pay off only if {leg.get('under')} "
                f"{'rises above' if call else 'falls below'} the strike: options can expire worthless, and then that money is gone.")
        if leg.get("margin") is True:
            loan = float(leg.get("weight", 0)) * 0.25
            line += (f" They are LEAPS (more than 9 months to go), so it may borrow up to a quarter of their cost on "
                     f"margin (about ${loan * cash0:,.0f}) at {cfg['annual_rate']:.2%} a year. If the loan grows past a "
                     "quarter of what they're worth, or once 9 months or fewer are left (then they can't be borrowed "
                     "against), the broker asks for the money back (a margin call).")
        out.append(line)
    from .options import SPREAD_NAMES
    for buy, sell in pairs:
        u, call = buy.get("under"), str(buy.get("kind", "call")).lower() != "put"
        word = "call" if call else "put"
        b_otm, s_otm = float(buy.get("otm", 0)), float(sell.get("otm", 0))
        b_k = b_otm if call else -b_otm   # strike above today's price, as a share (puts count otm downwards)
        s_k = s_otm if call else -s_otm
        typ = ("bull_call" if b_k < s_k else "bear_call") if call else ("bear_put" if b_k > s_k else "short_put")
        credit = typ in ("short_put", "bear_call")
        months = float(buy.get("months", 1))
        w = float(buy.get("weight", 0))
        first = (f"buys the {word} with a strike {where(buy)} and sells the {word} with a strike {where(sell)}" if not credit
                 else f"sells the {word} with a strike {where(sell)} and buys the {word} with a strike {where(buy)}")
        line = (f"{SPREAD_NAMES[typ]} on {u}: it {first}, both ending about {months:g} month{'s' if months != 1 else ''} "
                f"out, as one bet; {again(buy, 'it opens a new one')}. ")
        risk = f"{w:.0%} of the account (about ${w * cash0:,.0f})"
        if credit:
            good = "stays above" if typ == "short_put" else "stays below"
            line += (f"It collects cash up front and keeps it if {u} {good} the sold strike: the most it can make is "
                     f"that cash. The most it can lose, the gap between the strikes less the cash collected, is set at "
                     f"{risk} and held aside in cash, as collateral, until the spread ends.")
        else:
            good = "rises" if typ == "bull_call" else "falls"
            line += (f"The most it can lose is what it pays, set at {risk}. It makes money if {u} {good} past the "
                     "strike it bought; the most it can make is the gap between the strikes less what it paid.")
        line += f" The bought {word} covers the sold one, so the risk has a limit."
        out.append(line)
    rr = {buy.get("under") for buy, sell in pairs if str(buy.get("kind", "call")).lower() == "put"
          and float(sell.get("otm", 0)) < float(buy.get("otm", 0))}
    calls = {l.get("under") for l in legs if str(l.get("kind", "call")).lower() != "put" and l.get("side", "buy") == "buy"}
    for u in sorted(x for x in rr & calls if x):
        out.append(f"Together, the short put spread and the call on {u} make a defined-risk risk reversal: the put "
                   f"spread's cash helps pay for the call, a rise in {u} pays through the call, and a fall can cost "
                   "at most the put spread's limit plus what the call cost.")
    if legs:
        out.append("Options are paid in cash, never with borrowed money" + (" (except LEAPS on margin)" if any(
            l.get("margin") is True for l in singles) else "") + ": when the cash runs out, it sells a little of "
                   "its stocks and funds to pay for new ones." + (" At expiry each option is settled in cash at what "
                   "it is worth then (no shares change hands)." if pairs else ""))
    return out


def describe_recipe(p: dict) -> str:
    """Plain-English readback to send back to the family member for approval."""
    h = p["holdings"]
    legs = recipe_legs(p)
    longs = {k: w for k, w in h.items() if w > 0}
    shorts = {k: w for k, w in h.items() if w < 0}
    parts = [f"{w:.0%} {sym}" for sym, w in sorted(longs.items(), key=lambda kv: -kv[1])]
    cash = 1 - sum(longs.values()) - sum(float(l.get("weight", 0)) for l in legs if isinstance(l, dict))
    if cash > 0.005:
        parts.append(f"{cash:.0%} cash")
    lines = ["Buys at the opening bell: " + (", ".join(parts) if parts else "nothing but its options") + "."]
    if shorts:
        lines.append("Sells short: " + ", ".join(f"{-w:.0%} {sym}" for sym, w in sorted(shorts.items(), key=lambda kv: kv[1])) + ".")
    how = p.get("rebalance", "never")
    lines.append({"never": "Then it holds. No rebalancing.",
                  "weekly": "Every week it trades back to those percentages.",
                  "monthly": "Every month it trades back to those percentages.",
                  "quarterly": "Every 3 months it trades back to those percentages.",
                  "drift": f"Whenever a holding drifts more than {p.get('rebalance_band', 0.05):.0%} from its target, it trades back."}[how])
    stop = p.get("trailing_stop", 1.0)
    if stop < 1.0:
        ref = "what it paid" if p.get("stop_basis") == "purchase" else "its highest price"
        if p.get("park_in"):
            again = f"and moves that money into {p['park_in']} until the next rebalance, when the holding comes back"
        elif p.get("stay_out_after_stop", True):
            again = "and stays out for the rest of the season"
        else:
            again = "and may buy it back a week later"
        lines.append(f"If any holding falls {stop:.0%} below {ref}, it sells that holding {again}.")
        if shorts:
            sref = "where it sold" if p.get("stop_basis") == "purchase" else "its lowest price"
            lines.append(f"If a short rises {stop:.0%} above {sref}, it buys it back the same way.")
    lines += _risk_lines(p)
    return " ".join(lines)


# ---------------------------------------------------------------- whale watcher
# Follows "whale clusters" of insider buying: 2+ different company insiders buying
# their own stock in the open market, $1M+ in total, within 30 days. Uses SEC Form 4
# filings by FILING date (when the public could see them), so there is no look-ahead.
# On the first trading day of each month it picks the biggest clusters among liquid
# stocks and holds them equally weighted until the next month; unused slots go to SPY.
_PURCHASES = None
# Columns of the insider-data files. The bot uses the first five. The extras (added Dec 22, for research:
# normalized officer title, company CIK, average price paid, shares outstanding, market cap at filing time)
# are empty when unknown and absent from older releases; they never change the picks.
INSIDER_BASE_COLUMNS = ["filed", "ticker", "owner", "role", "value"]
INSIDER_EXTRA_COLUMNS = {"title": str, "issuer_cik": str, "price": float, "shares_out": float, "mcap": float}


# Data-quality guards (Dec 23). Filings carry filer typos that no parser can undo: a total typed into the
# price-per-share box, preferred shares priced on the common stock's ticker, private companies with the ticker
# NONE. One row in Nov 2026 "bought" $104 billion of a small company; summed into a cluster it would top the
# month's ranking. These rows never count (scripts/fetch_insiders.py drops them too; this also guards older
# releases):
NOT_TICKERS = {"NONE", "NA", "N-A", "N/A", "NULL", "TBD", "PRIVATE"}   # filings for companies with no listed stock
TICKER_RE = r"[A-Z][A-Z0-9-]{0,6}"
INSIDER_MAX_FILING_USD = 5e9    # far above any real open-market insider purchase (the largest are about $3B)
INSIDER_MAX_PRICE = 1e6         # a price paid per share above every listed share (Berkshire A is under $1M)
INSIDER_MAX_DAYS_VOLUME = 10    # whale_picks: one filing worth more than 10 days of the stock's trading


def implausible_purchases(df):
    """True for rows that can't be a real open-market purchase of a listed stock: no or bad ticker, no or
    non-positive value, more than INSIDER_MAX_FILING_USD, a price per share above INSIDER_MAX_PRICE, or more
    shares bought than the company had outstanding. Columns it lacks (price, shares_out) are skipped."""
    t = df["ticker"].astype("string").str.strip().str.upper()
    bad = t.isna() | ~t.str.fullmatch(TICKER_RE).fillna(False).astype(bool) | t.isin(NOT_TICKERS).fillna(False).astype(bool)
    v = pd.to_numeric(df["value"], errors="coerce")
    bad |= ~(v > 0) | (v > INSIDER_MAX_FILING_USD)
    if "price" in df.columns:
        px = pd.to_numeric(df["price"], errors="coerce")
        bad |= px > INSIDER_MAX_PRICE
        if "shares_out" in df.columns:
            bad |= (v / px.where(px > 0)) > pd.to_numeric(df["shares_out"], errors="coerce")
    return bad.astype(bool)


def insider_purchases():
    global _PURCHASES
    if _PURCHASES is None:
        import pandas as pd
        from .data import INSIDER_DIR
        files = [f for f in (INSIDER_DIR / "purchases.csv.gz", INSIDER_DIR / "recent.csv.gz") if f.exists()]
        if not files:
            raise FileNotFoundError("whale data missing: download the insider-data release into data/insiders/")
        df = pd.concat(pd.read_csv(f, dtype={"ticker": str, "owner": str, "title": str, "issuer_cik": str}) for f in files)
        for c, kind in INSIDER_EXTRA_COLUMNS.items():
            if c not in df.columns:
                df[c] = "" if kind is str else np.nan
            df[c] = df[c].fillna("") if kind is str else pd.to_numeric(df[c], errors="coerce")
        # Dedupe on the base columns only: a filing in both files (full rebuild + recent feed) counts once
        # even if only one copy has the extras filled. Keeps the first copy (purchases.csv.gz, the richer one).
        df = df.drop_duplicates([c for c in INSIDER_BASE_COLUMNS if c in df.columns])
        df = df[~implausible_purchases(df)]
        df["filed"] = pd.to_datetime(df["filed"])
        _PURCHASES = df.sort_values("filed").reset_index(drop=True)
    return _PURCHASES


def whale_picks(df, close_row, adv_row, day, p: dict, first=None) -> list[str]:
    import pandas as pd
    win = df[(df["filed"] > day - pd.Timedelta(days=p.get("lookback_days", 30))) & (df["filed"] <= day)]
    if win.empty:
        return []
    win = win[~implausible_purchases(win)]   # also when handed a frame that skipped insider_purchases
    if p.get("skip_ipo_days") and first is not None:
        # Research W5 knob (off unless set): a filing within this many days of the stock's first price is an IPO
        # allocation at the offer price, not a purchase in the market, so it doesn't count.
        since = (win["filed"] - pd.to_datetime(win["ticker"].map(first))).dt.days
        win = win[~(since <= p["skip_ipo_days"])]
    # A single filing bigger than INSIDER_MAX_DAYS_VOLUME days of the stock's dollar volume is a typo or a
    # private deal, not a purchase in the market: it doesn't count (the stock's other filings still do).
    dv = pd.to_numeric(win["ticker"].map(adv_row), errors="coerce")
    win = win[~(win["value"] > INSIDER_MAX_DAYS_VOLUME * dv)]
    g = win.groupby("ticker").agg(n=("owner", "nunique"), usd=("value", "sum"))
    g = g[(g["n"] >= p.get("min_insiders", 2)) & (g["usd"] >= p.get("min_usd", 1e6))].sort_values("usd", ascending=False)
    picks = []
    for t in g.index:
        px, dv = close_row.get(t), adv_row.get(t)
        if px is None or dv is None or not (np.isfinite(px) and np.isfinite(dv)):
            continue  # no price history (often delisted): survivorship bias, noted in the research write-up
        if px >= p.get("min_price", 5) and dv >= p.get("min_dollar_volume", 2e7):
            picks.append(t)
        if len(picks) >= p.get("top_n", 8):
            break
    return picks


PRICE_GAP_DAYS = 5   # a stock's last price this many trading days back still counts for picking


def _recent_rows(df):
    """A one-day gap in one source (Dec 22, 2026: Yahoo had no bars while Alpaca did) must not knock a stock out of
    the picks: use its last price from up to PRICE_GAP_DAYS trading days back. Same in live and the backtest."""
    return df.ffill(limit=PRICE_GAP_DAYS)


def insider_targets(panel: Panel, p: dict) -> list[dict]:
    try:
        df = insider_purchases()
    except FileNotFoundError:   # data not downloaded: hold the fallback rather than crash a tick
        return [{p["fallback"]: 0.99} if p.get("fallback") else {} for _ in panel.dates]
    adv, close = _recent_rows(panel.adv()), _recent_rows(panel.close)
    first = panel.close.apply(lambda c: c.first_valid_index()) if p.get("skip_ipo_days") else None
    out, cur, period = [], {}, None
    for i, day in enumerate(panel.dates):
        if (day.year, day.month) != period:   # refresh once a month
            period = (day.year, day.month)
            picks = whale_picks(df, close.iloc[i], adv.iloc[i], day, p, first)
            n = p.get("top_n", 8)
            cur = {t: 1.0 / n for t in picks}
            spare = 1.0 - sum(cur.values())
            if spare > 1e-6 and p.get("fallback"):
                cur[p["fallback"]] = cur.get(p["fallback"], 0) + spare * 0.99
        out.append(dict(cur))
    return out


# ---------------------------------------------------------------- multi-asset engines (Cautious, Steady)
# Two different engines that share plumbing but not ideas:
#   signal "sma":    risk parity. Hold every asset trading above its long trend line, sized so each adds the
#                    same risk (inverse volatility), then scale the whole book to a volatility target. (Cautious)
#   signal "tsmom":  time-series momentum (trend following). Hold every asset whose own blended 3/6/12-month
#                    return is positive, across stocks, sectors, bonds, gold and commodities. (Steady)
# Targets refresh weekly or monthly; spare money goes to T-bills (BIL).
def _multi_asset_signals(panel: Panel, p: dict):
    assets = [a for a in p["assets"] if a in panel.close.columns]
    c = panel.close[assets]
    rets = np.log(c).diff()
    if p["signal"] == "sma":
        ok = c > c.rolling(p.get("trend_sma", 200), min_periods=p.get("trend_sma", 200)).mean()
    else:
        look = p.get("lookbacks", [63, 126, 252])
        mom = sum(c / c.shift(n) - 1 for n in look) / len(look)
        ok = mom > 0
    return assets, rets, ok


def _multi_asset_book(assets, rets, ok, i: int, p: dict) -> dict:
    """The book chosen on refresh day i (held until the next refresh)."""
    cur = {}
    vw = p.get("vol_window", 60)
    if i >= vw:
        sel = [a for a in assets if bool(ok.iloc[i].get(a, False)) and a != "BIL"]
        window = rets.iloc[i - vw + 1:i + 1][sel].dropna(axis=1, how="any")
        sel = list(window.columns)
        if sel:
            vol = window.std() * np.sqrt(252)
            iv = 1 / vol.clip(lower=0.02)
            w = iv / iv.sum()
            cov = window.cov() * 252
            port = float(np.sqrt(w.values @ cov.values @ w.values))
            scale = min(p["max_gross"], p["vol_target"] / max(port, 1e-6))
            cap = p.get("max_weight")   # no single fund above this share; the rest waits in T-bills
            cur = {a: float(min(w[a] * scale, cap) if cap else w[a] * scale) for a in sel if w[a] * scale > 0.005}
    spare = 0.99 - sum(cur.values())
    if spare > 0.01 and p.get("cash_to_bil", True):
        cur["BIL"] = cur.get("BIL", 0) + spare
    return cur


def _refresh_key(how: str):
    return (lambda d: d.isocalendar()[:2]) if how == "weekly" else (lambda d: (d.year, d.month))


def multi_asset_targets(panel: Panel, p: dict) -> list[dict]:
    assets, rets, ok = _multi_asset_signals(panel, p)
    out, cur, period = [], {}, None
    key_of = _refresh_key(p.get("refresh", "weekly"))
    tom = _turn_of_month(panel.dates, p) if p.get("tom_scale") else None
    for i, day in enumerate(panel.dates):
        key = key_of(day)
        if key != period:
            period = key
            cur = _multi_asset_book(assets, rets, ok, i, p)
        out.append(_tom_tilt(cur, p) if tom is not None and tom[i] else dict(cur))
    return out


def _turn_of_month(dates, p: dict) -> list[bool]:
    """Turn-of-month days (research 06, Dec 22): the last `tom_before` trading days of a month and the first
    `tom_after` of the next. Uses only the trading calendar, which is known in advance."""
    months = [(d.year, d.month) for d in dates]
    n, before, after = len(dates), p.get("tom_before", 1), p.get("tom_after", 3)
    out = [False] * n
    for i in range(n):
        start = i
        while start > 0 and months[start - 1] == months[i]:
            start -= 1
        end = i
        while end + 1 < n and months[end + 1] == months[i]:
            end += 1
        out[i] = (i - start) < after or (end - i) < before
    return out


def _tom_tilt(book: dict, p: dict) -> dict:
    """Scale the risk funds up by `tom_scale` (paid from T-bills, never past max_gross) on turn-of-month days."""
    risk = {k: w for k, w in book.items() if k != "BIL"}
    gross = sum(risk.values())
    if gross <= 0:
        return dict(book)
    f = min(p["tom_scale"], p["max_gross"] / gross)
    cap = p.get("max_weight")
    out = {k: min(w * f, cap) if cap else w * f for k, w in risk.items()}
    spare = 0.99 - sum(out.values())
    if spare > 0.01 and p.get("cash_to_bil", True):
        out["BIL"] = spare
    return out


# ---------------------------------------------------------------- swing trading (Aggressive)
# Buy sharp pullbacks in leveraged index funds that are still in long uptrends, hold for days, sell into the bounce.
# Entry: the fund is above its long trend line and its 2-day RSI is deeply oversold. Exit: RSI recovers, the price
# closes back above its short average, or the holding period runs out. Several slots, equal weight, leverage capped.
def _rsi(c, n: int):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _swing_rows(panel: Panel, p: dict, last_only: bool = False) -> list[dict]:
    """Aggressive's target for every day (or only the last day, for the live tick). The slots held on a day depend
    on every earlier day, so the loop walks the whole history either way; it reads plain numpy arrays instead of a
    pandas row per day (performance scan P6, Dec 24: 1.85 s a tick in Actions). Same comparisons in the same order
    as the row-by-row version it replaced, so the same targets (tests/test_latest_targets.py proves it on the full
    history against a copy of the old code)."""
    from .broker import margin_reqs
    pool = [s for s in p["pool"] if s in panel.close.columns]
    c = panel.close[pool]
    rsi = _rsi(c, p.get("rsi_n", 2)).to_numpy()
    trend = c.rolling(p.get("trend_sma", 200), min_periods=p.get("trend_sma", 200)).mean().to_numpy()
    short = c.rolling(p.get("exit_sma", 5)).mean().to_numpy()
    close = c.to_numpy()
    col = {s: j for j, s in enumerate(pool)}
    slots, gross = p.get("slots", 3), p.get("max_gross", 1.6)
    exit_rsi, max_hold, entry_rsi = p.get("exit_rsi", 70), p.get("max_hold", 10), p.get("entry_rsi", 10)
    cap = p.get("max_margin_use")   # headroom below the margin line, so small dips don't force sales
    hot = p.get("idle_risk_on")     # e.g. a 3x fund, held while waiting only when its own trend is up
    if hot and hot in panel.close.columns:
        n_sma = p.get("idle_trend_sma", 200)
        hot_close = panel.close[hot].to_numpy()
        hot_trend = panel.close[[hot]].rolling(n_sma, min_periods=n_sma).mean()[hot].to_numpy()
    else:
        hot = None
    req: dict[str, float] = {}   # initial margin per fund, looked up once (the same config numbers every day)
    held: dict[str, int] = {}
    out = []
    n = len(panel.dates)
    for i in range(n):
        r, cl, tr, sh = rsi[i], close[i], trend[i], short[i]
        for s in list(held):
            j = col[s]
            if r[j] > exit_rsi or cl[j] > sh[j] or i - held[s] >= max_hold:
                held.pop(s)
        cands = [s for s in pool if s not in held and np.isfinite(tr[col[s]]) and cl[col[s]] > tr[col[s]]
                 and r[col[s]] < entry_rsi]
        for s in sorted(cands, key=lambda s: r[col[s]])[: max(0, slots - len(held))]:
            held[s] = i
        if last_only and i < n - 1:
            continue
        t = {s: gross / slots for s in held}
        for s in t:
            if s not in req:
                req[s] = margin_reqs(s)[0]
        used = sum(w * req[s] for s, w in t.items())
        if cap and used > cap:
            t = {s: w * cap / used for s, w in t.items()}
        spare = 0.99 - sum(t.values())
        idle = p.get("idle")
        if hot is not None:
            hs = hot_trend[i]
            if np.isfinite(hs) and hot_close[i] > hs:
                idle = hot
        if spare > 0.01 and idle:
            t[idle] = t.get(idle, 0) + spare * p.get("idle_scale", 1.0)
        out.append(t)
    return out


def swing_targets(panel: Panel, p: dict) -> list[dict]:
    return _swing_rows(panel, p)


def _swing_latest(panel: Panel, p: dict) -> dict:
    return _swing_rows(panel, p, last_only=True)[-1]


# ---------------------------------------------------------------- crypto breakout (research 18, second Moonshot entry)
# Donchian channel breakout on coins: buy a coin the day after it closes above its highest close of the last
# `entry_n` days; sell it after it closes below its lowest close of the last `exit_n` days. At most `top_n` coins
# (the strongest breakouts first, by their `entry_n`-day gain), each sized to `vol_target` (annual volatility, capped
# at `max_weight`); a fully paid book, since coins can't be bought on margin. The rest waits in T-bills (BIL).
def crypto_breakout_targets(panel: Panel, p: dict) -> list[dict]:
    pool = [s for s in p["pool"] if s in panel.close.columns]
    c = panel.close[pool]
    hi = c.rolling(p["entry_n"], min_periods=p["entry_n"]).max().shift(1).to_numpy()
    lo = c.rolling(p["exit_n"], min_periods=p["exit_n"]).min().shift(1).to_numpy()
    gain = (c / c.shift(p["entry_n"]) - 1).to_numpy()
    vol = panel.vol(20)[pool].to_numpy()
    close = c.to_numpy()
    top_n, vt, cap = p.get("top_n", 1), p.get("vol_target"), p.get("max_weight", 0.99)
    held: set[int] = set()
    out = []
    for i in range(len(panel.dates)):
        cl = close[i]
        held = {j for j in held if np.isfinite(cl[j]) and not (np.isfinite(lo[i, j]) and cl[j] < lo[i, j])}
        new = [j for j in range(len(pool)) if j not in held and np.isfinite(cl[j]) and np.isfinite(hi[i, j])
               and cl[j] > hi[i, j]]
        for j in sorted(new, key=lambda j: -gain[i, j])[: max(0, top_n - len(held))]:
            held.add(j)
        t = {}
        for j in sorted(held):
            w = cap / max(len(held), 1) if not vt else min(cap, vt / max(float(vol[i, j]) if np.isfinite(vol[i, j]) else 1.0, 0.05))
            t[pool[j]] = float(w)
        gross = sum(t.values())
        if gross > 0.99:
            t = {k: v * 0.99 / gross for k, v in t.items()}
        spare = 0.99 - sum(t.values())
        if spare > 0.01:
            t["BIL"] = spare
        out.append(t)
    return out


# ---------------------------------------------------------------- crash rebound (research 18, second Moonshot entry)
# Capitulation buying: when a leveraged fund has fallen more than `drop` over the last `drop_n` days AND sits below
# its `trend_sma`-day trend line (a crash, not a dip in an uptrend: Aggressive's swing only buys above the 200-day
# line), buy it the next morning and hold for the rebound: sell once it is up `take_profit` from the signal close,
# or after `max_hold` days. `slots` funds at most, deepest fall first, `max_gross` split equally, kept under
# `max_margin_use` of the account's margin. Otherwise the money waits in T-bills (BIL).
def rebound_targets(panel: Panel, p: dict) -> list[dict]:
    from .broker import margin_reqs
    pool = [s for s in p["pool"] if s in panel.close.columns]
    c = panel.close[pool]
    close = c.to_numpy()
    fall = (c / c.shift(p["drop_n"]) - 1).to_numpy()
    n_sma = p.get("trend_sma", 50)
    trend = c.rolling(n_sma, min_periods=n_sma).mean().to_numpy()
    slots, gross, cap = p.get("slots", 1), p.get("max_gross", 1.0), p.get("max_margin_use")
    held: dict[int, tuple[int, float]] = {}   # column -> (signal day, signal close)
    req = {s: margin_reqs(s)[0] for s in pool}
    out = []
    for i in range(len(panel.dates)):
        cl = close[i]
        for j, (d0, px0) in list(held.items()):
            if not np.isfinite(cl[j]) or cl[j] >= px0 * (1 + p["take_profit"]) or i - d0 >= p["max_hold"]:
                held.pop(j)
        cands = [j for j in range(len(pool)) if j not in held and np.isfinite(fall[i, j]) and fall[i, j] < -p["drop"]
                 and np.isfinite(trend[i, j]) and cl[j] < trend[i, j]]
        for j in sorted(cands, key=lambda j: fall[i, j])[: max(0, slots - len(held))]:
            held[j] = (i, float(cl[j]))
        t = {pool[j]: gross / slots for j in sorted(held)}
        used = sum(w * req[s] for s, w in t.items())
        if cap and used > cap:
            t = {s: w * cap / used for s, w in t.items()}
        spare = 0.99 - sum(t.values())
        if spare > 0.01:
            t["BIL"] = spare
        out.append(t)
    return out


# ---------------------------------------------------------------- portable alpha (research 21, Active Alpha Cup candidate)
# Market exposure from a small slice, the rest working elsewhere: `beta` holds a leveraged S&P 500 fund sized to about
# 1x the market (33% in the 3x UPRO is about 100% of the S&P 500), which frees the rest of the account for a `sleeve`:
# any other strategy's settings (its targets, a fraction of an account, are scaled by `sleeve_frac`). Return is
# roughly the S&P 500 plus the sleeve, minus the leveraged fund's costs. No sleeve: the freed money waits in T-bills.
#   hedge:    an inverse fund (e.g. "SPXU") paired with the sleeve's funds so the sleeve adds little market exposure:
#             the sleeve's risky weight R becomes R x L/(L+1) plus R/(L+1) in the L-times inverse fund.
#   risk_off: the beta leg's replacement (e.g. {"BIL": 0.33}) while SPY closes below its `trend_sma`-day line.
#   refresh:  "weekly" or "monthly": the book is set from the last close of each period and traded back to target
#             on the first trading day of the next (band_for); in between only a drift past `drift_band` trades.
def _inverse_lev(sym: str) -> float:
    from . import config
    return float(abs(config.sym_info(sym).get("leverage", 1) or 1))


def _portable_alpha_book(p: dict, beta: dict, sleeve: dict, risk_off: bool) -> dict:
    legs = dict(p["risk_off"]) if risk_off else dict(beta)
    frac = p.get("sleeve_frac", max(0.0, 0.99 - sum(beta.values())))
    sl = {k: v * frac for k, v in sleeve.items() if not k.startswith("_") and v > 0}
    hedge = p.get("hedge")
    if hedge:
        lev = _inverse_lev(hedge)
        risky = sum(v for k, v in sl.items() if k != "BIL")
        sl = {k: (v if k == "BIL" else v * lev / (lev + 1)) for k, v in sl.items()}
        if risky > 0:
            sl[hedge] = sl.get(hedge, 0.0) + risky / (lev + 1)
    out = dict(legs)
    for k, v in sl.items():
        out[k] = out.get(k, 0.0) + v
    spare = 0.99 - sum(out.values())
    if spare > 0.01:
        out["BIL"] = out.get("BIL", 0.0) + spare
    return {k: float(v) for k, v in out.items() if v > 1e-4}


def _next_trading_day(day):
    from datetime import timedelta
    from . import calendar as cal
    d = day.date() + timedelta(days=1)
    while not cal.is_trading_day(d):
        d += timedelta(days=1)
    return pd.Timestamp(d)


def portable_alpha_targets(panel: Panel, p: dict) -> list[dict]:
    beta = {s: w for s, w in p["beta"].items() if s in panel.close.columns}
    sp = p.get("sleeve")
    sleeve = target_series(panel, sp) if sp else [{} for _ in panel.dates]
    off = None
    if p.get("risk_off") and "SPY" in panel.close.columns:
        n = p.get("trend_sma", 200)
        spy = panel.close["SPY"]
        off = (spy < spy.rolling(n, min_periods=n).mean()).to_numpy()
    key_of = _refresh_key(p.get("refresh", "weekly"))
    dates = panel.dates
    out, cur = [], {}
    for i, day in enumerate(dates):
        # A new book on the last close of each period (the trading calendar says which day is last), so it trades
        # on the first day of the next period, the day band_for lets the whole book move back to its targets.
        nxt = dates[i + 1] if i + 1 < len(dates) else _next_trading_day(day)
        if i == 0 or key_of(nxt) != key_of(day):
            cur = _portable_alpha_book(p, beta, sleeve[i], bool(off[i]) if off is not None else False)
        out.append(dict(cur))
    return out


# ---------------------------------------------------------------- options convexity (Moonshot)
# Bold play with options: most of the book follows Moonshot's momentum engine, and a slice buys call options on the
# momentum leader (a stock or fund with listed options; never crypto). Options are bought on roll days only and held
# until a few days before expiry, then rolled into a fresh call on the current leader. A call can multiply in value
# or expire worthless: that convexity is the only realistic path toward a 10x goal.
def options_targets(panel: Panel, p: dict) -> list[dict]:
    from datetime import timedelta
    from . import options as opt
    from .broker import margin_reqs
    o = p["options"]
    base = target_series(panel, {k: v for k, v in p.items() if k != "type"})
    cs = p.get("crypto_sleeve")      # research 07 knob (off unless set): a slice in a coin while it is above its trend
    if cs and cs.get("sym") in panel.close.columns:
        cc = panel.close[cs["sym"]]
        c_ok = (cc > cc.rolling(cs.get("sma", 50), min_periods=cs.get("sma", 50)).mean()).values
    else:
        cs = None
    out, cur = [], None
    for i, day in enumerate(panel.dates):
        t = dict(base[i])
        if cs and c_ok[i]:
            f = cs.get("frac", 0.2)
            t = {k: v * (1 - f) for k, v in t.items()}
            t[cs["sym"]] = t.get(cs["sym"], 0.0) + f
        leader = next((s for s, w in sorted(t.items(), key=lambda kv: -kv[1])
                       if s != "BIL" and not s.endswith("-USD") and s in o.get("underlyings", [s])), None)
        d = day.date()
        roll = cur is None or (opt.parse(cur)[1] - d).days <= o.get("roll_dte", 7)
        if roll:
            if leader:
                S = float(panel.close[leader].iloc[i])
                cur = opt.make_symbol(leader, opt.expiry_on_or_after(d + timedelta(days=o.get("dte", 45))), "C",
                                      opt.round_strike(S * (1 + o.get("otm", 0.1)), S))
            else:
                cur = None
        pf = o.get("premium_frac", 0.25) if cur else 0.0
        t = {k: v * (1 - pf) for k, v in t.items()}
        # Options are paid in full, so leave margin headroom for the rest; otherwise the account sits at the
        # maintenance line and small dips force margin-call sales (found in review, Dec 21).
        cap = o.get("max_margin_use")
        if cap:
            used = sum(w * margin_reqs(k)[0] for k, w in t.items())
            if pf + used > cap and used > 0:
                f = max(0.0, cap - pf) / used
                t = {k: v * f for k, v in t.items()}
        if cur:
            t[cur] = pf
        t["_roll"] = roll
        out.append(t)
    return out
