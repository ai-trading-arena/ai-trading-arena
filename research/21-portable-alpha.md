# 21 Portable alpha: a replacement for Steady in the Active Alpha Cup? (Dec 29, 2026)

Why: in the rival Championship Cup (arena/cup.py) the Active Alpha Cup (3 points) goes to the highest after-tax value
among each team's (at most 2) Active Alpha bots, and two depth bonuses (1 point each) go to the team with the highest
share of Real-Money + Active Alpha bots beating its S&P 500 after tax, and the highest average after-tax value. Our
Active Alpha bots are Aggressive (swing trades in 3x index funds) and Steady (momentum, top 3 funds, up to 2x; it sat
in T-bills all practice). The question: would a portable alpha bot beat the S&P 500 more often than Steady, and so
serve the cup better?

The new strategy type is `portable_alpha` in `arena/strategies.py`, with settings in `config/strategies.json` under the
id `portable_alpha`. It is in no season file and not in `config/rivals.json`: the owner decides.

## The idea
Portable alpha (PIMCO's StocksPLUS funds from 1986 are the classic case; Kung and Pohlman 2004, "Portable Alpha",
Journal of Portfolio Management): buy the market with a small slice of the money through a leveraged fund or futures,
and put the freed money in something that earns more than cash and does not move with stocks. Return is about the
S&P 500 plus (sleeve return minus the cost of the leverage). Here:
- **Beta leg**: 33% in UPRO (3x the S&P 500 each day) is about 100% S&P 500 exposure, freeing 66% of the account. The
  other version is 50% in SSO (2x). SSO is not in our universe or price history, and Yahoo can't be reached from a
  research session, so SSO was built for this study only (not committed): each day 2/3 of UPRO's return plus 1/3 of
  the T-bill fund's total return, which is the same daily exposure as a 2x fund (2x the S&P minus one T-bill rate of
  financing) with a slightly lower fee. Its opens follow 2x SPY's overnight move; same dollar volume as UPRO.
- **Alpha sleeve** (on the freed money), four candidates:
  - (a) **trend**: time-series momentum (Moskowitz, Ooi and Pedersen 2012, "Time Series Momentum"; Hurst, Ooi and
    Pedersen 2017, "A Century of Evidence on Trend-Following Investing") on the non-stock funds we have: long Treasuries
    (TLT), gold, silver, platinum, palladium and oil. Each is held while its average 3, 6 and 12-month return is
    positive, weighted by inverse volatility and scaled to 15% yearly swings, never above 1x; the rest in T-bills.
    This reuses Steady's old `multi_asset` tsmom engine restricted to non-equity funds.
  - (b) **whale**: Whale Watcher's insider-cluster picks (the `whale` settings, T-bills instead of SPY when there
    are no picks; Lakonishok and Lee 2001, Cohen, Malloy and Pomorski 2012).
  - (c) **T-bills only**: the control, pure leveraged beta.
  - (d) **neutral**: long the top 3 sector funds by momentum (XLE, XLF, XLK, XLV, XLI, XLY, XLU, SMH, XBI, above
    their 150-day line), each paired with the 3x inverse S&P fund SPXU (sleeve risky weight R becomes 3R/4 in
    sectors plus R/4 in SPXU, so its market exposure is near zero). Our bots never short (owner, Dec 24), so the
    hedge is a long position in an inverse fund.
- **Rebalance**: weekly or monthly. The book is set from the last close of each week or month and traded back to
  its targets on the first trading day of the next; in between, only a drift of more than 15 points trades.
- **Risk-off** (one variant per sleeve): on the refresh day, while SPY closes below its 200-day line, the beta leg
  moves to T-bills.
- **More beta** (one sensitivity check, not portable alpha): 50% in UPRO (1.5x the S&P 500) with the trend sleeve.

## Method
- Every 62-trading-day window (Jan 4 to Apr 2 is 62 trading days), a fresh $100,000 account every 5 trading days
  from Oct 31, 2014 (599 windows, all bots on the same start days), Season 1 rules (2.0x gross limit), fees, spreads,
  margin interest, payouts and the FINRA leveraged-fund maintenance rule as in `arena.backtest`, after tax with the
  generic tax setting (no secret). Signals from closes, trades at the next open.
