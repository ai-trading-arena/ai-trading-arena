# 18 A second Moonshot Cup entry: crypto breakout or crash rebound? (Dec 28, 2026)

Why: in the rival Championship Cup (arena/cup.py) the Moonshot Cup (2 points) goes to the single highest after-tax
value among each team's Moonshot bots on Apr 2, 2027, and a team may enter 2. We enter one (Moonshot). A second entry
only adds anything if it does well in the windows where Moonshot does badly, so the measure that matters here is
P(the better of the two reaches X) against P(Moonshot reaches X), for X = $150K and $200K.

The owner picked two candidates. Both are new strategy types in `arena/strategies.py` with settings in
`config/strategies.json` under the ids `crypto_breakout` and `rebound`. Neither is in any season file: the owner decides.

## The two ideas
1. **Crypto breakout** (`crypto_breakout`). The classic channel breakout (Donchian; the "turtle" rules of the 1980s;
   for coins, time-series momentum is documented by Liu and Tsyvinski 2021, "Risks and Returns of Cryptocurrency"):
   buy a coin (Bitcoin, Ether, Solana) the day after it closes above its highest close of the last N trading days,
   sell after it closes below its lowest close of the last M days. Coins held share the book; the rest waits in
   T-bills. No margin: the engine treats coins as paid in full (`broker.margin_reqs`), and coins can't be shorted.
   Note: the rival Zero-Day Alpha runs a "Crypto Breakout" bot too.
2. **Crash rebound** (`rebound`). Capitulation buying in leveraged funds: when a 3x (or 2x) fund has fallen more than
   D% over the last n days and sits below its 50-day trend line, buy it on margin and hold for the bounce: sell after
   a take-profit gain from the signal close or after a maximum number of days. Distinct from Aggressive by design:
   Aggressive buys a 2-day dip only while a fund is above its 200-day line and sells on the first bounce (close
   over its 5-day average); the rebound bot buys only crashes below the trend line, holds for a bigger move, uses a
   wider pool (sector, China, energy, gold miners, silver, biotech) and can include inverse funds.

## Method
- Every 62-trading-day window (Jan 4 to Apr 2 is 62 trading days), a fresh $100,000 account starting every 5 trading
  days from Nov 2014 (599 windows), Season 1 rules, fees, spreads and margin as in `arena.backtest`, after tax with the
  local default tax setting (the same generic setting used publicly; no secret).
- Moonshot at its current settings with the Season 1 goal of $200K and banking at the goal (lock_in). Each candidate
  also banks a $200K goal, so "reaches $200K" means the same thing for both.
- In-sample: windows starting 2014 to 2019 (260). Out-of-sample: 2020 on (339). Settings picked on in-sample by the
  key measure (best-of-pair reaching $200K), then read out of sample.
- Signals use closes through the day before; trades at the next open. The backtest, like the live tick, decides
  once per stock-market day, so a coin's weekend moves are held, not traded (the live tick also decides only on
  market days).
- Windows overlap (each shares most days with its neighbours), so the effective sample is about 48 independent
  seasons, about 27 since 2020. Differences of a few points are noise.

## Results: every setting tried
Columns: P(reach $150K), P(reach $200K), median after tax, P(lose half), P(beat Moonshot in the same window),
correlation of window results with Moonshot's, then Moonshot alone vs the better of the pair at $150K and $200K.

Moonshot alone: P150 30.6% (IS 30.0%, OOS 31.0%), P200 25.5% (IS 26.5%, OOS 24.8%), median $80,422 (IS $63,329,
OOS $98,732), lose half 33.1%. S&P 500 buy and hold: median $102,652 IS, $103,688 OOS, never reaches $150K.

