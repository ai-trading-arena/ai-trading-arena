# 16. Early read on Moonshot's option model (Dec 28; backlog item for Dec 31, pulled forward)

## Question
Live updates since Dec 21 have compared the few real Alpaca option quotes near Moonshot's pick with the price the
model gives (Black-Scholes on recent realized volatility x 1.10, plus spread). If real prices are well below the model,
the backtest buys fewer contracts per dollar than real life would, and Moonshot's goal odds could be off.

## Evidence so far
- `option_model_gap` in the 7-day health check (median of each update's real/model - 1): **-0.382**, the same as the
  -35% to -40% seen on Dec 22-23. Still only 2 to 4 usable quotes a day, near one pick (NUGT calls), so it is one
  underlying and one week: not enough to retune `implied_vol`.

## Test
`python -m arena.backtest moonshot --no-save`, once as is and once with every model option price scaled by 0.62 (the
gap above), on the same 3-month windows (generic tax setting, local run).

| Option prices | Hit $1M | Lose half | Wiped out | Made money | Typical | Good case (1 in 10) | Since 2020 hit |
|---|---|---|---|---|---|---|---|
| Model as is | 3.3% | 60.9% | 24.4% | 25.0% | $29,123 | $282,553 | 2.1% |
| Model x 0.62 | 3.2% | 62.3% | 25.0% | 24.9% | $28,053 | $275,898 | 2.1% |

## Verdict: no change (research only)
Cheaper options buy more contracts, but every later mark and sale is cheaper by the same factor, so gains and losses
scale together; spreads and fees, which don't scale, eat slightly more. The goal odds barely move, so the model's
level is not what decides Moonshot's chances: its bold sizing and the underlying's path are. Keep the model; recheck
on Jan 11 with a week of Season 1 quotes across more underlyings (backlog "calibrate Moonshot's option model"), and
look then at whether the gap depends on how far out of the money and how long the option has to run, which a single
scale factor can't show.
