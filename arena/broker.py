"""Simulated brokerage account.

Models what a real retail margin account does to you:
  * fills at the quote plus spread/slippage and square-root market impact
  * SEC Section 31 fee and FINRA TAF on sells, crypto trading fee
  * Reg T initial margin, FINRA 4210 maintenance (leveraged ETFs need
    25% x leverage), cash-only crypto, daily margin interest, margin calls
    with forced liquidation
  * pattern-day-trader restriction under $25k
  * FIFO tax lots, short-term vs long-term, wash-sale disallowance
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

    def qty(self, sym: str) -> float:
        return sum(l["qty"] for l in self.s["lots"].get(sym, []))

    def positions(self) -> dict:
        return {s: self.qty(s) for s, lots in self.s["lots"].items() if lots and self.qty(s) > EPS}

    def market_value(self, prices: dict | None = None) -> dict:
        px = prices or self.s["last_prices"]
        return {s: q * px.get(s, self.s["last_prices"].get(s, 0.0)) for s, q in self.positions().items()}

    def equity(self, prices: dict | None = None) -> float:
        return self.cash + sum(self.market_value(prices).values())

    def maint_requirement(self, prices: dict | None = None) -> float:
        return sum(v * margin_reqs(s)[1] for s, v in self.market_value(prices).items())

    def buying_power_used(self, prices: dict | None = None) -> float:
        return sum(v * margin_reqs(s)[0] for s, v in self.market_value(prices).items())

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
        return sum(l["qty"] * (px.get(s, 0.0) - l["cost"]) for s, lots in self.s["lots"].items() for l in lots)

    def tax_estimate(self, year: int, liquidate: bool = True, prices: dict | None = None) -> dict:
        """Tax on this year's realized gains; with liquidate=True also on open positions as if sold now."""
        st, lt = self.realized_by_year(year)
        if liquidate:
            st += self.unrealized(prices)
        return taxes.estimate(st, lt, ordinary=self.payouts_by_year(year))

    # ------------------------------------------------------------ marking
    def mark(self, prices: dict, today: str) -> None:
        self.s["last_prices"].update({k: v for k, v in prices.items() if v and v > 0})
        for sym in self.positions():
            p = self.s["last_prices"].get(sym)
            if p:
                self.s["peaks"][sym] = max(self.s["peaks"].get(sym, p), p)
        self.accrue_interest(today)

    def accrue_interest(self, today: str) -> None:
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

    # ------------------------------------------------------------ trading
    def _slippage(self, sym: str, notional: float, adv: float | None, vol: float | None) -> float:
        f = config.arena()["fees"]
        cls = config.sym_info(sym)["class"]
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
        if side == "SELL":
            qty = -min(-qty, self.qty(sym))
            if qty > -1e-6:
                return None
            if not forced and not self._pdt_ok(sym, when):
                return None
        if slip is None:
            slip = self._slippage(sym, abs(qty) * price, adv, vol)
        fill = price * (1 + slip) if side == "BUY" else price * (1 - slip)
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
            if self.qty(sym) < EPS:
                self.s["lots"].pop(sym, None)
                self.s["peaks"].pop(sym, None)
        self.s["trades"].append(rec)
        return rec

    def expire(self, sym: str, intrinsic: float, when: str) -> dict | None:
        """Option expiration: in-the-money contracts are settled at intrinsic value, the rest expire worthless."""
        q = self.qty(sym)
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
        for _ in range(30):
            req = self.maint_requirement(prices)
            if self.equity(prices) >= req * 1.1 or not self.positions():
                break
            for sym, q in list(self.positions().items()):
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

    def rebalance(self, targets: dict, prices: dict, when: str, band: float, meta: dict | None = None,
                  stop_cooldown_days: int = 5) -> list:
        """Move toward target weights (fraction of equity). Sells first, then buys within buying power."""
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
        targets = {s: w for s, w in targets.items() if w > 1e-4 and prices.get(s)}
        # Cap total initial-margin use at 100% of equity (Reg T / 4210).
        used = sum(w * margin_reqs(s)[0] for s, w in targets.items())
        if used > 0.98:
            targets = {s: w * 0.98 / used for s, w in targets.items()}
        mv = self.market_value(prices)
        # Options count as holdings too (they used to be skipped, which re-bought the same option every day).
        cur = {s: v / eq for s, v in mv.items()}
        fills = []
        # Sells first (most negative change), then buys. The symbol breaks ties so the order never depends on
        # Python's per-run set ordering (equal-weight picks tie; buying power can run out partway through).
        for sym in sorted(set(cur) | set(targets), key=lambda s: (targets.get(s, 0) - cur.get(s, 0), s)):
            tw, cw = targets.get(sym, 0.0), cur.get(sym, 0.0)
            diff = tw - cw
            if tw > 0 and cw > 0 and abs(diff) < band:
                continue
            if abs(diff) * eq < 50:
                continue
            p = prices.get(sym)
            if not p:
                continue   # no live price: leave it as it is (a halted or bought-out stock is not sold at a stale price)
            m = meta.get(sym, {})
            if diff < 0:
                qty = -self.qty(sym) if tw == 0 else diff * eq / p
                fills.append(self.trade(sym, qty, p, when, "rebalance" if tw else "exit", m.get("adv"), m.get("vol")))
            else:
                # Buying power left after current positions.
                room = (self.equity(prices) - self.buying_power_used(prices)) / margin_reqs(sym)[0]
                if config.sym_info(sym)["class"] == "crypto":
                    room = min(room, max(0.0, self.cash))
                spend = min(diff * eq, room * 0.995)
                if spend > 50:
                    fills.append(self.trade(sym, spend / p, p, when, "entry" if cw == 0 else "rebalance",
                                            m.get("adv"), m.get("vol")))
        return [f for f in fills if f]

    def to_dict(self) -> dict:
        return self.s