### Crypto breakout
| Setting | Span | P150 | P200 | Median | Lose half | Beat M | Corr | M150 -> best150 | M200 -> best200 |
|---|---|---|---|---|---|---|---|---|---|
| **20-day high / 10-day low, all 3 coins (chosen)** | IS | 16.5% | 7.3% | $105,846 | 0.4% | 66.9% | 0.13 | 30.0% -> 40.4% | 26.5% -> 29.6% |
| | OOS | 16.8% | 11.2% | $104,364 | 0.0% | 58.1% | 0.21 | 31.0% -> 41.0% | 24.8% -> 32.4% |
| 20 / 10, strongest coin only | IS | 13.8% | 5.8% | $105,320 | 0.4% | 65.0% | 0.11 | 30.0% -> 38.1% | 26.5% -> 28.5% |
| | OOS | 16.5% | 12.7% | $102,331 | 0.0% | 56.9% | 0.16 | 31.0% -> 41.0% | 24.8% -> 32.7% |
| 55 / 20, all 3 coins | IS | 11.5% | 4.6% | $101,586 | 0.0% | 65.4% | 0.18 | 30.0% -> 35.8% | 26.5% -> 27.3% |
| | OOS | 15.6% | 8.6% | $100,693 | 0.0% | 58.7% | 0.25 | 31.0% -> 38.6% | 24.8% -> 31.0% |
| 55 / 20, strongest coin only | IS | 12.3% | 5.4% | $101,586 | 0.0% | 65.8% | 0.19 | 30.0% -> 35.8% | 26.5% -> 27.7% |
| | OOS | 14.7% | 10.0% | $100,483 | 0.0% | 53.1% | 0.27 | 31.0% -> 37.8% | 24.8% -> 29.8% |
| 20 / 10, all 3, 60% volatility target per coin | IS | 14.6% | 5.4% | $104,697 | 0.0% | 66.9% | 0.13 | 30.0% -> 38.1% | 26.5% -> 28.1% |
| | OOS | 13.0% | 5.3% | $104,220 | 0.0% | 54.9% | 0.22 | 31.0% -> 37.8% | 24.8% -> 27.1% |
| 20 / 10, Bitcoin only | IS | 16.2% | 6.5% | $103,543 | 0.0% | 66.9% | 0.13 | 30.0% -> 39.6% | 26.5% -> 28.8% |
| | OOS | 2.9% | 1.8% | $101,378 | 0.0% | 51.3% | 0.16 | 31.0% -> 33.0% | 24.8% -> 26.3% |
| chosen, no banking | IS | 16.5% | 5.0% | $105,846 | 0.4% | 68.1% | 0.19 | 30.0% -> 40.4% | 26.5% -> 27.7% |
| | OOS | 16.5% | 8.0% | $104,364 | 0.0% | 58.1% | 0.23 | 31.0% -> 40.7% | 24.8% -> 29.5% |
| chosen, $150K goal | IS | 20.0% | 0.4% | $105,846 | 0.4% | 63.8% | 0.03 | 30.0% -> 43.1% | 26.5% -> 26.9% |
| | OOS | 20.4% | 0.6% | $104,777 | 0.0% | 54.9% | 0.21 | 31.0% -> 43.1% | 24.8% -> 24.8% |

Chosen setting, all windows: tenth percentile $84,378, worst $47,658, best $304,985, about 15 trades a window.
Solana's history starts in April 2020, so it only plays out of sample.

### Crash rebound
Pool: TQQQ, UPRO, SOXL, TECL, TNA, FAS, LABU, YINN, ERX, NUGT, UDOW, AGQ ("+inverse" adds SQQQ, SPXU, SOXS); below the
50-day line; 1.3x the account at most, margin use under 95%.

| Setting (fall / days, take profit, max days, slots) | Span | P150 | P200 | Median | Lose half | Beat M | Corr | M150 -> best150 | M200 -> best200 |
|---|---|---|---|---|---|---|---|---|---|
| **30% / 10, +30%, 20 days, 1 (best in-sample)** | IS | 10.4% | 4.6% | $100,328 | 5.4% | 63.5% | -0.30 | 30.0% -> 39.6% | 26.5% -> 31.2% |
| | OOS | 2.9% | 0.3% | $100,756 | 6.5% | 49.3% | -0.07 | 31.0% -> 33.9% | 24.8% -> 25.1% |
| 25% / 10, +25%, 15 days, 2 | IS | 1.5% | 0.0% | $100,461 | 2.3% | 63.5% | -0.23 | 30.0% -> 31.5% | 26.5% -> 26.5% |
| | OOS | 1.2% | 0.6% | $106,716 | 3.2% | 50.7% | -0.04 | 31.0% -> 32.2% | 24.8% -> 25.4% |
| 40% / 10, +50%, 30 days, 1 | IS | 5.4% | 0.0% | $100,271 | 6.9% | 62.7% | -0.11 | 30.0% -> 35.4% | 26.5% -> 26.5% |
| | OOS | 4.4% | 0.3% | $100,709 | 6.8% | 47.5% | -0.01 | 31.0% -> 34.5% | 24.8% -> 25.1% |
| 25% / 5, +30%, 20 days, 1 | IS | 5.8% | 0.4% | $100,328 | 8.1% | 61.5% | -0.20 | 30.0% -> 35.8% | 26.5% -> 26.9% |
| | OOS | 3.8% | 0.0% | $100,807 | 4.4% | 50.1% | 0.08 | 31.0% -> 33.9% | 24.8% -> 24.8% |
| 40% / 20, +40%, 20 days, 1 | IS | 4.2% | 1.2% | $100,355 | 1.5% | 64.6% | -0.32 | 30.0% -> 34.2% | 26.5% -> 27.7% |
| | OOS | 0.6% | 0.0% | $100,778 | 4.7% | 49.6% | -0.14 | 31.0% -> 31.6% | 24.8% -> 24.8% |
| 30% / 10, no take profit, 30 days, 1 | IS | 3.8% | 0.0% | $99,999 | 13.5% | 59.2% | 0.08 | 30.0% -> 33.8% | 26.5% -> 26.5% |
| | OOS | 5.9% | 2.1% | $100,707 | 8.0% | 48.4% | -0.12 | 31.0% -> 36.9% | 24.8% -> 26.8% |
| 30% / 10, +60%, 40 days, 1 | IS | 10.0% | 2.3% | $100,198 | 4.6% | 63.1% | -0.11 | 30.0% -> 38.5% | 26.5% -> 28.8% |
| | OOS | 5.6% | 2.4% | $100,708 | 9.1% | 47.5% | -0.06 | 31.0% -> 36.6% | 24.8% -> 27.1% |
| +inverse, 30% / 10, +30%, 20 days, 1 | IS | 10.4% | 4.6% | $100,337 | 5.4% | 63.5% | -0.31 | 30.0% -> 39.6% | 26.5% -> 31.2% |
| | OOS | 5.9% | 0.9% | $88,080 | 12.1% | 46.0% | -0.15 | 31.0% -> 35.7% | 24.8% -> 25.7% |
| +inverse, 25% / 10, +30%, 20 days, 1 | IS | 7.3% | 5.0% | $92,385 | 7.3% | 58.5% | -0.22 | 30.0% -> 36.5% | 26.5% -> 31.5% |
| | OOS | 7.1% | 2.1% | $88,193 | 19.8% | 44.8% | -0.18 | 31.0% -> 37.5% | 24.8% -> 26.8% |

