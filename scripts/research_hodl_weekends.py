#!/usr/bin/env python3
"""HODL My Beer: decide only on stock-market days (today) vs every day (crypto trades 24/7). Standalone approximation
of research 18's breakout: buy a coin the day after its close tops its highest close of the last N days, sell the day
after it closes below the lowest of the last M; held coins share the book equally; cash earns 4%/yr; 0.35% per side."""
import numpy as np, pandas as pd
from pathlib import Path
H = str(Path(__file__).resolve().parents[1] / "data" / "history") + "/"
coins = ["BTC-USD", "ETH-USD", "SOL-USD"]
px = {c: pd.read_csv(H + c + ".csv", index_col=0, parse_dates=True)[["Open", "Close"]].dropna() for c in coins}
nyse = pd.read_csv(H + "SPY.csv", index_col=0, parse_dates=True).index
cal_all = px["BTC-USD"].index
COST, CASH = 0.0035, 0.04

def run(days, entry_n, exit_n, start, end, cash=100_000.0):
    """days: decision calendar. Signals from closes on `days`; fills at the next decision day's open."""
    d = days[(days >= start - pd.Timedelta(days=90)) & (days <= end)]
    close = pd.DataFrame({c: px[c]["Close"].reindex(d) for c in coins})
    opn = pd.DataFrame({c: px[c]["Open"].reindex(d) for c in coins})
    hi = close.rolling(entry_n).max().shift(1); lo = close.rolling(exit_n).min().shift(1)
    held, units, eq = set(), {}, cash
    idx = [i for i, t in enumerate(d) if t >= start]
    want = set()
    prev_t = None
    for i in idx:
        t = d[i]
        # fill yesterday's decision at today's open
        if want != held:
            val = cash + sum(units[c] * opn[c].iloc[i] for c in held if np.isfinite(opn[c].iloc[i]))
            target = val / len(want) if want else 0.0
            turnover = sum(abs((target if c in want else 0) - (units.get(c, 0) * opn[c].iloc[i] if c in held else 0)) for c in set(want) | held)
            val -= turnover * COST
            units = {c: target / opn[c].iloc[i] for c in want}
            cash = val - target * len(want)
            held = set(want)
        if prev_t is not None:
            cash *= (1 + CASH) ** ((t - prev_t).days / 365)
        prev_t = t
        eq = cash + sum(units[c] * close[c].iloc[i] for c in held)
        # decide at today's close
        want = set(held)
        for c in coins:
            x = close[c].iloc[i]
            if not np.isfinite(x) or not np.isfinite(hi[c].iloc[i]):
                continue
            if c not in held and x > hi[c].iloc[i]: want.add(c)
            if c in held and x < lo[c].iloc[i]: want.discard(c)
    return eq

starts = [t for t in nyse[(nyse >= "2018-03-01")][::5]]
rows = []
for k, s in enumerate(starts):
    j = nyse.get_loc(s) + 63
    if j >= len(nyse): break
    e = nyse[j]
    rows.append((s, run(nyse, 20, 10, s, e), run(cal_all, 28, 14, s, e), run(cal_all, 20, 10, s, e)))
df = pd.DataFrame(rows, columns=["start", "weekdays 20/10", "every day 28/14", "every day 20/10"])
for lab, m in (("2018-2019", df.start < "2020"), ("2020 on", df.start >= "2020"), ("all", df.start > "2000")):
    print(f"== {lab}: {m.sum()} windows")
    for col in df.columns[1:]:
        v = df.loc[m, col]
        print(f"  {col:18} median ${v.median():>9,.0f}  reach $200K {np.mean(v >= 200_000):5.1%}  made money {np.mean(v > 100_000):5.1%}  lose half {np.mean(v <= 50_000):5.1%}  p90 ${v.quantile(.9):>9,.0f}")
