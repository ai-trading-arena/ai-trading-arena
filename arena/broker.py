"""Simulated brokerage account.

Models what a real retail margin account does to you:
  * fills at the quote plus spread/slippage and square-root market impact
  * SEC Section 31 fee and FINRA TAF on sells, crypto trading fee
  * Reg T initial margin, FINRA 4210 maintenance (leveraged ETFs need
    25% x leverage), cash-only crypto, daily margin interest, margin calls
    with forced liquidation
  * pattern-day-trader restriction under $25k
  * FIFO tax lots, short-term vs long-term, wash-sale disallowance
  * short selling (owner decision Dec 24, League accounts only; no bot shorts): Reg T 150% to open, FINRA 4210
    short maintenance, a daily borrow fee, payouts charged to the short on the ex-date, margin calls that buy
    back (cover), losses with no cap. Short lots live in state["shorts"] (sym -> [{qty, price, date}], qty > 0,
    price = net sale proceeds a share); positions() shows them as negative quantities. A state with no shorts
    has no "shorts" key, so every bot's saved account is exactly as before.
  * League tier 2 (owner, Dec 29; arena/options.py has the rules): defined-risk vertical spreads, a bought option
    and a sold one on the same underlying, type and expiry, opened, rolled and closed as one unit. The sold leg
    lives in state["shorts"] like a short stock (ledger sides "SHORT" and "COVER", option fees per contract) and
    the pair in state["spreads"]. Margin: a spread needs its maximum loss from here (no loan value); a credit
    spread's strike width x contracts stays in cash as collateral. LEAPS bought on margin (state["leaps_margin"]):
    75% of their value while more than 270 days remain. Accounts without these have neither key, as before.
No real orders are ever sent anywhere.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

from . import config, taxes

EPS = 1e-9
# Decimals kept for quantity and prices in each trades-ledger row (Dec 22). Moonshot buys options at about $0.001 a
# share by the million shares, so the old 4-decimal prices let the ledger drift dollars from the account's cash.
# With 10 decimals the ledger rebuilds cash to well under a cent; fees keep 6 decimals (option fees on fractional
# contracts are not whole cents). Rows carry "dp" so the replay check knows they are precise; older rows have no
# "dp" and were rounded to 4 decimals (price), 6 (qty) and cents (fees). Pages format these numbers for display.
LEDGER_DP = 10


def _d(s: str) -> date:
    return date.fromisoformat(s[:10])


def margin_reqs(sym: str) -> tuple[float, float]:
    """(initial, maintenance) requirement as a fraction of position value."""
    m = config.arena()["margin"]
    info = config.sym_info(sym)
    if info["class"] in ("crypto", "option") or not m["enabled"]:
        return 1.0, 1.0
    if info["class"] == "cash":
        return m["initial_req"], m["maint_req"]
    maint = min(1.0, m["maint_req"] * info.get("leverage", 1))
    return max(m["initial_req"], maint), maint


def shortable(sym: str) -> bool:
    """Stocks and funds can be sold short; crypto and options cannot (writing options is not modeled)."""
    return config.arena()["margin"]["enabled"] and config.sym_info(sym)["class"] not in ("crypto", "option")


def short_reqs(sym: str, price: float) -> tuple[float, float]:
    """(initial, maintenance) requirement for a short, as a fraction of its market value, on top of the sale
    proceeds the account already holds (Reg T 150% to open = proceeds + 50%). Maintenance is FINRA 4210(c):
    at $5 or more a share the greater of 30% (x leverage for a leveraged ETF, at most 100%) or $5 a share; under
    $5 the greater of $2.50 a share or 100%."""
    m = config.arena()["margin"]
    lev = abs(config.sym_info(sym).get("leverage", 1) or 1)
    if price >= m["short_low_price"]:
        maint = max(min(1.0, m["short_maint_req"] * lev), m["short_min_per_share_high"] / price)
    else:
        maint = max(1.0, m["short_min_per_share_low"] / max(price, 1e-9))
    return max(m["initial_req"], maint), maint


SCHEMA = 1   # version of the saved account format; bump it and add a step to upgrade() when the format changes


def upgrade(state: dict) -> dict:
    """Bring a saved account up to the current format (architecture review, Dec 21). Version 0 is the unversioned
    format from before Dec 21: identical except for the missing tag."""
    v = state.get("schema", 0)
    if v > SCHEMA:
        raise ValueError(f"account saved by a newer engine (schema {v}, this engine knows {SCHEMA})")
    # Future steps go here: if v < 2: ...; v = 2
    state["schema"] = SCHEMA
    return state


class Account:
    def __init__(self, cash: float | None = None, state: dict | None = None):
        if state:
            self.s = upgrade(state)
            return
        self.s = {
            "schema": SCHEMA,
            "cash": float(cash if cash is not None else config.arena()["starting_cash"]),
            "start_cash": float(cash if cash is not None else config.arena()["starting_cash"]),
            "lots": {},            # sym -> [{qty, cost, date}]
            "realized": [],        # closed lot pieces
            "wash_pending": [],    # disallowed losses waiting for a replacement buy
            "costs": {"slippage": 0.0, "sec_fee": 0.0, "finra_taf": 0.0, "crypto_fee": 0.0,
                      "commission": 0.0, "margin_interest": 0.0},
            "trades": [],
            "peaks": {},           # trailing-stop high-water marks
            "stopped": {},         # sym -> date stopped out
            "last_prices": {},
            "last_interest_date": None,
            "busted": False,
            "margin_calls": 0,
        }

    # ------------------------------------------------------------ views
    @property
    def cash(self) -> float:
        return self.s["cash"]

    def long_qty(self, sym: str) -> float:
        return sum(l["qty"] for l in self.s["lots"].get(sym, []))

    def short_qty(self, sym: str) -> float:
        return sum(l["qty"] for l in (self.s.get("shorts") or {}).get(sym, []))

    def qty(self, sym: str) -> float:
        """Shares held: negative for a short."""
        if not self.s.get("shorts"):
            return self.long_qty(sym)
        return self.long_qty(sym) - self.short_qty(sym)

    def stock_shorts(self) -> bool:
        """Any short stock or fund (a spread's sold option is not one)."""
        return any(" " not in s for s in (self.s.get("shorts") or {}))

    def positions(self) -> dict:
        out = {s: q for s, lots in self.s["lots"].items() if lots and (q := self.long_qty(s)) > EPS}
        for s, lots in (self.s.get("shorts") or {}).items():
            q = self.short_qty(s)
            if lots and q > EPS:
                out[s] = out.get(s, 0.0) - q
        return out

    def short_value(self, prices: dict | None = None) -> float:
        """What it would cost to buy back every short stock or fund now (a positive number). A spread's sold option
        is not in it: the spread's own collateral covers it (see reserved_cash)."""
        if not self.s.get("shorts"):
            return 0.0
        return sum(-v for s, v in self.market_value(prices).items() if v < 0 and " " not in s)

    # ------------------------------------------------------------ League tier 2: spreads (owner, Dec 29)
    def spreads(self) -> list:
        return self.s.get("spreads") or []

    def spread_legs(self) -> set:
        return {x for sp in self.spreads() for x in (sp["long"], sp["short"])}

    def collateral(self) -> float:
        """Cash a credit spread keeps aside: strike width x 100 x contracts (the credit received plus the player's
        own cash, which is the spread's maximum loss). A debit spread was paid in full: nothing more is held."""
        return sum(sp["width"] * sp["qty"] for sp in self.spreads() if sp["credit"])

    def reserved_cash(self, prices: dict | None = None) -> float:
        """Cash the broker holds aside: short sale proceeds and spread collateral. It can't be spent or lent."""
        return self.short_value(prices) + self.collateral()

    def borrowed(self, prices: dict | None = None) -> float:
        """The margin loan: money borrowed from the broker. Short sale proceeds and spread collateral are held aside
        by the broker, so they never pay down the loan (a long-only account: simply -cash when cash is negative)."""
        return max(0.0, self.reserved_cash(prices) - self.cash)

    def market_value(self, prices: dict | None = None) -> dict:
        px = prices or self.s["last_prices"]
        return {s: q * px.get(s, self.s["last_prices"].get(s, 0.0)) for s, q in self.positions().items()}

    def equity(self, prices: dict | None = None) -> float:
        return self.cash + sum(self.market_value(prices).values())

    def leaps_ok(self, sym: str, day: str | None = None) -> bool:
        """A bought option this account may hold on margin (League tier 2 LEAPS): its recipe asked for it and more
        than 270 days remain to expiry."""
        if not self.s.get("leaps_margin") or " " not in sym:
            return False
        from .options import LEAPS_DAYS, parse
        day = (day or self.s.get("last_interest_date") or "")[:10]
        return bool(day) and (parse(sym)[1] - _d(day)).days > LEAPS_DAYS

    def reqs(self, sym: str, day: str | None = None) -> tuple[float, float]:
        """margin_reqs for this account: a LEAPS it may hold on margin needs 75% (Reg T loan value 25%)."""
        if self.leaps_ok(sym, day):
            from .options import LEAPS_REQ
            return LEAPS_REQ, LEAPS_REQ
        return margin_reqs(sym)

    def _req(self, s: str, v: float, i: int, prices: dict | None) -> float:
        if v >= 0:
            return v * self.reqs(s)[i]
        px = (prices or {}).get(s) or self.s["last_prices"].get(s, 0.0)
        return -v * short_reqs(s, px)[i]

    def _requirement(self, i: int, prices: dict | None) -> float:
        mv = self.market_value(prices)
        if not self.s.get("spreads"):
            return sum(self._req(s, v, i, prices) for s, v in mv.items())
        legs = self.spread_legs()
        out = sum(self._req(s, v, i, prices) for s, v in mv.items() if s not in legs)
        for sp in self.spreads():   # a spread needs its maximum loss from here, in full (no loan value)
            value = mv.get(sp["long"], 0.0) + mv.get(sp["short"], 0.0)
            out += max(0.0, value + (sp["width"] * sp["qty"] if sp["credit"] else 0.0))
        return out

    def maint_requirement(self, prices: dict | None = None) -> float:
        return self._requirement(1, prices)

    def buying_power_used(self, prices: dict | None = None) -> float:
        return self._requirement(0, prices)

    def realized_by_year(self, year: int) -> tuple[float, float]:
        """This year's realized trading gains (short, long term). Fund payouts are left out: see payouts_by_year."""
        st = lt = 0.0
        for r in self.s["realized"]:
            if r["date"][:4] == str(year) and r.get("kind") != "payout":
                if r["term"] == "LT":
                    lt += r["gain"]
                else:
                    st += r["gain"]
        return st, lt

    def payouts_by_year(self, year: int | None = None) -> float:
        """Fund payouts (ordinary income, taxed on their own, never netted against trading losses) in `year`
        (every year with None)."""
        return sum(r["gain"] for r in self.s["realized"]
                   if r.get("kind") == "payout" and (year is None or r["date"][:4] == str(year)))

    def unrealized(self, prices: dict | None = None) -> float:
        px = prices or self.s["last_prices"]
        out = sum(l["qty"] * (px.get(s, 0.0) - l["cost"]) for s, lots in self.s["lots"].items() for l in lots)
        for s, lots in (self.s.get("shorts") or {}).items():   # a short gains when the price falls
            out += sum(l["qty"] * (l["price"] - px.get(s, l["price"])) for l in lots)
        return out

    def tax_estimate(self, year: int, liquidate: bool = True, prices: dict | None = None) -> dict:
        """Tax on this year's realized gains; with liquidate=True also on open positions as if sold now."""
        st, lt = self.realized_by_year(year)
        if liquidate:
            st += self.unrealized(prices)
        return taxes.estimate(st, lt, ordinary=self.payouts_by_year(year))

    # ------------------------------------------------------------ marking
    def mark(self, prices: dict, today: str) -> None:
        self.s["last_prices"].update({k: v for k, v in prices.items() if v and v > 0})
        for sym, q in self.positions().items():
            p = self.s["last_prices"].get(sym)
            if p and q > 0:
                self.s["peaks"][sym] = max(self.s["peaks"].get(sym, p), p)
            elif p:   # a short's low-water mark, for a stop that buys it back after a rise
                lows = self.s.setdefault("troughs", {})
                lows[sym] = min(lows.get(sym, p), p)
        self.accrue_interest(today)

    def accrue_interest(self, today: str) -> None:
        if self.s.get("shorts"):
            return self._accrue_with_shorts(today)
        last = self.s["last_interest_date"]
        self.s["last_interest_date"] = today[:10]
        if not last or self.cash >= 0:
            return
        days = (_d(today) - _d(last)).days
        if days <= 0:
            return
        interest = -self.cash * config.arena()["margin"]["annual_rate"] * days / 360.0
        self.s["cash"] -= interest
        self.s["costs"]["margin_interest"] += interest

    def _accrue_with_shorts(self, today: str) -> None:
        """Margin interest on the real loan (short proceeds don't count against it) and the stock-borrow fee on the
        shorts' value, both by calendar day over a 360-day year, as brokers charge."""
        last = self.s["last_interest_date"]
        self.s["last_interest_date"] = today[:10]
        if not last:
            return
        days = (_d(today) - _d(last)).days
        if days <= 0:
            return
        m = config.arena()["margin"]
        interest = self.borrowed() * m["annual_rate"] * days / 360.0
        fee = self.short_value() * m["short_borrow_rate"] * days / 360.0   # stocks and funds only, not sold options
        self.s["cash"] -= interest + fee
        self.s["costs"]["margin_interest"] += interest
        self.s["costs"]["borrow_fee"] = self.s["costs"].get("borrow_fee", 0.0) + fee

    # ------------------------------------------------------------ trading
    def _slippage(self, sym: str, notional: float, adv: float | None, vol: float | None,
                  price: float | None = None) -> float:
        f = config.arena()["fees"]
        cls = config.sym_info(sym)["class"]
        if cls == "option":
            # An option without a live quote (backtests; live only for a forced sale of a carried mark) crosses the
            # documented half-spread: max(option_half_spread_pct, option_min_half_spread per share) of the model price
            # (owner, Dec 29). Live fills with a quote use the real bid and ask instead.
            half = f["option_half_spread_pct"]
            if price and price > 0:
                half = max(half, f["option_min_half_spread"] / price)
            return min(half, 0.95)
        slip = f["slippage_bps"].get(cls, 5) / 1e4
        if adv and adv > 0 and vol:
            slip += f["impact_coeff"] * (vol / math.sqrt(252)) * math.sqrt(min(1.0, notional / adv))
        return min(slip, 0.03)

    def trade(self, sym: str, qty: float, price: float, when: str, reason: str = "",
              adv: float | None = None, vol: float | None = None, forced: bool = False,
              slip: float | None = None) -> dict | None:
        """Buy (qty>0) or sell (qty<0) at a reference price; returns the fill."""
        if abs(qty) < 1e-6 or price <= 0 or self.s["busted"]:
            return None
        f = config.arena()["fees"]
        info = config.sym_info(sym)
        side = "BUY" if qty > 0 else "SELL"
        if side == "BUY" and self.s.get("shorts") and self.short_qty(sym) > EPS:
            return self._cover(sym, min(qty, self.short_qty(sym)), price, when, reason, adv, vol, forced, slip)
        if side == "SELL":
            qty = -min(-qty, self.long_qty(sym))
            if qty > -1e-6:
                return None
            if not forced and not self._pdt_ok(sym, when):
                return None
        if slip is None:
            slip = self._slippage(sym, abs(qty) * price, adv, vol, price)
        fill = price * (1 + slip) if side == "BUY" else price * (1 - slip)
        ba = (getattr(self, "quotes_now", None) or {}).get(sym) if info["class"] == "option" else None
        if ba and ba[0] and ba[1]:   # live option quote this update (Season 1 rules, Dec 28): buy at the ask, sell at the bid
            fill = float(ba[1]) if side == "BUY" else float(ba[0])
        notional = abs(qty) * fill
        fees = {"crypto_fee": 0.0, "sec_fee": 0.0, "finra_taf": 0.0, "commission": f["commission_per_trade"]}
        if info["class"] == "crypto":
            fees["crypto_fee"] = notional * f["crypto_fee_rate"]
        elif info["class"] == "option":
            contracts = abs(qty) / 100
            fees["commission"] += contracts * f["option_fee_per_contract"]
            fees["finra_taf"] = contracts * f["option_reg_fee_per_contract"]
            if side == "SELL":
                fees["sec_fee"] = math.ceil(notional * f["sec_fee_rate"] * 100) / 100
        elif side == "SELL":
            fees["sec_fee"] = math.ceil(notional * f["sec_fee_rate"] * 100) / 100
            fees["finra_taf"] = min(f["finra_taf_max"], math.ceil(abs(qty) * f["finra_taf_per_share"] * 100) / 100)
        fee_total = sum(fees.values())
        for k, v in fees.items():
            self.s["costs"][k] += v
        self.s["costs"]["slippage"] += abs(qty) * abs(fill - price)

        rec = {"time": when, "sym": sym, "side": side, "qty": round(abs(qty), LEDGER_DP), "price": round(fill, LEDGER_DP),
               "ref": round(price, LEDGER_DP), "fees": round(fee_total, 6), "reason": reason, "dp": LEDGER_DP}
        if side == "BUY":
            self.s["cash"] -= notional + fee_total
            cost = (notional + fee_total) / qty
            lot = {"qty": qty, "cost": cost, "date": when[:10]}
            self._apply_pending_wash(sym, lot, when)
            self.s["lots"].setdefault(sym, []).append(lot)
            self.s["peaks"][sym] = max(self.s["peaks"].get(sym, 0.0), price) if self.qty(sym) - qty > EPS else price
        else:
            self.s["cash"] += notional - fee_total
            rec["gain"] = round(self._close_lots(sym, -qty, (notional - fee_total) / -qty, when), 2)
            if self.long_qty(sym) < EPS:
                self.s["lots"].pop(sym, None)
                self.s["peaks"].pop(sym, None)
        self.s["trades"].append(rec)
        return rec

    # ------------------------------------------------------------ short selling (League accounts, Dec 24)
    def _sale_fees(self, notional: float, qty: float) -> dict:
        f = config.arena()["fees"]
        return {"crypto_fee": 0.0, "commission": f["commission_per_trade"],
                "sec_fee": math.ceil(notional * f["sec_fee_rate"] * 100) / 100,
                "finra_taf": min(f["finra_taf_max"], math.ceil(qty * f["finra_taf_per_share"] * 100) / 100)}

    def _book_fees(self, fees: dict, qty: float, fill: float, price: float) -> float:
        for k, v in fees.items():
            self.s["costs"][k] += v
        self.s["costs"]["slippage"] += qty * abs(fill - price)
        return sum(fees.values())

    def _option_fees(self, qty: float, notional: float, buy: bool) -> dict:
        """Per-contract option fees for one leg (config/arena.json "fees"); a sale also pays the SEC fee."""
        f = config.arena()["fees"]
        contracts = qty / 100
        return {"commission": f["commission_per_trade"] + contracts * f["option_fee_per_contract"],
                "finra_taf": contracts * f["option_reg_fee_per_contract"],
                "sec_fee": 0.0 if buy else math.ceil(notional * f["sec_fee_rate"] * 100) / 100}

    def write_option(self, sym: str, qty: float, price: float, when: str, reason: str = "spread: sold leg",
                     slip: float | None = None) -> dict | None:
        """Sell `qty` option shares to open (qty > 0): only as a spread's sold leg (open_spread). At the bid of a live
        quote, else the model price less slippage. Ledger side "SHORT", lots in state["shorts"] like a short stock."""
        if qty < 1e-6 or price <= 0 or self.s["busted"] or " " not in sym or self.long_qty(sym) > EPS:
            return None
        if slip is None:
            slip = self._slippage(sym, qty * price, None, None, price)
        fill = price * (1 - slip)
        ba = (getattr(self, "quotes_now", None) or {}).get(sym)
        if ba and ba[0] and ba[1]:
            fill = float(ba[0])
        notional = qty * fill
        fee_total = self._book_fees(self._option_fees(qty, notional, buy=False), qty, fill, price)
        self.s["cash"] += notional - fee_total
        self.s.setdefault("shorts", {}).setdefault(sym, []).append(
            {"qty": qty, "price": (notional - fee_total) / qty, "date": when[:10]})
        rec = {"time": when, "sym": sym, "side": "SHORT", "qty": round(qty, LEDGER_DP), "price": round(fill, LEDGER_DP),
               "ref": round(price, LEDGER_DP), "fees": round(fee_total, 6), "reason": reason, "dp": LEDGER_DP}
        self.s["trades"].append(rec)
        return rec

    def _leg_price(self, sym: str, side: str, px: dict) -> float:
        """What one leg would fill at: the ask (buy) or bid (sell) of a live quote, else the price +- slippage."""
        ba = (getattr(self, "quotes_now", None) or {}).get(sym)
        if ba and ba[0] and ba[1]:
            return float(ba[1] if side == "BUY" else ba[0])
        slip = self._slippage(sym, 0.0, None, None, px[sym])
        return px[sym] * (1 + slip) if side == "BUY" else px[sym] * (1 - slip)

    def open_spread(self, key: str, long_sym: str, short_sym: str, budget: float, px: dict, when: str,
                    meta: dict | None = None, cash_only: bool = True) -> list:
        """Open one defined-risk spread: buy `long_sym`, sell `short_sym` (same underlying, type and expiry), as
        many contracts as make its maximum loss `budget` dollars (fees included), never more than the cash it
        can spend (cash_only: it sells some stocks and funds first, as for any option). Needs a price for BOTH legs
        (live: a real quote for each), else it opens nothing. Returns the fills."""
        from .options import parse, spread_type
        if self.s["busted"] or not (px.get(long_sym) and px.get(short_sym)) or budget <= 50:
            return []
        u, exp, kind, k_long = parse(long_sym)
        u2, exp2, kind2, k_short = parse(short_sym)
        if (u, exp, kind) != (u2, exp2, kind2) or k_long == k_short:
            return []   # never a naked or mismatched sold leg
        typ, credit = spread_type(kind, k_long, k_short)
        width = abs(k_long - k_short)
        net = self._leg_price(long_sym, "BUY", px) - self._leg_price(short_sym, "SELL", px)   # paid per share
        loss_ps = net + width if credit else net
        f = config.arena()["fees"]
        fee_ps = 2 * (f["option_fee_per_contract"] + f["option_reg_fee_per_contract"]) / 100
        if loss_ps <= 0 or (not credit and net >= width):
            return []   # a quote that can't be right (a riskless spread): wait for a sane one
        fills = []
        if cash_only:
            fills += self._raise_cash(budget, px, when, meta or {})
        room = max(0.0, self.free_cash()) * 0.995
        qty = min(budget, room) / (loss_ps + fee_ps)
        if qty * loss_ps <= 50:
            return fills
        long_fill = self.trade(long_sym, qty, px[long_sym], when, "spread: bought leg", forced=True)
        if not long_fill:
            return fills
        short_fill = self.write_option(short_sym, qty, px[short_sym], when)
        if not short_fill:   # never left holding half a spread
            self.trade(long_sym, -qty, px[long_sym], when, "spread: could not sell its other leg", forced=True)
            return fills
        paid = (qty * long_fill["price"] + long_fill["fees"] - qty * short_fill["price"] + short_fill["fees"]) / qty
        self.s.setdefault("spreads", []).append({"key": key, "long": long_sym, "short": short_sym, "qty": qty,
                                                  "type": typ, "credit": credit, "width": width,
                                                  "net": round(paid, 6), "opened": when[:10]})
        return fills + [long_fill, short_fill]

    def close_spread(self, sp: dict, px: dict, when: str, reason: str = "spread closed", forced: bool = False) -> list:
        """Close one spread as a unit: buy back the sold leg, sell the bought leg. Only with a price for both legs
        (forced, for a margin call or a wiped-out account: whatever price it has)."""
        prices = {k: px.get(k) or (self.s["last_prices"].get(k) if forced else None) for k in (sp["long"], sp["short"])}
        if not all(prices.values()):
            return []
        out = []
        q_short = self.short_qty(sp["short"])
        if q_short > EPS:
            out.append(self._cover(sp["short"], q_short, prices[sp["short"]], when, reason, None, None, True, None))
        q_long = self.long_qty(sp["long"])
        if q_long > EPS:
            out.append(self.trade(sp["long"], -q_long, prices[sp["long"]], when, reason, forced=True))
        self.prune_spreads()
        return [x for x in out if x]

    def prune_spreads(self) -> None:
        """Forget spreads whose sold leg is gone (closed or expired). A sold leg is never left uncovered: if the
        bought leg is gone first (it can't, short of a wiped-out account), the sold one is bought back at once."""
        if "spreads" not in self.s:
            return
        keep = []
        for sp in self.s["spreads"]:
            if self.short_qty(sp["short"]) <= EPS:
                continue
            excess = self.short_qty(sp["short"]) - self.long_qty(sp["long"])
            if excess > 1e-6:
                p = self.s["last_prices"].get(sp["short"])
                if p:
                    self._cover(sp["short"], excess, p, self.s.get("last_interest_date") or sp["opened"],
                                "spread: bought back, its covering leg was gone", None, None, True, 0.0)
                if self.short_qty(sp["short"]) <= EPS:
                    continue
            keep.append(sp)
        if keep:
            self.s["spreads"] = keep
        else:
            self.s.pop("spreads")

    def expire_short(self, sym: str, intrinsic: float, when: str) -> dict | None:
        """A spread's sold option at expiry: bought back at its intrinsic value in cash (a simplification: no early
        assignment, no shares delivered), or expired worthless (the whole premium kept). Ledger side "COVER"."""
        q = self.short_qty(sym)
        if q <= EPS:
            return None
        if intrinsic > 0.005:
            return self._cover(sym, q, intrinsic, when, "expired ITM (settled)", None, None, True, 0.0)
        return self._cover(sym, q, 0.0, when, "expired worthless", None, None, True, 0.0)

    def open_short(self, sym: str, qty: float, price: float, when: str, reason: str = "short",
                   adv: float | None = None, vol: float | None = None, slip: float | None = None) -> dict | None:
        """Sell `qty` borrowed shares (qty > 0). The proceeds go into cash, held aside by the broker: they never
        reduce margin interest. A short sale pays the SEC fee and FINRA TAF like any sale. Ledger side "SHORT"."""
        if qty < 1e-6 or price <= 0 or self.s["busted"] or not shortable(sym) or self.long_qty(sym) > EPS:
            return None
        if slip is None:
            slip = self._slippage(sym, qty * price, adv, vol, price)
        fill = price * (1 - slip)
        notional = qty * fill
        fee_total = self._book_fees(self._sale_fees(notional, qty), qty, fill, price)
        self.s["cash"] += notional - fee_total
        had = self.short_qty(sym) > EPS
        self.s.setdefault("shorts", {}).setdefault(sym, []).append(
            {"qty": qty, "price": (notional - fee_total) / qty, "date": when[:10]})
        lows = self.s.setdefault("troughs", {})
        lows[sym] = min(lows.get(sym, price), price) if had else price
        rec = {"time": when, "sym": sym, "side": "SHORT", "qty": round(qty, LEDGER_DP), "price": round(fill, LEDGER_DP),
               "ref": round(price, LEDGER_DP), "fees": round(fee_total, 6), "reason": reason, "dp": LEDGER_DP}
        self.s["trades"].append(rec)
        return rec

    def _cover(self, sym: str, qty: float, price: float, when: str, reason: str, adv, vol, forced: bool,
               slip: float | None) -> dict | None:
        """Buy back `qty` shorted shares, oldest short first. Gain = what the short sold for minus what it cost to buy
        back (no cap on the loss). Always short-term for tax (a short sale's holding period is the closing
        purchase's). The wash-sale rule is not applied to shorts (a simplification). Ledger side "COVER"."""
        if qty < 1e-6:
            return None
        if not forced and self.equity() < config.arena()["margin"]["pdt_min_equity"] and \
                any(l["date"] == when[:10] for l in self.s["shorts"].get(sym, [])):
            return None   # pattern-day-trader rule: under $25k, no buying back a short opened today
        if slip is None:
            slip = self._slippage(sym, qty * price, adv, vol, price)
        fill = price * (1 + slip)
        f = config.arena()["fees"]
        fees = {"commission": f["commission_per_trade"]}
        if " " in sym:   # a spread's sold option bought back: per-contract fees, at the ask of a live quote
            ba = (getattr(self, "quotes_now", None) or {}).get(sym)
            if ba and ba[0] and ba[1] and slip:
                fill = float(ba[1])
            fees = self._option_fees(qty, 0.0, buy=True) if price > 0 else {"commission": 0.0}
        notional = qty * fill
        fee_total = self._book_fees(fees, qty, fill, price)
        self.s["cash"] -= notional + fee_total
        cost_ps = (notional + fee_total) / qty
        lots, remaining, gain = self.s["shorts"][sym], qty, 0.0
        while remaining > EPS and lots:
            lot = lots[0]
            q = min(lot["qty"], remaining)
            g = q * (lot["price"] - cost_ps)
            self.s["realized"].append({"date": when[:10], "sym": sym, "qty": round(q, 6),
                                       "proceeds": round(q * lot["price"], 2), "basis": round(q * cost_ps, 2),
                                       "gain": round(g, 2), "wash_disallowed": 0.0, "term": "ST", "short": True})
            gain += g
            lot["qty"] -= q
            remaining -= q
            if lot["qty"] <= EPS:
                lots.pop(0)
        if self.short_qty(sym) < EPS:
            self.s["shorts"].pop(sym, None)
            self.s.get("troughs", {}).pop(sym, None)
        if not self.s["shorts"]:
            self.s.pop("shorts")
        rec = {"time": when, "sym": sym, "side": "COVER", "qty": round(qty, LEDGER_DP), "price": round(fill, LEDGER_DP),
               "ref": round(price, LEDGER_DP), "fees": round(fee_total, 6), "reason": reason, "dp": LEDGER_DP,
               "gain": round(gain, 2)}
        self.s["trades"].append(rec)
        return rec

    def payout_owed(self, sym: str, shares: float, per_share: float, ex_date: str, when: str) -> dict | None:
        """A short pays the lender every payout on the shares it borrowed: shares x per_share out of cash. Ledger:
        a "DIVIDEND" row with a negative quantity and amount (replay adds it up the same way). Tax: a short-term
        capital loss (in real life it is added to the buy-back cost when the short is held 45 days or less; booking
        it at once only moves it earlier in the same year)."""
        if shares <= EPS or per_share <= 0 or self.s["busted"]:
            return None
        shares, per_share = round(shares, LEDGER_DP), round(per_share, LEDGER_DP)
        cash = shares * per_share
        self.s["cash"] -= cash
        rec = {"time": when, "sym": sym, "side": "DIVIDEND", "qty": -shares, "price": per_share, "ref": per_share,
               "fees": 0.0, "reason": "payout owed on a short", "amount": -round(cash, 2), "ex_date": ex_date,
               "dp": LEDGER_DP}
        self.s["realized"].append({"date": when[:10], "sym": sym, "qty": round(shares, 6), "proceeds": 0.0,
                                   "basis": round(cash, 2), "gain": -round(cash, 2), "wash_disallowed": 0.0,
                                   "term": "ST", "kind": "short_payout"})
        self.s["trades"].append(rec)
        return rec

    def expire(self, sym: str, intrinsic: float, when: str) -> dict | None:
        """Option expiration: in-the-money contracts are settled at intrinsic value, the rest expire worthless."""
        q = self.long_qty(sym)
        if q <= EPS:
            return None
        if intrinsic > 0.005:
            return self.trade(sym, -q, intrinsic, when, "expired ITM (settled)", forced=True, slip=0.0)
        rec = {"time": when, "sym": sym, "side": "EXPIRE", "qty": round(q, LEDGER_DP), "price": 0.0, "ref": 0.0,
               "fees": 0.0, "reason": "expired worthless", "dp": LEDGER_DP}
        rec["gain"] = round(self._close_lots(sym, q, 0.0, when), 2)
        self.s["lots"].pop(sym, None)
        self.s["peaks"].pop(sym, None)
        self.s["trades"].append(rec)
        return rec

    def payout(self, sym: str, shares: float, per_share: float, ex_date: str, when: str) -> dict | None:
        """A cash payout (dividend): shares x per_share in cash, no fees. Written to the trades ledger as a
        "DIVIDEND" row (qty = shares, price = dollars per share) so the replay check can add it up, and to the tax
        record as ordinary income (term "ST", kind "payout": taxed on its own via payouts_by_year, never netted against
        trading losses; the generic setting treats it as non-qualified, since the bots rarely hold a fund the 61 days
        a qualified dividend needs). Use arena.step.payouts, which decides
        who is owed what and pays each ex-date once."""
        if shares <= EPS or per_share <= 0 or self.s["busted"]:
            return None
        shares, per_share = round(shares, LEDGER_DP), round(per_share, LEDGER_DP)
        cash = shares * per_share
        self.s["cash"] += cash
        rec = {"time": when, "sym": sym, "side": "DIVIDEND", "qty": shares, "price": per_share, "ref": per_share,
               "fees": 0.0, "reason": "fund payout", "amount": round(cash, 2), "ex_date": ex_date, "dp": LEDGER_DP}
        self.s["realized"].append({"date": when[:10], "sym": sym, "qty": round(shares, 6), "proceeds": round(cash, 2),
                                   "basis": 0.0, "gain": round(cash, 2), "wash_disallowed": 0.0, "term": "ST",
                                   "kind": "payout"})
        self.s["trades"].append(rec)
        return rec

    def _pdt_ok(self, sym: str, when: str) -> bool:
        """Under $25k, selling shares bought today would be a day trade: blocked."""
        if config.sym_info(sym)["class"] == "crypto":
            return True
        if self.equity() >= config.arena()["margin"]["pdt_min_equity"]:
            return True
        return not any(l["date"] == when[:10] for l in self.s["lots"].get(sym, []))

    def _close_lots(self, sym: str, qty: float, proceeds_ps: float, when: str) -> float:
        lots = self.s["lots"].get(sym, [])
        remaining, total_gain = qty, 0.0
        wash_applies = config.sym_info(sym)["class"] != "crypto" or config.arena()["tax"]["wash_sale_crypto"]
        while remaining > EPS and lots:
            lot = lots[0]
            q = min(lot["qty"], remaining)
            gain = q * (proceeds_ps - lot["cost"])
            held = (_d(when) - _d(lot["date"])).days
            disallowed = 0.0
            if gain < 0 and wash_applies:
                disallowed = self._wash_lookback(sym, lots[1:], -gain, q, when)
            self.s["realized"].append({"date": when[:10], "sym": sym, "qty": round(q, 6),
                                       "proceeds": round(q * proceeds_ps, 2), "basis": round(q * lot["cost"], 2),
                                       "gain": round(gain + disallowed, 2), "wash_disallowed": round(disallowed, 2),
                                       "term": "LT" if held > 365 else "ST"})
            total_gain += gain
            lot["qty"] -= q
            remaining -= q
            if lot["qty"] <= EPS:
                lots.pop(0)
        return total_gain

    def _wash_lookback(self, sym, other_lots, loss, q, when) -> float:
        """Loss sale with shares bought in the prior 30 days still held: disallow and add to their basis."""
        loss_ps = loss / q
        cutoff = _d(when) - timedelta(days=30)
        disallowed, need = 0.0, q
        for l in other_lots:
            if need <= EPS:
                break
            if _d(l["date"]) >= cutoff:
                take = min(l["qty"], need)
                l["cost"] += loss_ps * take / l["qty"]
                disallowed += loss_ps * take
                need -= take
        if need > EPS:
            # No replacement yet: a buy within the next 30 days will trigger the rule.
            self.s["wash_pending"].append({"sym": sym, "date": when[:10], "loss_ps": loss_ps, "qty": need})
        return disallowed

    def _apply_pending_wash(self, sym, lot, when) -> None:
        keep = []
        for w in self.s["wash_pending"]:
            age = (_d(when) - _d(w["date"])).days
            if age > 30:
                continue
            if w["sym"] == sym and lot["qty"] > EPS and w["qty"] > EPS:
                take = min(w["qty"], lot["qty"])
                lot["cost"] += w["loss_ps"] * take / lot["qty"]
                w["qty"] -= take
                # Re-open the disallowed piece of the earlier realized loss.
                for r in reversed(self.s["realized"]):
                    if r["sym"] == sym and r["date"] == w["date"] and r["gain"] < 0:
                        add = min(-r["gain"], w["loss_ps"] * take)
                        r["gain"] = round(r["gain"] + add, 2)
                        r["wash_disallowed"] = round(r.get("wash_disallowed", 0) + add, 2)
                        break
            if w["qty"] > EPS:
                keep.append(w)
        self.s["wash_pending"] = keep

    # ------------------------------------------------------------ risk
    def enforce_margin(self, prices: dict, when: str, meta: dict | None = None) -> list:
        """Margin call: liquidate pro-rata until equity covers maintenance with a 10% cushion."""
        fills = []
        eq = self.equity(prices)
        if eq <= 0:
            for sym, q in list(self.positions().items()):
                fills.append(self.trade(sym, -q, prices.get(sym, 0), when, "account wiped out", forced=True))
            self.s["busted"] = True
            return [f for f in fills if f]
        if eq >= self.maint_requirement(prices):
            return fills
        self.s["margin_calls"] += 1
        legs = self.spread_legs()
        for _ in range(30):
            req = self.maint_requirement(prices)
            if self.equity(prices) >= req * 1.1 or not self.positions():
                break
            others = {k: q for k, q in self.positions().items() if k not in legs}
            if not others or not any(prices.get(k) or self.s["last_prices"].get(k) for k in others):
                for sp in list(self.spreads()):   # only spreads left: close them, each as a unit
                    fills += self.close_spread(sp, prices, when, "margin call", forced=True)
                break
            for sym, q in list(others.items()):
                px = prices.get(sym) or self.s["last_prices"].get(sym)
                if not px:
                    continue   # no price at all: can't sell it; the other holdings cover the call
                m = (meta or {}).get(sym, {})
                fills.append(self.trade(sym, -q * 0.15, px, when, "margin call", m.get("adv"), m.get("vol"),
                                        forced=True))
        return [f for f in fills if f]

    def check_stops(self, prices: dict, stop: float, when: str, meta: dict | None = None, basis: str = "trailing",
                    skip: tuple = (), lows: dict | None = None) -> list:
        """Sell anything that fell `stop` below its high (trailing) or below what was paid (purchase).
        `lows` (research only, backtest --intraday-stops): trigger on the day's low instead and fill at the stop
        level (or at `prices` if that is already lower), approximating a stop watched all day."""
        fills = []
        for sym, q in list(self.positions().items()):
            if " " in sym or sym in skip:
                continue
            p = prices.get(sym)
            if q < 0:   # a short: the safety net buys it back after a rise (day lows don't apply)
                f = self._short_stop(sym, q, p, stop, when, meta, basis)
                if f:
                    fills.append(f)
                continue
            if basis == "purchase":
                lots = self.s["lots"].get(sym) or []
                ref = sum(l["qty"] * l["cost"] for l in lots) / q if q else None
                label = f"stop {stop:.0%} below purchase"
            else:
                ref, label = self.s["peaks"].get(sym), f"trailing stop {stop:.0%}"
            level = ref * (1 - stop) if ref else None
            trigger = p if lows is None else lows.get(sym)
            if not (level and p and trigger and trigger < level):
                continue
            if lows is not None:
                p, label = min(p, level), label + " (intraday low)"
            m = (meta or {}).get(sym, {})
            f = self.trade(sym, -q, p, when, label, m.get("adv"), m.get("vol"))
            if f:
                self.s["stopped"][sym] = when[:10]
                fills.append(f)
        return fills

    def _short_stop(self, sym, q, p, stop, when, meta, basis) -> dict | None:
        if basis == "purchase":
            lots = self.s["shorts"].get(sym) or []
            ref = sum(l["qty"] * l["price"] for l in lots) / -q if q else None
            label = f"short stop {stop:.0%} above where it sold"
        else:
            ref, label = (self.s.get("troughs") or {}).get(sym), f"short stop {stop:.0%} above its low"
        if not (ref and p and p > ref * (1 + stop)):
            return None
        m = (meta or {}).get(sym, {})
        f = self.trade(sym, -q, p, when, label, m.get("adv"), m.get("vol"))
        if f:
            self.s["stopped"][sym] = when[:10]
        return f

    def _raise_cash(self, need: float, prices: dict, when: str, meta: dict) -> list:
        """Options are paid in cash, never with borrowed money (League accounts): when cash on hand is short of an
        option's cost, sell the stocks and funds it owns, evenly, to raise the difference first. A sale pays back
        any margin loan before it adds to cash, so with a loan the sale covers the loan too."""
        short = need / 0.995 - self.free_cash()
        longs = {k: v for k, v in self.market_value(prices).items()
                 if v > 0 and " " not in k and config.sym_info(k)["class"] != "crypto" and prices.get(k)}
        total = sum(longs.values())
        if short <= 50 or total <= 0:
            return []
        f = min(1.0, short * 1.01 / total)
        out = []
        for k, v in sorted(longs.items()):
            m = meta.get(k, {})
            out.append(self.trade(k, -self.long_qty(k) * f, prices[k], when, "sold to pay for an option in cash",
                                  m.get("adv"), m.get("vol")))
        return [x for x in out if x]

    def free_cash(self) -> float:
        """Cash it can spend without borrowing: short sale proceeds and spread collateral are held aside by the broker."""
        return self.cash - self.reserved_cash()

    def rebalance(self, targets: dict, prices: dict, when: str, band: float, meta: dict | None = None,
                  stop_cooldown_days: int = 5, options_cash_only: bool = False) -> list:
        """Move toward target weights (fraction of equity). Sells first, then buys within buying power.
        A negative weight is a short (stocks and funds only). With options_cash_only (League accounts), an option is
        bought only with cash on hand, never with borrowed money, as at a real broker."""
        meta = meta or {}
        eq = self.equity(prices)
        if eq <= 0 or self.s["busted"]:
            return []
        # Respect trailing-stop cooldowns.
        for sym, d in list(self.s["stopped"].items()):
            if (_d(when) - _d(d)).days > stop_cooldown_days or sym not in targets:
                self.s["stopped"].pop(sym)
            else:
                targets = {k: v for k, v in targets.items() if k != sym}
        legs = self.spread_legs()   # League spreads trade as units (options.trade_spreads), never here
        targets = {s: w for s, w in targets.items()
                   if not s.startswith("_") and s not in legs and (w > 1e-4 or (w < -1e-4 and shortable(s)))
                   and prices.get(s)}
        # Cap total initial-margin use at 100% of equity (Reg T / 4210). Longs and shorts share the one limit.
        used = sum(w * self.reqs(s, when)[0] if w > 0 else -w * short_reqs(s, prices[s])[0] for s, w in targets.items())
        if used > 0.98:
            targets = {s: w * 0.98 / used for s, w in targets.items()}
        # Not asked to borrow (longs add up to 100% or less, no shorts): never spend more than the cash on hand. Each
        # buy is sized on equity and then pays the spread and fees, so without this a fully invested account slid a few
        # dollars into a margin loan (Dec 28: League recipes showed "Borrowing $35 on margin").
        unlevered = (sum(w for w in targets.values() if w > 0) <= 1.0 + 1e-9 and all(w >= 0 for w in targets.values())
                     and not self.stock_shorts())
        mv = self.market_value(prices)
        # Options count as holdings too (they used to be skipped, which re-bought the same option every day).
        cur = {s: v / eq for s, v in mv.items() if s not in legs}
        fills = []
        if unlevered:
            # New holdings need cash: trim what sits above its target first, whatever the band (Dec 28: Whale
            # Watcher's 99% S&P filler stayed whole inside its wide band and its new pick was bought on margin).
            new = sum(w for s, w in targets.items() if w > 0 and cur.get(s, 0.0) <= 0)
            need = new * eq - self.free_cash() * 0.995
            over = {s: cur[s] - targets.get(s, 0.0) for s in cur
                    if cur[s] > 0 and cur[s] - targets.get(s, 0.0) > 1e-4 and prices.get(s) and " " not in s}
            if need > 50 and over:
                total = sum(over.values()) * eq
                for s in sorted(over):
                    amt = min(over[s] * eq, need * over[s] * eq / total)
                    if amt > 50:
                        m = meta.get(s, {})
                        f = self.trade(s, -amt / prices[s], prices[s], when, "rebalance", m.get("adv"), m.get("vol"))
                        if f:
                            fills.append(f)
                mv = self.market_value(prices)
                cur = {s: v / eq for s, v in mv.items() if s not in legs}
        # Sells first (most negative change), then buys. The symbol breaks ties so the order never depends on
        # Python's per-run set ordering (equal-weight picks tie; buying power can run out partway through).
        for sym in sorted(set(cur) | set(targets), key=lambda s: (targets.get(s, 0) - cur.get(s, 0), s)):
            tw, cw = targets.get(sym, 0.0), cur.get(sym, 0.0)
            diff = tw - cw
            if tw * cw > 0 and abs(diff) < band:   # same side (both long or both short) and inside the band
                continue
            if abs(diff) * eq < 50:
                continue
            p = prices.get(sym)
            if not p:
                continue   # no live price: leave it as it is (a halted or bought-out stock is not sold at a stale price)
            m = meta.get(sym, {})
            if tw < 0 and diff < 0:   # open or add to a short (selling any long shares first)
                if cw > 0:
                    fills.append(self.trade(sym, -self.long_qty(sym), p, when, "exit", m.get("adv"), m.get("vol")))
                add = -tw if cw > 0 else -diff
                room = (self.equity(prices) - self.buying_power_used(prices)) / short_reqs(sym, p)[0]
                amt = min(add * eq, room * 0.995)
                if amt > 50:
                    fills.append(self.open_short(sym, amt / p, p, when, "short" if cw >= 0 else "short more",
                                                 m.get("adv"), m.get("vol")))
                continue
            if cw < 0 and diff > 0:   # buy back (cover) a short, then buy any long shares the target asks for
                qty = self.short_qty(sym) if tw >= 0 else diff * eq / p
                fills.append(self.trade(sym, qty, p, when, "cover" if tw >= 0 else "cover some", m.get("adv"), m.get("vol")))
                if tw * eq <= 50:
                    continue
                cw, diff = 0.0, tw
            if diff < 0:
                qty = -self.qty(sym) if tw == 0 else diff * eq / p
                fills.append(self.trade(sym, qty, p, when, "rebalance" if tw else "exit", m.get("adv"), m.get("vol")))
            else:
                # Buying power left after current positions.
                req0 = self.reqs(sym, when)[0]
                room = (self.equity(prices) - self.buying_power_used(prices)) / req0
                cls = config.sym_info(sym)["class"]
                if options_cash_only and cls == "option":   # a LEAPS on margin: 75% of it in cash (req0)
                    fills += self._raise_cash(min(diff * eq, room * 0.995) * req0, prices, when, meta)
                if cls == "crypto" or (options_cash_only and cls == "option") or unlevered:
                    cash_room = max(0.0, self.free_cash())
                    room = min(room, cash_room / req0 if cls == "option" and not unlevered else cash_room)
                spend = min(diff * eq, room * 0.995)
                if cls == "option" and spend > 50:
                    # Size an option by what it fills at (the ask live, the model price plus the half-spread in a
                    # backtest), so the weight is what it pays and a LEAPS loan stays within 25% of its marked value
                    # after paying the spread (Dec 29). free / (req0 x mid + spread paid) contracts' worth at most.
                    ba = (getattr(self, "quotes_now", None) or {}).get(sym)
                    fill = float(ba[1]) if ba and ba[0] and ba[1] else p * (1 + self._slippage(sym, spend, None, None, p))
                    free = self.equity(prices) - self.buying_power_used(prices)
                    q = min(diff * eq / fill, free * 0.995 / (req0 * p + max(0.0, fill - p)))
                    if unlevered:
                        q = min(q, max(0.0, self.free_cash()) * 0.995 / fill)
                    elif options_cash_only:
                        q = min(q, max(0.0, self.free_cash()) * 0.995 / (req0 * fill))
                    spend = q * p
                if spend > 50:
                    fills.append(self.trade(sym, spend / p, p, when, "entry" if cw == 0 else "rebalance",
                                            m.get("adv"), m.get("vol")))
        return [f for f in fills if f]

    def to_dict(self) -> dict:
        return self.s