- In-sample: windows starting 2014 to 2019 (260). Out-of-sample: 2020 on (339). The config setting was picked on
  in-sample results, then read out of sample.
- "Beat S&P": after-tax value above the S&P 500 buy-and-hold's after-tax value in the same window. "Edge": median of
  (bot minus S&P 500) in the same window. "Corr SPY": correlation of the windows' returns with the S&P 500's.
  "Worst drop": the worst peak-to-trough drop in any window. Margin calls: forced sales by the broker, all windows.
- Windows overlap, so the effective sample is about 48 independent seasons (27 since 2020): differences of a few
  points are noise. Robustness: 13 sets of non-overlapping windows (about 46 each).
- Names: U33 = 33% UPRO, S50 = 50% synthetic SSO, U50 = 50% UPRO; wk / mo = weekly / monthly; riskoff = 200-day rule;
  "alone" rows are the sleeves run as whole accounts (no beta leg), to see how much each one beats T-bills.

## Results: every variant tried
| Variant | Span | Beat S&P | Median | Edge vs S&P (median) | P(>=$110K) | P(lose 20%) | Worst drop | Corr SPY | Beat Steady | Beat Aggressive | Trades | Margin calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| sp500 | IS | 0.0% | $102,652 | $0 | 1.2% | 0.4% | -33.5% | 1.00 | 53.1% | 37.3% | 1 | 0 |
|  | OOS | 0.0% | $103,688 | $0 | 6.8% | 0.0% | -33.5% | 1.00 | 38.9% | 38.1% | 1 | 0 |
| steady | IS | 46.9% | $101,947 | $-551 | 21.5% | 2.3% | -35.1% | 0.64 | 0.0% | 49.6% | 69 | 0 |
|  | OOS | 61.1% | $104,354 | $2,860 | 31.6% | 4.7% | -39.9% | 0.56 | 0.0% | 47.8% | 57 | 0 |
| aggressive | IS | 62.7% | $104,787 | $1,561 | 23.1% | 1.9% | -38.9% | 0.76 | 50.4% | 0.0% | 24 | 94 |
|  | OOS | 61.9% | $107,191 | $2,799 | 41.3% | 5.0% | -43.1% | 0.82 | 52.2% | 0.0% | 27 | 74 |
| U33-tbills-wk | IS | 13.8% | $102,344 | $-169 | 1.2% | 0.8% | -35.1% | 1.00 | 52.7% | 36.2% | 6 | 0 |
|  | OOS | 20.1% | $103,352 | $-237 | 6.5% | 0.6% | -35.2% | 1.00 | 37.8% | 37.2% | 8 | 0 |
| U33-trend-wk | IS | 44.6% | $101,955 | $-504 | 6.5% | 0.8% | -39.4% | 0.83 | 50.0% | 44.2% | 33 | 0 |
|  | OOS | 46.9% | $103,630 | $-150 | 17.1% | 1.2% | -39.6% | 0.87 | 41.3% | 39.2% | 39 | 0 |
| U33-whale-wk | IS | 39.6% | $102,247 | $-583 | 7.7% | 1.5% | -50.4% | 0.94 | 52.7% | 33.5% | 48 | 0 |
|  | OOS | 41.6% | $103,252 | $-552 | 19.5% | 5.0% | -50.5% | 0.91 | 40.7% | 40.1% | 56 | 0 |
| U33-neutral-wk | IS | 40.4% | $102,152 | $-311 | 1.5% | 0.8% | -37.0% | 0.97 | 51.5% | 34.6% | 51 | 0 |
|  | OOS | 45.4% | $103,856 | $-169 | 10.6% | 1.5% | -37.3% | 0.96 | 39.8% | 34.5% | 45 | 0 |
| S50-tbills-wk | IS | 11.9% | $102,458 | $-166 | 1.2% | 0.8% | -34.8% | 1.00 | 52.7% | 36.2% | 5 | 0 |
|  | OOS | 13.0% | $103,396 | $-220 | 6.8% | 0.3% | -34.9% | 1.00 | 38.1% | 37.2% | 6 | 0 |
| S50-trend-wk | IS | 44.2% | $102,065 | $-431 | 4.6% | 0.8% | -37.4% | 0.90 | 50.8% | 43.5% | 31 | 0 |
|  | OOS | 45.7% | $103,904 | $-200 | 12.7% | 0.6% | -37.8% | 0.92 | 41.6% | 39.8% | 36 | 0 |
| S50-whale-wk | IS | 39.2% | $102,295 | $-421 | 4.6% | 1.5% | -46.7% | 0.96 | 51.9% | 35.8% | 47 | 0 |
|  | OOS | 41.3% | $103,224 | $-457 | 16.5% | 3.8% | -46.8% | 0.93 | 41.6% | 39.5% | 54 | 0 |
| S50-neutral-wk | IS | 37.7% | $102,220 | $-278 | 1.5% | 0.8% | -36.4% | 0.98 | 51.5% | 34.6% | 48 | 0 |
|  | OOS | 44.8% | $103,732 | $-156 | 10.6% | 0.6% | -36.5% | 0.98 | 39.2% | 36.3% | 42 | 0 |
| U33-tbills-mo | IS | 17.7% | $102,372 | $-178 | 1.2% | 0.8% | -32.6% | 1.00 | 53.5% | 36.2% | 4 | 0 |
|  | OOS | 16.8% | $103,391 | $-265 | 6.2% | 0.0% | -32.6% | 1.00 | 38.1% | 37.2% | 5 | 0 |
| U33-trend-mo | IS | 46.2% | $102,402 | $-170 | 6.5% | 0.8% | -37.4% | 0.84 | 50.4% | 45.8% | 14 | 0 |
|  | OOS | 44.8% | $103,597 | $-531 | 17.4% | 0.6% | -38.8% | 0.88 | 41.9% | 41.3% | 19 | 0 |
| U33-whale-mo | IS | 36.9% | $100,856 | $-1,627 | 11.2% | 1.9% | -44.0% | 0.90 | 46.9% | 33.1% | 45 | 0 |
|  | OOS | 45.4% | $102,728 | $-474 | 19.2% | 5.3% | -44.0% | 0.83 | 41.6% | 36.0% | 54 | 0 |
| U33-neutral-mo | IS | 26.2% | $101,576 | $-719 | 1.2% | 0.8% | -31.3% | 0.98 | 48.8% | 35.0% | 22 | 0 |
|  | OOS | 48.7% | $103,545 | $-42 | 12.7% | 1.2% | -31.4% | 0.96 | 41.3% | 36.9% | 20 | 0 |
| U33-tbills-wk-riskoff | IS | 12.3% | $101,560 | $-229 | 0.0% | 0.0% | -11.8% | 0.73 | 51.2% | 31.2% | 5 | 0 |
|  | OOS | 22.7% | $102,539 | $-288 | 1.2% | 0.0% | -11.9% | 0.76 | 38.6% | 36.6% | 7 | 0 |
| U33-trend-wk-riskoff | IS | 41.2% | $100,961 | $-1,290 | 3.8% | 0.0% | -20.5% | 0.60 | 45.4% | 39.2% | 34 | 0 |
|  | OOS | 45.1% | $101,953 | $-410 | 13.6% | 0.0% | -20.7% | 0.67 | 38.9% | 38.3% | 39 | 0 |
| U33-whale-wk-riskoff | IS | 34.2% | $101,462 | $-993 | 5.0% | 1.5% | -32.7% | 0.84 | 49.2% | 32.7% | 49 | 0 |
|  | OOS | 37.2% | $102,695 | $-1,200 | 13.9% | 0.3% | -32.9% | 0.79 | 40.4% | 41.0% | 58 | 0 |
| U33-neutral-wk-riskoff | IS | 35.4% | $101,547 | $-538 | 0.0% | 0.0% | -14.2% | 0.72 | 47.3% | 28.1% | 51 | 0 |
|  | OOS | 42.5% | $102,441 | $-417 | 5.9% | 0.0% | -14.6% | 0.73 | 41.0% | 36.0% | 43 | 0 |
| U50-trend-wk | IS | 54.2% | $103,181 | $575 | 11.5% | 1.5% | -51.3% | 0.95 | 55.4% | 47.3% | 32 | 0 |
|  | OOS | 61.4% | $105,383 | $1,236 | 28.3% | 3.8% | -51.7% | 0.96 | 45.1% | 43.7% | 37 | 0 |
| alone-tbills | IS | 25.4% | $100,144 | $-2,479 | 0.0% | 0.0% | -0.1% | -0.01 | 44.6% | 31.2% | 1 | 0 |
|  | OOS | 26.8% | $100,668 | $-3,064 | 0.0% | 0.0% | -0.1% | 0.06 | 36.3% | 34.2% | 1 | 0 |
| alone-trend | IS | 36.2% | $100,314 | $-2,445 | 2.7% | 0.0% | -19.4% | 0.08 | 46.2% | 37.7% | 30 | 0 |
|  | OOS | 34.8% | $100,948 | $-2,076 | 11.8% | 0.0% | -19.5% | 0.18 | 42.2% | 34.8% | 38 | 0 |
| alone-whale | IS | 41.5% | $100,880 | $-1,020 | 4.6% | 0.8% | -35.7% | 0.71 | 50.8% | 37.7% | 39 | 0 |
|  | OOS | 29.5% | $99,399 | $-3,806 | 11.5% | 3.8% | -35.9% | 0.53 | 34.2% | 36.6% | 51 | 0 |
| alone-sectors | IS | 45.0% | $101,354 | $-298 | 0.0% | 0.0% | -21.7% | 0.71 | 50.0% | 31.5% | 74 | 0 |
|  | OOS | 52.8% | $102,921 | $266 | 14.2% | 1.2% | -23.4% | 0.64 | 44.5% | 35.4% | 64 | 0 |

