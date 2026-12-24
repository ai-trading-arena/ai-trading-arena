"""Ledger replay check (architecture review finding 7, Dec 21): rebuild every account's holdings and cash from its
append-only trades ledger and compare with the saved state file. A mismatch means the state and the ledger drifted
(a lost write, a bug, a hand edit), and the season could no longer be rebuilt from its ledgers.

    STORE_DIR=../store python -m arena.replay        # exit code 1 on any mismatch
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict

from . import season as seasons, store


def _stock(st: dict, trades: list[dict]) -> list[str]:
    qty, cash, rounding = defaultdict(float), st.get("start_cash", 0.0), 0.0
    for t in trades:
        side, q, px, fee = str(t.get("side", "")).upper(), t.get("qty", 0.0), t.get("price", 0.0), t.get("fees", 0.0)
        # Rows written since Dec 22 carry "dp": prices and quantities to 10 decimals, fees to 6, so they rebuild cash
        # exactly and get no allowance. Older rows (no "dp", already on the data branch) rounded prices to 4
        # decimals, quantities to 6 and fees to cents: each can be off by up to half of each step, which for a cheap
        # option bought by the hundred thousand shares is dollars (season walk, Dec 22). Those rows keep the old
        # allowance, the exact rounding bound plus the earlier 2e-5 of the trade's value, so no old ledger that
        # passed before is flagged now. A marker beats guessing from the digits: a precise price can look rounded.
        if "dp" not in t:
            rounding += q * 0.00005 + px * 0.0000005 + 0.005 + 2e-5 * q * px
        if side == "BUY":
            qty[t["sym"]] += q
            cash -= q * px + fee
        elif side == "SELL":
            qty[t["sym"]] -= q
            cash += q * px - fee
        elif side == "EXPIRE":
            qty[t["sym"]] -= q
        elif side == "SHORT":      # League shorts (Dec 24): sold borrowed shares, the proceeds go into cash
            qty[t["sym"]] -= q
            cash += q * px - fee
        elif side == "COVER":      # bought them back
            qty[t["sym"]] += q
            cash -= q * px + fee
        elif side == "DIVIDEND":   # a cash payout: shares x dollars per share in cash, holdings unchanged
            cash += q * px         # (a short pays it instead: its row has a negative quantity)
    cash -= st.get("costs", {}).get("margin_interest", 0.0)
    cash -= st.get("costs", {}).get("borrow_fee", 0.0)
    cash -= sum(x.get("amount", 0.0) for x in st.get("taxes_paid", []))
    out = []
    held = {s: sum(l["qty"] for l in lots) for s, lots in st.get("lots", {}).items()}
    for s, lots in (st.get("shorts") or {}).items():
        held[s] = held.get(s, 0.0) - sum(l["qty"] for l in lots)
    for s in set(held) | {s for s, q in qty.items() if abs(q) > 1e-4}:
        if abs(held.get(s, 0.0) - qty.get(s, 0.0)) > max(1e-4, 1e-6 * abs(held.get(s, 0.0))):
            out.append(f"{s}: state holds {held.get(s, 0.0):.4f}, ledger adds up to {qty.get(s, 0.0):.4f}")
    # 50 cents covers float sums, not a lost trade; a ledger with older rows keeps the dollar it always had.
    if abs(cash - st.get("cash", 0.0)) > (1.0 if rounding else 0.5) + rounding:
        out.append(f"cash: state {st.get('cash', 0.0):,.2f}, ledger {cash:,.2f}")
    return out


def _event(st: dict, trades: list[dict]) -> list[str]:
    cash, open_keys = st.get("start_cash", 0.0), defaultdict(float)
    for t in trades:
        side = str(t.get("side", "")).lower()
        if side == "buy":
            cash -= t["qty"] * t["price"] + t.get("fees", 0.0)
            open_keys[t["sym"]] += t["qty"]
        elif side in ("settle", "sell"):
            cash += t["qty"] * t["price"] - t.get("fees", 0.0)
            open_keys[t["sym"]] -= t["qty"]
    out = []
    held = {k: p["qty"] for k, p in st.get("positions", {}).items()}
    for k in set(held) | {k for k, q in open_keys.items() if abs(q) > 1e-6}:
        if abs(held.get(k, 0.0) - open_keys.get(k, 0.0)) > 1e-4:
            out.append(f"{k}: state holds {held.get(k, 0.0)}, ledger adds up to {open_keys.get(k, 0.0)}")
    if abs(cash - st.get("cash", 0.0)) > 1.0:
        out.append(f"cash: state {st.get('cash', 0.0):,.2f}, ledger {cash:,.2f}")
    return out


def check() -> dict[str, list[str]]:
    """{"season/competitor": [problems]} for every account with a mismatch."""
    bad = {}
    for s in seasons.all_seasons():
        for cid in seasons.competitors(s):
            st = store.load_state(s["id"], cid)
            if not st:
                continue
            trades = store.read_jsonl(s["id"], cid, "trades")
            probs = (_event if st.get("kind") == "event" else _stock)(st, trades)
            if probs:
                bad[f"{s['id']}/{cid}"] = probs
    return bad


if __name__ == "__main__":
    bad = check()
    print(json.dumps(bad, indent=1) if bad else "every account matches its ledger")
    sys.exit(1 if bad else 0)