Best in-sample setting, all windows: tenth percentile $64,892, worst $4,981 (the window starting Jan 2, 2020 bought
the March 2020 crash too early), wiped out in 1.7% of windows.

### January-start windows (one per year, the closest thing to our real season)
| Year | Moonshot | Crypto breakout | Crash rebound |
|---|---|---|---|
| 2015 | $88,960 | $98,125 | $130,624 |
| 2016 | $222,491 | $96,503 | $34,739 |
| 2017 | $85,943 | $99,610 | $108,966 |
| 2018 | $19,675 | $88,306 | $91,438 |
| 2019 | $69,883 | $96,933 | $141,155 |
| 2020 | $317,119 | $122,650 | $5,823 |
| 2021 | $179,480 | $208,188 | $83,140 |
| 2022 | $122,889 | $95,495 | $44,329 |
| 2023 | $30,596 | $121,092 | $88,237 |
| 2024 | $218,563 | $127,702 | $100,993 |
| 2025 | $42,103 | $88,341 | $54,059 |
| 2026 | $203,441 | $81,364 | $84,029 |

Robustness: split into 13 sets of non-overlapping windows (about 46 each), the crypto breakout adds 6.5 to 15.2
points (median 10.9) to P(best reaches $150K) and 2.2 to 10.9 points (median 4.3) to P(best reaches $200K) in every
set; the rebound adds 2.2 to 10.9 (median 4.3) and 2.1 to 2.2 points.

## Distinct bots
Daily overlap of backtest targets since Nov 2014 (share of money in the same holdings, T-bills ignored):

| Pair | Average | Days above 50% |
|---|---|---|
| Crypto breakout vs Moonshot | 6.5% | 2.1% (days Moonshot's leader is a coin) |
| Crypto breakout vs every other bot | 0% | 0% |
| Crash rebound vs Aggressive | 0.3% | 0.5% |
| Crash rebound vs Moonshot, Steady, others | 0% to 0.1% | 0% |

`python -m arena.overlap scratch-r18` on a scratch copy of Season 1 with both candidates added (today's targets, scratch
store, not committed): "All bots distinct (no pair above 50% overlap)". Both candidates hold only T-bills today.

## What it means
- **Crypto breakout helps.** It almost never loses half (0.2% of windows), its results barely move with Moonshot's
  (correlation 0.1 to 0.2), and it beats Moonshot in about 60% of windows because Moonshot often loses a lot. Paired,
  the chance that our best Moonshot entry reaches $150K rises from about 31% to about 41%, and $200K from about 25% to
  about 32% out of sample (30% after the in-sample pick). The improvement held in every non-overlapping subsample.
  It is still a fairly calm bot: it reaches $200K on its own only about 1 window in 10, in big coin rallies.
- **Crash rebound doesn't.** It is the most negatively correlated (down to -0.3), which sounded ideal, but a capped
  bounce rarely doubles an account in 62 days, crashes often keep crashing (the 2020 window lost 94%), and the
  in-sample winner added almost nothing out of sample (24.8% -> 25.1% at $200K). No setting held up.
- Settings: few knobs, all reported. The chosen crypto setting (20 / 10, all coins) was best in-sample by the key
  measure and stayed near the top out of sample; the strongest-coin-only version is the same idea within noise.
  Banking the $200K goal beats not banking; a $150K goal lifts the $150K odds (43%) but gives up $200K entirely.

## Verdict
- **Crypto breakout: adopt as the recommended second Moonshot Cup entry (owner's decision), goal $200K with banking
  like Moonshot.** Settings `crypto_breakout` in `config/strategies.json`.
- **Crash rebound: reject.** Code and settings stay (`rebound`) for the record, unused.
- Caveats: only three coins and about 12 years of Bitcoin; the backtest trades coins on stock-market days only;
  Solana is out of sample only. Note for the roster: if only one team enters a prediction bot, Crystal Ball also races
  in the Moonshot Cup (a team's best 2 count), so a crypto entry would compete with Crystal Ball for those 2 places.