Every variant stays at or under 0.99x gross (UPRO counts once, at its weight; well under the 2.0x limit), and no
portable alpha window had a margin call (Aggressive's 168 are its own swing trades).

### What each sleeve adds over T-bills (the "alpha")
Difference in median 62-day value from the T-bill account (alone rows above vs alone-tbills): trend +$170 in-sample, +$280 out of
sample; whale +$740, -$1,270; sectors +$1,210, +$2,250 (but sectors move with stocks: correlation 0.64 to 0.71, so
most of that is market exposure, not alpha). The leveraged-beta control (U33-tbills) trails the S&P 500 by about
$200 a window (the 3x fund's 0.9% fee on 33%, its financing and drift) and beats it in only 14% to 20% of windows.
So the sleeve has to earn about $200 more than T-bills in 62 days just to tie. The best one, trend, clears that only
about half the time.

## The cup: Aggressive plus Steady, or Aggressive plus portable alpha?
Share of the pair beating the S&P 500 (the depth share bonus, on our Active Alpha side), median pair average (the
depth average bonus) and best of the pair (the Active Alpha Cup counts our best one).

| X | Span | Share beating S&P | Pair average (median) | Best of pair (median) | Best >= $120K |
|---|---|---|---|---|---|
| steady | IS | 54.8% | $103,615 | $106,286 | 5.4% |
|  | OOS | 61.5% | $105,903 | $109,096 | 16.2% |
| U33-tbills-wk | IS | 38.3% | $103,567 | $105,010 | 0.4% |
|  | OOS | 41.0% | $105,366 | $107,295 | 5.9% |
| U33-trend-wk | IS | 53.7% | $103,136 | $106,083 | 0.4% |
|  | OOS | 54.4% | $105,324 | $108,077 | 6.5% |
| U33-whale-wk | IS | 51.2% | $103,288 | $105,621 | 0.8% |
|  | OOS | 51.8% | $105,546 | $108,493 | 9.1% |
| U33-neutral-wk | IS | 51.5% | $103,339 | $104,901 | 0.4% |
|  | OOS | 53.7% | $105,630 | $107,295 | 5.9% |
| S50-tbills-wk | IS | 37.3% | $103,599 | $105,010 | 0.4% |
|  | OOS | 37.5% | $105,349 | $107,295 | 5.9% |
| S50-trend-wk | IS | 53.5% | $103,187 | $105,658 | 0.4% |
|  | OOS | 53.8% | $105,419 | $107,581 | 6.2% |
| S50-whale-wk | IS | 51.0% | $103,518 | $105,411 | 0.8% |
|  | OOS | 51.6% | $105,598 | $108,080 | 6.8% |
| S50-neutral-wk | IS | 50.2% | $103,436 | $104,901 | 0.4% |
|  | OOS | 53.4% | $105,490 | $107,305 | 5.9% |
| U33-tbills-mo | IS | 40.2% | $103,571 | $105,010 | 0.4% |
|  | OOS | 39.4% | $105,292 | $107,281 | 5.9% |
| U33-trend-mo | IS | 54.4% | $103,246 | $105,942 | 0.4% |
|  | OOS | 53.4% | $105,417 | $108,077 | 6.8% |
| U33-whale-mo | IS | 49.8% | $103,379 | $106,121 | 1.2% |
|  | OOS | 53.7% | $104,740 | $108,517 | 8.3% |
| U33-neutral-mo | IS | 44.4% | $103,181 | $104,901 | 0.4% |
|  | OOS | 55.3% | $105,303 | $107,315 | 5.9% |
| U33-tbills-wk-riskoff | IS | 37.5% | $103,447 | $104,840 | 0.4% |
|  | OOS | 42.3% | $104,704 | $107,295 | 5.9% |
| U33-trend-wk-riskoff | IS | 51.9% | $102,570 | $105,736 | 0.4% |
|  | OOS | 53.5% | $104,757 | $108,015 | 5.9% |
| U33-whale-wk-riskoff | IS | 48.5% | $103,224 | $105,383 | 0.4% |
|  | OOS | 49.6% | $104,758 | $108,199 | 8.0% |
| U33-neutral-wk-riskoff | IS | 49.0% | $103,096 | $104,787 | 0.4% |
|  | OOS | 52.2% | $104,663 | $107,295 | 5.9% |
| U50-trend-wk | IS | 58.5% | $104,038 | $106,431 | 0.8% |
|  | OOS | 61.7% | $106,046 | $108,199 | 8.6% |
| alone-tbills | IS | 44.0% | $102,412 | $104,787 | 0.4% |
|  | OOS | 44.4% | $103,787 | $107,191 | 5.9% |
| alone-trend | IS | 49.4% | $102,002 | $106,083 | 0.4% |
|  | OOS | 48.4% | $103,766 | $108,536 | 5.9% |
| alone-whale | IS | 52.1% | $102,826 | $105,633 | 0.4% |
|  | OOS | 45.7% | $102,989 | $108,493 | 7.1% |
| alone-sectors | IS | 53.8% | $103,419 | $105,010 | 0.4% |
|  | OOS | 57.4% | $105,499 | $107,537 | 5.9% |

### January-start windows (one a year, the closest thing to our real season)
| Start | sp500 | steady | aggressive | U33-trend-mo | U50-trend-wk |
|---|---|---|---|---|---|
| 2015-01-07 | $102,601 | $98,802 | $121,218 | $100,569 | $101,015 |
| 2016-01-05 | $102,258 | $110,056 | $100,137 | $104,221 | $103,279 |
| 2017-01-09 | $103,255 | $113,949 | $107,039 | $103,253 | $103,657 |
| 2018-01-05 | $98,340 | $83,807 | $83,486 | $94,064 | $94,270 |
| 2019-01-04 | $112,449 | $107,562 | $115,901 | $113,908 | $119,633 |
| 2020-01-02 | $80,745 | $81,235 | $76,900 | $76,799 | $65,937 |
| 2021-01-06 | $107,896 | $115,127 | $125,008 | $105,514 | $110,753 |
| 2022-01-03 | $95,711 | $99,191 | $89,824 | $98,880 | $96,315 |
| 2023-01-09 | $104,025 | $109,392 | $113,553 | $105,331 | $106,029 |
| 2024-01-08 | $108,533 | $130,856 | $117,952 | $115,854 | $116,292 |
| 2025-01-06 | $85,677 | $100,897 | $77,355 | $86,354 | $78,523 |
| 2026-01-06 | $96,648 | $93,143 | $99,366 | $98,995 | $97,240 |

Beat the S&P 500 in these 12 Januaries: Steady 8, Aggressive 7, portable alpha (U33-trend-mo) 7, U50-trend-wk 6.

Robustness (13 non-overlapping sets, share of windows beating the S&P 500): U33-trend-mo 38% to 52% (median 46%),
U33-trend-wk 39% to 59% (46%), U50-trend-wk 52% to 65% (57%), Steady 43% to 65% (52%), Aggressive 57% to 70% (61%).
Correlation of window results with Aggressive: U33-trend-mo 0.73, U50-trend-wk 0.78, Steady 0.62.

## Distinct bots
Daily overlap of backtest targets since 2015 (share of money in the same holdings, T-bills ignored), for the config
setting (U33, trend sleeve, monthly):

| Pair | Average | Days above 50% | Highest |
|---|---|---|---|
| Portable alpha vs Steady | 23.4% | 3.1% | 79% |
| Portable alpha vs Cautious | 20.2% | 5.5% | 66% |
| Portable alpha vs Aggressive | 1.5% | 0% | 33% |
| Portable alpha vs Blue Chip | 1.6% | 0% | 25% |
| Portable alpha vs Moonshot, Whale Watcher, HODL My Beer | 0% | 0% | 0% |

The pairs above 50% on some days are Steady (both hold UPRO in strong markets) and Cautious (both hold long
Treasuries and gold when they trend). Today's targets: `python -m arena.overlap scratch-r21` on a scratch copy of
Season 1 with the candidate added (scratch store, not committed): "All bots distinct (no pair above 50% overlap)".
Today it would hold 33% UPRO, 23% oil (USO) and 43% T-bills. If it were ever adopted, a 25% cap on Treasuries and
gold would keep it clear of Cautious.

## What it means
- **Portable alpha doesn't beat the S&P 500 often enough over 62 days.** With 1x market exposure, every version
  beats the S&P 500 in fewer than half of windows (the best: 46% in-sample, 49% out of sample), and its median edge is a few hundred dollars
  below zero. The arithmetic is unkind at this horizon: the leveraged fund costs about $200 a season, and the best
  sleeve (trend in bonds, metals and oil) earns only a few hundred dollars over T-bills in a typical 62 days. Over
  years the idea works; over one quarter the sleeve's edge is small next to its noise.
- **Steady and Aggressive beat the S&P 500 more often** (out of sample about 61% to 62%), mostly because they carry
  more than 1x of the market when it is trending up, and the S&P 500 finished up after tax in three quarters of these windows.
- **Weekly vs monthly, SSO vs UPRO**: within noise of each other. The 200-day risk-off rule cuts the worst drop
  roughly in half (to about -20% with the trend sleeve) but beats the S&P 500 less often, since it sits out
  rebounds.
- **The whale sleeve** adds stock-picking risk on top of the market: worst drop -50%, and it trailed T-bills out of
  sample. **The hedged sector sleeve** is close to the T-bill control once its hedge is paid for.
- **More beta (50% UPRO)** is the only version that beats the S&P 500 as often as Steady (54% in-sample, 61% out of
  sample; Steady 47% and 61%), but it is leverage, not alpha: its worst drop is -52% (Steady -40%), it rarely
  makes a big win (best of the pair at $120K or more: 8.6% out of sample, 16.2% with Steady), and it moves more with
  Aggressive (0.78), which is the wrong way for a second entry.
- For the cup: replacing Steady with portable alpha (U33-trend-mo) lowers the expected share of our Active Alpha pair
  beating the S&P 500 out of sample from 61.5% to 53.4% and the chance our best Active Alpha bot reaches $120K from
  16.2% to 6.8%, for a lower chance of losing 20% (0.6% vs 4.7% out of sample).

## Verdict
**Reject: keep Steady.** No portable alpha version beats Steady on the cup measures out of sample. The config
setting `portable_alpha` (33% UPRO, trend sleeve, monthly; the in-sample pick) stays as a research setting in no
season, with tests, in case the owner wants a calm entry later: it is the steadiest of the lot (P(lose 20%) under 1%,
worst result $75,435) but trails the S&P 500 more often than it beats it.
