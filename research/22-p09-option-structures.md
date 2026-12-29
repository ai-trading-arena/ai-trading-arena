# 22. Convexity Curve (p09): option structures on SMH, QQQ and TLT (Dec 29)

Research for League player p09, "Convexity Curve". Simulation only: pretend money, no real trades. Nicknames and
player ids only.

> **Update Dec 29 (owner decision):** backtests now fill options at the documented half-spread (2% of the model price, at least $0.02 a share, each way). The tables below were run before that switch, at the model price +/- 0.05%; the rerun is in "Rerun with the documented half-spread" at the end.

## Plain summary for the player

- **Over 2014 to 2026, deep-ish in-the-money call spreads on SMH and QQQ had the best balance** of a high typical
  quarter and a limited worst case. A 10% in the money / 20% out of the money call spread, about 120 days out, with
  the whole account in it: typical quarter +43% on SMH and +29% on QQQ, 1 in 10 quarters above +132% (SMH) and
  +101% (QQQ), and about 1 quarter in 7 (SMH) or 9 (QQQ) losing more than half.
- **At-the-money calls have the fattest right tail and the worst middle.** SMH ATM calls: 1 quarter in 20 above
  +305%, but a typical quarter of only +20%, more than half lost in 27% of quarters, and -43% on average when SMH
  ended flat.
- **The engine's backtest is kind to options.** It fills option trades at the model price plus 0.05%, not the 2%
  half-spread `config/arena.json` documents. With the documented spread, typical quarters drop by about 2 to 6
  points (table below). Real quotes may differ from the model in both directions (see caveats).
- **TLT calls lost money in the typical quarter** (ATM, 120 days: -59%), much worse than owning TLT (+0%). The
  model makes TLT calls expensive: a 15% floor on volatility, a 4% interest rate, and no dividends. A 10% in the
  money / at the money TLT call spread was the only TLT structure with a positive typical quarter (+11%), and its
  upside is capped near +38%.
- **Your current recipe** (40% in four calls, 10% TLT, 50% BIL) had a typical quarter of +3.3% after tax (the
  S&P 500: +3.1%), and beat the typical other League entry in 42% of quarters. Changing the SMH and QQQ calls to
  10% ITM / 20% OTM spreads and the TLT call to a 10% ITM / ATM spread moved that to +7.3% and 58% in the same
  backtest. That is information, not advice: the recipe is yours, and changes go through the monthly change window.
- **Leveraged funds are the plain alternative.** SOXL (3x chips) had a typical quarter of +14% and lost more than
  half in 6% of quarters; TQQQ +11% and 1%. They lose less than ATM calls when the fund goes nowhere, and have a lower
  typical quarter than the spreads.

## Question

For an investment analyst: how do long calls and vertical call spreads on SMH and QQQ (and calls on TLT) behave
over every 90-day window in the price history, with the engine's own backtest pricing, against 2x and 3x leveraged
funds, against owning TLT, and against the current League entries? What does each structure cost to trade? And
which option rules does the engine really apply (part d)?

## Method

- **Engine, not a side model.** Every structure is a League recipe run by `arena.backtest.Sim` under the League's
  season rules (`config/seasons/family-league.json`: options paid in cash), with the same broker, fees, model
  prices and expiry settlement as every bot backtest. Script: `scripts/research_p09_structures.py` (about 20 minutes
  on 4 cores; results to `data/cache/p09-results.json`, git-ignored), tables: `scripts/research_p09_tables.py`.
- **Windows:** the engine's 90-day windows (`backtest.window_starts`): a fresh $100,000 account, 63 trading days,
  a new start every 5 trading days, from 2014-10-31 (after the 210-day warm-up) to the last window ending
  2026-12-22: **599 windows**, 260 starting 2014 to 2019 and 339 from 2020 on.
- **Structures:** calls at 20% ITM, 10% ITM and ATM; bull call spreads 10% ITM / 10% OTM, 10% ITM / 20% OTM,
  10% ITM / 30% OTM, ATM / 15% OTM, ATM / 25% OTM (TLT: calls 10% ITM and ATM; spreads 10% ITM / ATM,
  10% ITM / 5% OTM, ATM / 5% OTM, ATM / 10% OTM). Strikes set from the day's opening price and rounded to the
  engine's strike steps; expiry the Friday on or after 120 days (also 90, 150 and 180). Each leg `"roll": "expiry"`.
- **Sizing:** "98%": the whole account in the structure (the broker keeps 2% spare for single options, so 98% for
  both kinds to compare like with like); "40%": the structure is 40% of the account and 60% is in BIL (T-bills),
  the way p09's recipe holds its options. Returns are the account's 90-day return before tax (the window's last
  close, options at the model mid). "Beats" columns use the after-tax value, which is the League's score.
- **Benchmarks:** SMH, QQQ, TLT, SOXL, TQQQ and SPY held (99%, engine, dividends credited). **USD and QLD (2x) are
  in `config/universe.json` but have no price history yet** (`data/history/` has no USD.csv or QLD.csv; the next
  nightly fetch brings it), so the 2x rows are **synthetic**, clearly labeled: 2 x SMH's (or QQQ's) daily return,
  less a 0.95% a year expense ratio and 1 x BIL's daily return as the borrowing cost, reset daily. SOXX is not in
  the universe, so SMH stands in for chips throughout. Check on the method: the same recipe at 3x tracks the real
  funds well (see "Synthetic check").
- **League entries:** each roster recipe (`config/league_roster.json`, p01 to p09) run through the same windows
  and rules (entries holding young stocks keep that weight in cash before the stock existed). "Beats p09 now" is
  against p09's current recipe; "median entry" and "best entry" are per window across all nine.
- **Avg if flat:** the mean return over windows where the underlying ended within +/-3% of its starting open
  (78 SMH windows, 126 QQQ, 237 TLT).

## Results: SMH, 120 days

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +24% | +61% | +98% | +119% | 49% | 31% | 9% | 10% | -6% | 68% | 65% | 46% |
| call 10% ITM | +26% | +86% | +140% | +172% | 51% | 39% | 21% | 17% | -17% | 63% | 61% | 50% |
| call ATM | +20% | +117% | +214% | +305% | 48% | 39% | 29% | 27% | -43% | 55% | 54% | 45% |
| spread 10% ITM / 10% OTM | +49% | +82% | +99% | +106% | 64% | 49% | 9% | 13% | +4% | 72% | 71% | 62% |
| spread 10% ITM / 20% OTM | +43% | +93% | +132% | +140% | 59% | 46% | 24% | 15% | -6% | 70% | 67% | 58% |
| spread 10% ITM / 30% OTM | +36% | +94% | +148% | +165% | 56% | 43% | 24% | 15% | -12% | 68% | 65% | 55% |
| spread ATM / 15% OTM | +48% | +135% | +174% | +189% | 57% | 49% | 35% | 21% | -26% | 65% | 64% | 57% |
| spread ATM / 25% OTM | +32% | +140% | +204% | +242% | 53% | 44% | 33% | 23% | -36% | 61% | 59% | 52% |
| SMH held (engine) | +7% | +16% | +25% | +30% | 10% | 1% | 0% | 0% | +1% | 65% | 57% | 2% |
| SOXL held (engine) | +14% | +42% | +72% | +93% | 40% | 19% | 4% | 6% | -9% | 64% | 60% | 32% |
| synthetic 2x SMH (labeled: built from SMH) | +13% | +31% | +52% | +67% | 31% | 11% | 1% | 1% | -2% | 73% | 65% | 22% |
| synthetic 3x SMH (labeled: built from SMH) | +17% | +44% | +82% | +108% | 40% | 23% | 6% | 5% | -6% | 69% | 63% | 35% |

40% in the structure, 60% BIL:

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +10% | +25% | +40% | +49% | 26% | 5% | 1% | 0% | -2% | 72% | 61% | 14% |
| call 10% ITM | +11% | +35% | +57% | +71% | 35% | 14% | 1% | 0% | -7% | 67% | 59% | 25% |
| call ATM | +8% | +48% | +87% | +124% | 36% | 24% | 8% | 0% | -17% | 55% | 52% | 31% |
| spread 10% ITM / 10% OTM | +20% | +34% | +41% | +44% | 42% | 2% | 0% | 0% | +2% | 74% | 71% | 25% |
| spread 10% ITM / 20% OTM | +18% | +38% | +54% | +58% | 41% | 15% | 0% | 0% | -2% | 74% | 66% | 28% |
| spread 10% ITM / 30% OTM | +15% | +39% | +61% | +68% | 38% | 18% | 0% | 0% | -4% | 73% | 64% | 29% |
| spread ATM / 15% OTM | +20% | +55% | +71% | +78% | 46% | 28% | 0% | 0% | -10% | 68% | 62% | 40% |
| spread ATM / 25% OTM | +13% | +58% | +84% | +99% | 42% | 29% | 5% | 0% | -14% | 63% | 58% | 36% |
| SMH held (engine) | +7% | +16% | +25% | +30% | 10% | 1% | 0% | 0% | +1% | 65% | 57% | 2% |
| SOXL held (engine) | +14% | +42% | +72% | +93% | 40% | 19% | 4% | 6% | -9% | 64% | 60% | 32% |
| synthetic 2x SMH (labeled: built from SMH) | +13% | +31% | +52% | +67% | 31% | 11% | 1% | 1% | -2% | 73% | 65% | 22% |
| synthetic 3x SMH (labeled: built from SMH) | +17% | +44% | +82% | +108% | 40% | 23% | 6% | 5% | -6% | 69% | 63% | 35% |

## Results: QQQ, 120 days

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +18% | +40% | +59% | +73% | 41% | 16% | 1% | 5% | -2% | 67% | 66% | 35% |
| call 10% ITM | +24% | +59% | +90% | +110% | 49% | 31% | 7% | 12% | -10% | 67% | 64% | 45% |
| call ATM | +11% | +76% | +147% | +194% | 43% | 34% | 19% | 24% | -40% | 55% | 53% | 41% |
| spread 10% ITM / 10% OTM | +36% | +68% | +87% | +94% | 59% | 39% | 3% | 9% | +2% | 71% | 72% | 54% |
| spread 10% ITM / 20% OTM | +29% | +69% | +101% | +122% | 53% | 36% | 11% | 11% | -6% | 69% | 67% | 50% |
| spread 10% ITM / 30% OTM | +26% | +64% | +96% | +123% | 51% | 33% | 10% | 11% | -9% | 68% | 65% | 47% |
| spread ATM / 15% OTM | +31% | +109% | +163% | +188% | 52% | 42% | 28% | 21% | -31% | 59% | 59% | 50% |
| spread ATM / 25% OTM | +17% | +91% | +163% | +207% | 46% | 38% | 23% | 23% | -38% | 56% | 56% | 45% |
| QQQ held (engine) | +5% | +10% | +14% | +19% | 1% | 0% | 0% | 0% | +1% | 55% | 46% | 0% |
| TQQQ held (engine) | +11% | +27% | +44% | +60% | 28% | 8% | 1% | 1% | -3% | 66% | 63% | 23% |
| synthetic 2x QQQ (labeled: built from QQQ) | +9% | +19% | +30% | +39% | 16% | 2% | 0% | 0% | -0% | 67% | 63% | 7% |
| synthetic 3x QQQ (labeled: built from QQQ) | +12% | +29% | +46% | +61% | 30% | 9% | 1% | 1% | -2% | 67% | 64% | 24% |

40% in the structure, 60% BIL:

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +8% | +16% | +24% | +30% | 9% | 0% | 0% | 0% | -1% | 65% | 57% | 1% |
| call 10% ITM | +10% | +24% | +37% | +45% | 24% | 3% | 0% | 0% | -4% | 67% | 60% | 16% |
| call ATM | +4% | +32% | +61% | +80% | 30% | 14% | 3% | 0% | -16% | 57% | 48% | 24% |
| spread 10% ITM / 10% OTM | +15% | +28% | +36% | +39% | 31% | 1% | 0% | 0% | +1% | 70% | 71% | 21% |
| spread 10% ITM / 20% OTM | +12% | +28% | +42% | +50% | 29% | 6% | 0% | 0% | -2% | 69% | 64% | 21% |
| spread 10% ITM / 30% OTM | +11% | +27% | +40% | +51% | 27% | 6% | 0% | 0% | -3% | 68% | 62% | 19% |
| spread ATM / 15% OTM | +13% | +45% | +67% | +77% | 39% | 22% | 1% | 0% | -12% | 64% | 57% | 34% |
| spread ATM / 25% OTM | +7% | +38% | +67% | +85% | 35% | 18% | 3% | 0% | -15% | 60% | 52% | 29% |
| QQQ held (engine) | +5% | +10% | +14% | +19% | 1% | 0% | 0% | 0% | +1% | 55% | 46% | 0% |
| TQQQ held (engine) | +11% | +27% | +44% | +60% | 28% | 8% | 1% | 1% | -3% | 66% | 63% | 23% |
| synthetic 2x QQQ (labeled: built from QQQ) | +9% | +19% | +30% | +39% | 16% | 2% | 0% | 0% | -0% | 67% | 63% | 7% |
| synthetic 3x QQQ (labeled: built from QQQ) | +12% | +29% | +46% | +61% | 30% | 9% | 1% | 1% | -2% | 67% | 64% | 24% |

## Results: time to expiry

Median / 90th percentile / chance of losing more than half, 98% of the account in the structure (full tables in
the appendix):

| Structure (98% of the account) | 90 days | 120 days | 150 days | 180 days |
|---|---|---|---|---|
| SMH call 10% ITM | +31% / +152% / 22% | +26% / +140% / 17% | +25% / +130% / 14% | +24% / +120% / 11% |
| SMH call ATM | +9% / +253% / 35% | +20% / +214% / 27% | +21% / +188% / 20% | +22% / +167% / 16% |
| SMH spread 10% ITM / 20% OTM | +46% / +150% / 21% | +43% / +132% / 15% | +39% / +117% / 11% | +36% / +108% / 8% |
| SMH spread ATM / 15% OTM | +54% / +218% / 33% | +48% / +174% / 21% | +45% / +149% / 14% | +39% / +131% / 11% |
| QQQ call 10% ITM | +28% / +97% / 16% | +24% / +90% / 12% | +22% / +83% / 9% | +21% / +77% / 6% |
| QQQ call ATM | +5% / +180% / 35% | +11% / +147% / 24% | +15% / +127% / 18% | +17% / +115% / 14% |
| QQQ spread 10% ITM / 20% OTM | +30% / +110% / 15% | +29% / +101% / 11% | +27% / +93% / 8% | +25% / +86% / 5% |
| QQQ spread ATM / 15% OTM | +22% / +205% / 34% | +31% / +163% / 21% | +31% / +135% / 14% | +29% / +115% / 9% |
| TLT call ATM | -90% / +77% / 67% | -59% / +65% / 56% | -46% / +58% / 46% | -39% / +53% / 41% |
| TLT spread 10% ITM / ATM | +22% / +37% / 16% | +11% / +36% / 14% | +6% / +34% / 12% | +3% / +32% / 10% |

Longer options lower both the typical quarter and the chance of a wipe-out; ATM calls are the exception, whose
typical quarter improves with time because less of their price is time value that decays inside the window.
The 90-day options expire right at the window's end (settled at intrinsic value at the open of the expiry
Friday), so their numbers are close to a hold-to-expiry payoff.

## Results: TLT (part c)

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 10% ITM | -17% | +14% | +46% | +65% | 21% | 9% | 2% | 25% | -12% | 30% | 29% | 20% |
| call ATM | -59% | -9% | +65% | +100% | 18% | 14% | 5% | 56% | -50% | 21% | 22% | 17% |
| spread 10% ITM / ATM | +11% | +30% | +36% | +38% | 32% | 1% | 0% | 14% | +14% | 52% | 55% | 23% |
| spread 10% ITM / 5% OTM | +1% | +31% | +47% | +54% | 29% | 8% | 0% | 17% | +6% | 45% | 46% | 24% |
| spread ATM / 5% OTM | -32% | +29% | +82% | +100% | 26% | 21% | 5% | 40% | -21% | 33% | 32% | 26% |
| spread ATM / 10% OTM | -46% | +13% | +82% | +113% | 23% | 19% | 7% | 47% | -36% | 27% | 27% | 23% |
| TLT held (engine) | +0% | +4% | +7% | +10% | 0% | 0% | 0% | 0% | +1% | 42% | 27% | 2% |

40% in the structure, 60% BIL:

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 10% ITM | -7% | +6% | +19% | +27% | 6% | 1% | 0% | 0% | -5% | 28% | 27% | 8% |
| call ATM | -24% | -3% | +27% | +41% | 10% | 4% | 1% | 0% | -20% | 20% | 21% | 10% |
| spread 10% ITM / ATM | +5% | +12% | +15% | +16% | 0% | 0% | 0% | 0% | +6% | 39% | 40% | 6% |
| spread 10% ITM / 5% OTM | +1% | +13% | +19% | +22% | 2% | 0% | 0% | 0% | +3% | 37% | 36% | 8% |
| spread ATM / 5% OTM | -13% | +12% | +33% | +41% | 18% | 1% | 0% | 0% | -8% | 29% | 29% | 15% |
| spread ATM / 10% OTM | -18% | +5% | +34% | +46% | 15% | 4% | 0% | 0% | -14% | 26% | 26% | 15% |
| TLT held (engine) | +0% | +4% | +7% | +10% | 0% | 0% | 0% | 0% | +1% | 42% | 27% | 2% |

TLT held through these windows returned about 0% in the typical quarter (dividends included). Calls on it lose
to owning it because the model's price is high for a fund that moves about 12% to 15% a year: the volatility
floor (15% x 1.10 = 16.5%) sits above TLT's own volatility in much of 2014 to 2019, the 4% interest rate was above
real short rates until 2022, and the model has no dividend yield (TLT pays about 3% to 4%), which overstates the
forward price. All three make calls dearer than real quotes would have been. Treat the TLT call rows as
pessimistic. The in-the-money spread nets much of this out (it sells an option priced the same way).

## Execution costs (part c)

Per structure, to open about $98,000 of premium, averaged over the 599 windows (120 days). "Engine" is what the
backtest charges: 0.05% of the model price per leg (`slippage_bps`, default for the option class) plus $0.65 +
$0.03 per contract per leg (`config/arena.json`). "Documented" uses the half-spread `config/arena.json` lists but
no fill uses: 2% of the mid, at least $0.02 a share, per leg, with the same fees.

| Structure | Legs | Contracts per leg | Net premium | Engine: half-spread $ | Fees $ | Engine total, % of premium | Documented half-spread $ | Documented total, % of premium |
|---|---|---|---|---|---|---|---|---|
| SMH call 20% ITM | 1 | 70 | $98,049 | $49 | $48 | 0.10% | $1,922 | 2.01% |
| SMH call 10% ITM | 1 | 116 | $98,049 | $49 | $79 | 0.13% | $1,922 | 2.04% |
| SMH call ATM | 1 | 240 | $98,049 | $49 | $163 | 0.22% | $1,922 | 2.12% |
| SMH spread 10% ITM / 10% OTM | 2 | 152 | $97,793 | $94 | $208 | 0.31% | $3,648 | 3.94% |
| SMH spread 10% ITM / 20% OTM | 2 | 129 | $97,824 | $69 | $176 | 0.25% | $2,786 | 3.02% |
| SMH spread 10% ITM / 30% OTM | 2 | 121 | $97,835 | $59 | $165 | 0.23% | $2,454 | 2.67% |
| SMH spread ATM / 15% OTM | 2 | 324 | $97,560 | $109 | $442 | 0.56% | $4,384 | 4.93% |
| SMH spread ATM / 25% OTM | 2 | 266 | $97,639 | $73 | $362 | 0.45% | $3,145 | 3.58% |
| QQQ call 20% ITM | 1 | 22 | $98,049 | $49 | $15 | 0.07% | $1,922 | 1.97% |
| QQQ call 10% ITM | 1 | 38 | $98,049 | $49 | $26 | 0.08% | $1,922 | 1.99% |
| QQQ call ATM | 1 | 88 | $98,049 | $49 | $60 | 0.11% | $1,922 | 2.02% |
| QQQ spread 10% ITM / 10% OTM | 2 | 45 | $97,938 | $72 | $62 | 0.14% | $2,801 | 2.92% |
| QQQ spread 10% ITM / 20% OTM | 2 | 40 | $97,946 | $57 | $55 | 0.11% | $2,254 | 2.36% |
| QQQ spread 10% ITM / 30% OTM | 2 | 39 | $97,947 | $52 | $53 | 0.11% | $2,101 | 2.20% |
| QQQ spread ATM / 15% OTM | 2 | 107 | $97,855 | $78 | $146 | 0.23% | $3,061 | 3.27% |
| QQQ spread ATM / 25% OTM | 2 | 93 | $97,874 | $58 | $127 | 0.19% | $2,382 | 2.56% |
| TLT call 10% ITM | 1 | 72 | $98,049 | $49 | $49 | 0.10% | $1,922 | 2.01% |
| TLT call ATM | 1 | 180 | $98,049 | $49 | $123 | 0.18% | $1,922 | 2.08% |
| TLT spread 10% ITM / ATM | 2 | 122 | $97,834 | $117 | $168 | 0.29% | $4,475 | 4.74% |
| TLT spread 10% ITM / 5% OTM | 2 | 93 | $97,873 | $78 | $128 | 0.21% | $3,028 | 3.22% |
| TLT spread ATM / 5% OTM | 2 | 397 | $97,460 | $172 | $544 | 0.73% | $6,398 | 7.09% |
| TLT spread ATM / 10% OTM | 2 | 246 | $97,665 | $87 | $336 | 0.43% | $3,371 | 3.78% |

Closing early costs about the same again; an option held to expiry is settled at intrinsic value with fees only
(no spread). For a spread the cost is on both legs' full premiums, so as a share of the net debit it is about
double a single call's. Contract counts are fractional (the engine buys exact dollar amounts); split-adjusted
prices make SMH's early contract counts high (SMH traded near $20 to $70 split-adjusted in 2014 to 2017), which
inflates per-contract fees in those years.

How much the documented spread changes the results (98%, 120 days):

| Structure | Median, engine | Median, documented spread | >+50%, engine | >+50%, documented |
|---|---|---|---|---|
| SMH call 20% ITM | +23.8% | +21.5% | 31% | 30% |
| SMH call 10% ITM | +26.2% | +23.8% | 39% | 38% |
| SMH call ATM | +20.0% | +17.7% | 39% | 38% |
| SMH spread 10% ITM / 10% OTM | +49.3% | +44.8% | 49% | 47% |
| SMH spread 10% ITM / 20% OTM | +43.4% | +39.7% | 46% | 45% |
| SMH spread 10% ITM / 30% OTM | +36.4% | +33.0% | 43% | 41% |
| SMH spread ATM / 15% OTM | +48.2% | +42.0% | 49% | 47% |
| SMH spread ATM / 25% OTM | +31.7% | +27.2% | 44% | 43% |
| QQQ call 20% ITM | +17.5% | +15.3% | 16% | 14% |
| QQQ call 10% ITM | +24.1% | +21.7% | 31% | 29% |
| QQQ call ATM | +10.6% | +8.5% | 34% | 33% |
| QQQ spread 10% ITM / 10% OTM | +36.0% | +32.9% | 39% | 37% |
| QQQ spread 10% ITM / 20% OTM | +28.9% | +26.1% | 36% | 34% |
| QQQ spread 10% ITM / 30% OTM | +25.9% | +23.2% | 33% | 31% |
| QQQ spread ATM / 15% OTM | +30.6% | +27.0% | 42% | 41% |
| QQQ spread ATM / 25% OTM | +16.8% | +14.2% | 38% | 36% |
| TLT call 10% ITM | -17.4% | -18.9% | 9% | 8% |
| TLT call ATM | -58.7% | -59.5% | 14% | 12% |
| TLT spread 10% ITM / ATM | +10.7% | +6.2% | 1% | 0% |
| TLT spread 10% ITM / 5% OTM | +1.4% | -1.5% | 8% | 4% |
| TLT spread ATM / 5% OTM | -32.1% | -37.0% | 21% | 18% |
| TLT spread ATM / 10% OTM | -46.2% | -47.8% | 19% | 18% |

## League entries over the same windows

| Entry | Median | 90th | >+25% | Lose >50% |
|---|---|---|---|---|
| p01 | +6% | +15% | 1% | 0% |
| p02 | +10% | +35% | 23% | 0% |
| p03 | +1% | +30% | 13% | 0% |
| p04 | +5% | +27% | 11% | 0% |
| p05 | +8% | +22% | 5% | 0% |
| p06 | -4% | +8% | 3% | 0% |
| p07 | +5% | +16% | 2% | 0% |
| p08 | +3% | +12% | 1% | 0% |
| p09 | +3% | +23% | 9% | 0% |

S&P 500 (SPY held) over the same windows, after tax: median +3.1%, 90th percentile +8.2%. p09's current recipe
beat SPY in 49% of windows; 40% in a 10% ITM / 20% OTM spread (with 60% BIL) beat it in 68% (SMH) and 67% (QQQ).

p09's recipe with a few structure swaps (same windows, after tax; all pass `check_recipe` for Jan 4):

| Variant | Median | 10th | 90th | >+25% | Lose >25% | Beats median other entry | Median, 2020 on | Recipe check |
|---|---|---|---|---|---|---|---|---|
| A current recipe | +3.3% | -20.4% | +23.1% | 9% | 6% | 42% | +4.6% | OK |
| B SMH+QQQ calls to 10% ITM / 20% OTM spreads | +4.2% | -18.9% | +21.8% | 7% | 5% | 44% | +5.7% | OK |
| C TLT ATM call to TLT shares (20% TLT) | +5.3% | -13.7% | +22.1% | 7% | 1% | 52% | +6.7% | OK |
| D B plus TLT call to 10% ITM / ATM spread | +7.3% | -15.0% | +23.6% | 8% | 3% | 58% | +8.3% | OK |

## Synthetic check and periods

- synthetic 3x QQQ vs TQQQ: median +12% vs +11%, correlation 1.00, median gap +0.6%
- synthetic 3x SMH vs SOXL: median +17% vs +14%, correlation 0.97, median gap +2.2%

The synthetic recipe matches TQQQ almost exactly; for chips it runs about 2 points a quarter ahead of SOXL because
SOXL tracks a different chip index than SMH. The synthetic 2x rows should be read the same way.

- SMH call 10% ITM: 2014-2019 starts +27% (n=260), 2020 on +26% (n=339)
- SMH spread 10% ITM / 20% OTM: 2014-2019 starts +37% (n=260), 2020 on +50% (n=339)
- QQQ call 10% ITM: 2014-2019 starts +20% (n=260), 2020 on +27% (n=339)
- QQQ spread 10% ITM / 20% OTM: 2014-2019 starts +24% (n=260), 2020 on +34% (n=339)
- TLT call ATM: 2014-2019 starts -39% (n=260), 2020 on -74% (n=339)

The equity results hold up in both halves; the spreads did better from 2020 on. TLT's 2022 bond crash makes its
later windows worse.

## Part d: the option rules, checked against the code

| Statement | Verdict | Where |
|---|---|---|
| The 60% options cap is gross premium at purchase/roll only | **Mostly right, with two precisions.** It is a check on the recipe's weights, not a trade-time cap: each bought leg's weight (at most 60%) and their sum (at most 60%) are checked by `check_recipe`. The engine then spends `weight x equity` at each purchase or roll and never trims afterwards, so a winner can grow past 60% between rolls. For a spread, the weight is its **maximum loss** (net debit for a bull call spread), not the bought leg's gross premium. | `arena/strategies.py:409` (MAX_OPTIONS), `:506-507` (per leg), `:591-592`, `:608-609` (total); `arena/options.py:265-266` (buy weight x equity on a roll), `:397-406` (held options keep their current value), `:281` and `:380` (spread weight = max loss) |
| Live trading uses real quotes only, a 2-trading-day carry of the last real quote, then intrinsic | **Right.** No model price live. A quote counts only if two-sided with a spread at most 50% of the mid; buys at the ask, sells at the bid; a never-quoted contract can't trade; a held one without a quote keeps its last real mid for up to 2 trading days, then intrinsic, and can't trade until a quote returns. Spreads trade only with both legs quoted. | `arena/options.py:107-134` (real_quote_marks), `:486-487` (MAX_SPREAD, CARRY_DAYS), `:490-502`; `arena/live.py:220-223`; `arena/broker.py:318-320` (fill at the ask or bid); `arena/broker.py:415` (spread needs both prices) |
| Backtests use IV = max(rv20, 0.9 x rv60, 15%) x 1.10 and its half-spread | **Not exactly (two corrections).** (1) The backtest passes no 60-day volatility, so IV = max(rv20, 15%) x 1.10, rv20 being the 20-day log-return standard deviation x sqrt(252) at the previous close (0.5 if missing). Black-Scholes with r = 4% and no dividend yield. (2) The 2% / $0.02 half-spread in `model_quote` and `config/arena.json` is not used by any fill: the backtest trades at the model **mid** x (1 +/- 0.0005), the broker's default `slippage_bps` of 5 for the "option" class (options have no ADV, so no market impact). Marks also use the mid, floored at $0.01. | `arena/options.py:67-69` (implied_vol), `:93-94` (rv60 = None, mid only), `:72-79` (model_quote's bid/ask, unused by fills), `:16` (RATE); `arena/data.py:53-55`; `arena/backtest.py:80-81`, `:102-109`; `arena/broker.py:290-296` (5 bp default at `:293`); `config/arena.json:21-22` |
| No early assignment; cash settle at intrinsic at expiry | **Right.** Each leg (sold leg first) is settled in cash at intrinsic: backtest at the open of the expiry day (or the first day after), live from 9:30 ET on expiry day. Per-contract fees are charged on an in-the-money settlement; a worthless expiry is free. | `arena/options.py:137-157`, `:98`, `:285-287`; `arena/broker.py:587-593` (expire), `:488` (expire_short) |
| Fractional contracts | **Right.** Single options buy `spend / price` shares; spreads `budget / (max loss + fees)`; never rounded to whole contracts. Fees are per contract, prorated. | `arena/broker.py:889`, `:433`, `:325-328` |
| After-tax scoring liquidates open positions at the end | **Right in substance, with one precision.** The score is equity at the marks (options at the mid, live: real mid, last quote or intrinsic) minus the tax as if everything were sold now, all short-term. No exit spread or fees are taken off. | `arena/backtest.py:164-171` (after_tax_value), used by `arena/final.py:102` and `arena/site.py:238` |
| One bet per underlying per kind | **Right, and tier 2 keeps it.** At most one bought leg per (underlying, call/put) and at most one sold leg per (underlying, call/put); a sold leg must pair with that bought leg, same `months` and roll, strikes at least 2% apart. So a spread uses the single call slot on its underlying: no "call plus call spread" on SMH; a call spread plus a put spread (or a put spread plus a call: the risk reversal) on one underlying is allowed. | `arena/strategies.py:600-605`, `:522-555`; `arena/options.py:302-316` (split_legs) |

Also checked: the 60% limit counts a LEAPS on margin at its full weight (the margin only changes how much cash it
needs, `arena/strategies.py:465-475`); `docs/ARCHITECTURE.md` said "backtests price options with the model plus its
spread" and "the model price if Alpaca has none". Both were out of date; this commit corrects them, and the
comment at `arena/live.py:209` ("the model fills any gap") is out of date too (code, left as is).

**Greeks, breakevens and dollar limits.** The engine reports none of these for single options. Tier 2 shows a held
spread's most it can lose and make in dollars (`arena/options.py:384-394` spread_numbers, on the League card at
`arena/site.py:391-397`). The recipe readback (`arena/strategies.py` `_risk_lines` and `describe_recipe`, printed
by `arena/recipe.py`) is words only: strikes as "x% above today's price", the money at risk, "defined risk".
Adding delta, breakeven and max profit/loss to the readback is feasible: `arena/recipe.py:report` already loads the
price panel, so a helper in `arena/options.py` could price each leg's contract at the last close with the
backtest model (`leg_symbol`, `implied_vol` on `panel.vol()`, `bs_price`, `bs_delta`) and return strike, expiry,
premium per contract, contracts for the weight, delta (per leg and net for a spread), breakeven (strike + premium
for a call, strike - premium for a put, long strike + net debit for a bull call spread) and max loss/gain (a bought
call: premium / unlimited; a spread: as spread_numbers). About 60 to 100 lines plus tests, half a day, labeled as a
model estimate at the last close (live fills use real quotes). It is readback text only: no trading change.

## Caveats

- **Model prices, not real quotes.** Every backtest option price is Black-Scholes on recent realized volatility.
  It has no volatility skew: real equity-ETF calls above today's price usually trade at a lower implied volatility
  than at-the-money ones, so the short leg of a real call spread brings in less than the model says, and real
  spreads cost more. It has no dividend yield and a fixed 4% rate. The live tick logs real against model prices:
  Moonshot's out-of-the-money NUGT calls showed real mids about 27% to 38% below the model (research 16; run log
  Dec 2026, median -27% over 97 updates), and p09's one logged update so far +0.1%. One underlying and a week or
  two is not enough to correct the model, and a level error partly cancels anyway (research 16: both the buy and
  the later mark move together).
- **The engine's fill is near the mid.** 0.05% per leg is optimistic; the documented 2% half-spread table shows
  the size of the gap. Real fills on SMH and TLT options several months out can be wider still.
- **Overlapping windows.** 63-day windows started every 5 days overlap by about 92%, so the 599 windows hold
  roughly 50 independent quarters. Percentiles beyond the 90th rest on a handful of episodes (chips in 2016-17,
  2020, 2023-24).
- **History length and regime.** Thirteen years, most of them a strong bull market in chips and the Nasdaq-100
  (SMH's median 90-day move was +7%, QQQ's +4.8%). Every call structure is a leveraged long bet, so these numbers
  lean on that drift. A flat or falling decade would look very different (see the "Avg if flat" column and the
  lose-more-than-half column).
- **Split-adjusted prices** set strikes and contract counts in the early years, which raises per-contract fees
  then and makes the $0.50 and $1 strike steps coarse while SMH was $20 to $40.
- **Synthetic 2x funds** are an approximation (no tracking error, swap spreads or fund-specific costs) until USD
  and QLD history arrives.
- **Before tax** for the structure statistics; the League's score is after tax (the "Beats" columns), and a
  winning quarter is taxed as short-term under the generic tax setting.

## Verdict

Research only: no engine, strategy or rule change. Two notes for the owner, not changed here because they touch the
cost model (owner-only): the backtest's option fills ignore the documented half-spread in `config/arena.json`
(fills at mid +/- 5 bp), and the backtest's IV ignores the 60-day volatility. Possible backlog item: show delta,
breakeven and dollar limits in the recipe readback (half a day). For p09: the spreads and the deeper ITM calls hold
up best in this model; TLT calls are the weakest leg; all of it rests on model prices that are likely cheaper than
real ones for out-of-the-money short legs and possibly dearer than real ones overall.

## Appendix: other expiries

### SMH, 90 days to expiry, 98% of the account in the structure

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +26% | +64% | +102% | +123% | 51% | 32% | 11% | 12% | -5% | 69% | 66% | 48% |
| call 10% ITM | +31% | +96% | +152% | +185% | 53% | 42% | 24% | 22% | -18% | 65% | 63% | 53% |
| call ATM | +9% | +139% | +253% | +368% | 47% | 41% | 33% | 35% | -75% | 52% | 50% | 46% |
| spread 10% ITM / 10% OTM | +67% | +95% | +106% | +113% | 66% | 57% | 18% | 19% | +5% | 73% | 72% | 65% |
| spread 10% ITM / 20% OTM | +46% | +114% | +150% | +156% | 59% | 48% | 28% | 21% | -10% | 69% | 67% | 59% |
| spread 10% ITM / 30% OTM | +39% | +106% | +173% | +193% | 56% | 44% | 26% | 21% | -15% | 67% | 65% | 57% |
| spread ATM / 15% OTM | +54% | +180% | +218% | +244% | 55% | 51% | 42% | 33% | -67% | 60% | 60% | 55% |
| spread ATM / 25% OTM | +28% | +173% | +263% | +323% | 50% | 45% | 36% | 35% | -72% | 56% | 55% | 50% |

### SMH, 150 days to expiry, 98% of the account in the structure

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +21% | +59% | +94% | +115% | 47% | 30% | 8% | 8% | -6% | 69% | 65% | 44% |
| call 10% ITM | +25% | +80% | +130% | +161% | 50% | 37% | 17% | 14% | -14% | 62% | 61% | 48% |
| call ATM | +21% | +104% | +188% | +265% | 48% | 39% | 26% | 20% | -30% | 58% | 57% | 45% |
| spread 10% ITM / 10% OTM | +40% | +72% | +93% | +103% | 60% | 44% | 6% | 10% | +4% | 73% | 71% | 57% |
| spread 10% ITM / 20% OTM | +39% | +80% | +117% | +128% | 57% | 44% | 17% | 11% | -3% | 70% | 69% | 56% |
| spread 10% ITM / 30% OTM | +34% | +83% | +130% | +147% | 55% | 41% | 20% | 12% | -8% | 69% | 66% | 55% |
| spread ATM / 15% OTM | +45% | +105% | +149% | +164% | 57% | 47% | 27% | 14% | -14% | 68% | 65% | 57% |
| spread ATM / 25% OTM | +34% | +114% | +174% | +197% | 55% | 43% | 30% | 17% | -22% | 64% | 62% | 52% |

### SMH, 180 days to expiry, 98% of the account in the structure

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +21% | +57% | +89% | +109% | 46% | 29% | 6% | 6% | -6% | 69% | 65% | 43% |
| call 10% ITM | +24% | +75% | +120% | +151% | 50% | 35% | 15% | 11% | -12% | 64% | 62% | 46% |
| call ATM | +22% | +94% | +167% | +238% | 48% | 39% | 23% | 16% | -23% | 60% | 57% | 46% |
| spread 10% ITM / 10% OTM | +35% | +66% | +88% | +99% | 57% | 38% | 5% | 7% | +4% | 73% | 71% | 54% |
| spread 10% ITM / 20% OTM | +36% | +72% | +108% | +118% | 56% | 40% | 13% | 8% | -2% | 71% | 69% | 54% |
| spread 10% ITM / 30% OTM | +32% | +77% | +118% | +135% | 54% | 38% | 17% | 9% | -6% | 70% | 66% | 52% |
| spread ATM / 15% OTM | +39% | +90% | +131% | +148% | 56% | 44% | 22% | 11% | -9% | 69% | 66% | 56% |
| spread ATM / 25% OTM | +33% | +98% | +151% | +174% | 55% | 42% | 25% | 12% | -15% | 66% | 65% | 53% |

### SMH, 90 days to expiry, 40% in the structure, 60% BIL

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +11% | +26% | +42% | +51% | 27% | 6% | 1% | 0% | -2% | 70% | 62% | 15% |
| call 10% ITM | +13% | +39% | +64% | +77% | 37% | 18% | 2% | 0% | -7% | 66% | 59% | 29% |
| call ATM | +4% | +57% | +104% | +150% | 39% | 29% | 11% | 0% | -30% | 51% | 49% | 33% |
| spread 10% ITM / 10% OTM | +28% | +39% | +44% | +46% | 53% | 2% | 0% | 0% | +2% | 72% | 71% | 33% |
| spread 10% ITM / 20% OTM | +19% | +47% | +62% | +64% | 44% | 24% | 0% | 0% | -4% | 70% | 65% | 36% |
| spread 10% ITM / 30% OTM | +16% | +44% | +71% | +79% | 40% | 21% | 0% | 0% | -6% | 68% | 64% | 32% |
| spread ATM / 15% OTM | +22% | +74% | +89% | +99% | 48% | 39% | 5% | 0% | -27% | 60% | 59% | 45% |
| spread ATM / 25% OTM | +12% | +71% | +108% | +132% | 43% | 33% | 13% | 0% | -29% | 56% | 53% | 38% |

### SMH, 150 days to expiry, 40% in the structure, 60% BIL

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +9% | +24% | +39% | +47% | 25% | 4% | 0% | 0% | -2% | 71% | 61% | 12% |
| call 10% ITM | +10% | +33% | +53% | +66% | 33% | 11% | 1% | 0% | -6% | 71% | 59% | 22% |
| call ATM | +9% | +43% | +77% | +108% | 35% | 21% | 6% | 0% | -12% | 60% | 54% | 30% |
| spread 10% ITM / 10% OTM | +17% | +30% | +39% | +42% | 34% | 2% | 0% | 0% | +2% | 76% | 72% | 19% |
| spread 10% ITM / 20% OTM | +16% | +33% | +48% | +52% | 36% | 8% | 0% | 0% | -1% | 76% | 67% | 22% |
| spread 10% ITM / 30% OTM | +14% | +34% | +53% | +60% | 35% | 14% | 0% | 0% | -3% | 76% | 65% | 23% |
| spread ATM / 15% OTM | +18% | +43% | +61% | +67% | 42% | 20% | 0% | 0% | -6% | 74% | 65% | 34% |
| spread ATM / 25% OTM | +14% | +47% | +71% | +81% | 39% | 23% | 2% | 0% | -9% | 70% | 62% | 34% |

### SMH, 180 days to expiry, 40% in the structure, 60% BIL

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +9% | +23% | +37% | +45% | 24% | 4% | 0% | 0% | -2% | 70% | 62% | 10% |
| call 10% ITM | +10% | +31% | +50% | +62% | 31% | 10% | 1% | 0% | -5% | 72% | 60% | 21% |
| call ATM | +9% | +39% | +68% | +97% | 35% | 19% | 5% | 0% | -9% | 62% | 56% | 28% |
| spread 10% ITM / 10% OTM | +15% | +27% | +36% | +40% | 28% | 2% | 0% | 0% | +2% | 75% | 72% | 15% |
| spread 10% ITM / 20% OTM | +15% | +30% | +44% | +49% | 32% | 4% | 0% | 0% | -0% | 77% | 69% | 19% |
| spread 10% ITM / 30% OTM | +13% | +31% | +49% | +55% | 32% | 9% | 0% | 0% | -2% | 77% | 67% | 20% |
| spread ATM / 15% OTM | +16% | +37% | +54% | +60% | 40% | 15% | 0% | 0% | -3% | 76% | 67% | 26% |
| spread ATM / 25% OTM | +14% | +40% | +62% | +72% | 38% | 19% | 0% | 0% | -6% | 74% | 66% | 30% |

### QQQ, 90 days to expiry, 98% of the account in the structure

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +18% | +41% | +61% | +77% | 42% | 17% | 2% | 7% | -2% | 67% | 67% | 37% |
| call 10% ITM | +28% | +66% | +97% | +120% | 52% | 34% | 9% | 16% | -10% | 67% | 65% | 49% |
| call ATM | +5% | +94% | +180% | +232% | 44% | 37% | 24% | 35% | -69% | 51% | 50% | 42% |
| spread 10% ITM / 10% OTM | +42% | +82% | +97% | +105% | 60% | 46% | 8% | 14% | +1% | 72% | 72% | 57% |
| spread 10% ITM / 20% OTM | +30% | +73% | +110% | +143% | 53% | 37% | 13% | 15% | -7% | 68% | 67% | 51% |
| spread 10% ITM / 30% OTM | +28% | +68% | +105% | +132% | 52% | 35% | 11% | 16% | -9% | 68% | 65% | 50% |
| spread ATM / 15% OTM | +22% | +138% | +205% | +245% | 49% | 43% | 33% | 34% | -65% | 55% | 54% | 48% |
| spread ATM / 25% OTM | +11% | +108% | +196% | +244% | 45% | 39% | 27% | 35% | -68% | 52% | 51% | 44% |

### QQQ, 150 days to expiry, 98% of the account in the structure

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +17% | +38% | +57% | +70% | 40% | 14% | 1% | 4% | -3% | 68% | 65% | 34% |
| call 10% ITM | +22% | +54% | +83% | +102% | 47% | 28% | 6% | 9% | -9% | 67% | 64% | 42% |
| call ATM | +15% | +70% | +127% | +162% | 44% | 33% | 16% | 18% | -28% | 58% | 57% | 43% |
| spread 10% ITM / 10% OTM | +31% | +60% | +80% | +90% | 55% | 34% | 3% | 7% | +2% | 71% | 72% | 50% |
| spread 10% ITM / 20% OTM | +27% | +65% | +93% | +108% | 52% | 33% | 8% | 8% | -4% | 70% | 67% | 49% |
| spread 10% ITM / 30% OTM | +24% | +60% | +90% | +116% | 49% | 32% | 8% | 8% | -7% | 69% | 65% | 46% |
| spread ATM / 15% OTM | +31% | +89% | +135% | +161% | 53% | 41% | 22% | 14% | -18% | 65% | 63% | 51% |
| spread ATM / 25% OTM | +21% | +82% | +140% | +174% | 48% | 37% | 20% | 17% | -25% | 60% | 60% | 46% |

### QQQ, 180 days to expiry, 98% of the account in the structure

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +16% | +37% | +55% | +68% | 39% | 13% | 1% | 3% | -3% | 69% | 66% | 32% |
| call 10% ITM | +21% | +50% | +77% | +97% | 45% | 25% | 5% | 6% | -8% | 67% | 65% | 40% |
| call ATM | +17% | +65% | +115% | +150% | 45% | 32% | 13% | 14% | -21% | 60% | 58% | 42% |
| spread 10% ITM / 10% OTM | +27% | +55% | +75% | +85% | 52% | 29% | 2% | 5% | +2% | 70% | 72% | 47% |
| spread 10% ITM / 20% OTM | +25% | +59% | +86% | +99% | 50% | 31% | 5% | 5% | -3% | 70% | 68% | 47% |
| spread 10% ITM / 30% OTM | +23% | +57% | +85% | +106% | 48% | 30% | 7% | 6% | -6% | 69% | 66% | 44% |
| spread ATM / 15% OTM | +29% | +78% | +115% | +140% | 52% | 38% | 16% | 9% | -12% | 68% | 64% | 50% |
| spread ATM / 25% OTM | +23% | +74% | +123% | +154% | 48% | 36% | 16% | 11% | -17% | 63% | 62% | 48% |

### QQQ, 90 days to expiry, 40% in the structure, 60% BIL

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +8% | +17% | +25% | +31% | 10% | 0% | 0% | 0% | -1% | 64% | 58% | 1% |
| call 10% ITM | +12% | +27% | +40% | +50% | 28% | 5% | 0% | 0% | -4% | 66% | 60% | 20% |
| call ATM | +2% | +39% | +74% | +96% | 34% | 19% | 5% | 0% | -28% | 51% | 47% | 29% |
| spread 10% ITM / 10% OTM | +17% | +34% | +40% | +43% | 40% | 1% | 0% | 0% | +1% | 68% | 71% | 27% |
| spread 10% ITM / 20% OTM | +13% | +30% | +45% | +59% | 31% | 8% | 0% | 0% | -3% | 67% | 63% | 25% |
| spread 10% ITM / 30% OTM | +12% | +28% | +43% | +54% | 29% | 7% | 0% | 0% | -3% | 66% | 62% | 21% |
| spread ATM / 15% OTM | +9% | +57% | +84% | +98% | 41% | 29% | 5% | 0% | -26% | 55% | 52% | 37% |
| spread ATM / 25% OTM | +5% | +45% | +80% | +100% | 36% | 22% | 5% | 0% | -28% | 52% | 49% | 31% |

### QQQ, 150 days to expiry, 40% in the structure, 60% BIL

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +7% | +16% | +24% | +29% | 8% | 0% | 0% | 0% | -1% | 65% | 56% | 1% |
| call 10% ITM | +9% | +22% | +34% | +43% | 21% | 3% | 0% | 0% | -3% | 68% | 60% | 12% |
| call ATM | +6% | +29% | +53% | +67% | 28% | 11% | 2% | 0% | -11% | 62% | 51% | 22% |
| spread 10% ITM / 10% OTM | +13% | +25% | +33% | +37% | 25% | 1% | 0% | 0% | +1% | 70% | 71% | 17% |
| spread 10% ITM / 20% OTM | +11% | +27% | +38% | +45% | 27% | 3% | 0% | 0% | -2% | 69% | 65% | 17% |
| spread 10% ITM / 30% OTM | +10% | +25% | +37% | +47% | 25% | 4% | 0% | 0% | -3% | 69% | 62% | 16% |
| spread ATM / 15% OTM | +13% | +37% | +55% | +66% | 36% | 14% | 0% | 0% | -7% | 70% | 62% | 29% |
| spread ATM / 25% OTM | +9% | +34% | +58% | +71% | 34% | 14% | 1% | 0% | -10% | 66% | 58% | 27% |

### QQQ, 180 days to expiry, 40% in the structure, 60% BIL

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 20% ITM | +7% | +16% | +23% | +28% | 7% | 0% | 0% | 0% | -1% | 64% | 57% | 1% |
| call 10% ITM | +9% | +21% | +32% | +40% | 19% | 3% | 0% | 0% | -3% | 68% | 60% | 10% |
| call ATM | +7% | +27% | +47% | +62% | 27% | 9% | 1% | 0% | -8% | 64% | 53% | 22% |
| spread 10% ITM / 10% OTM | +11% | +23% | +31% | +35% | 21% | 1% | 0% | 0% | +1% | 69% | 70% | 13% |
| spread 10% ITM / 20% OTM | +11% | +24% | +35% | +41% | 24% | 2% | 0% | 0% | -1% | 69% | 67% | 14% |
| spread 10% ITM / 30% OTM | +10% | +24% | +35% | +44% | 23% | 3% | 0% | 0% | -2% | 70% | 64% | 12% |
| spread ATM / 15% OTM | +12% | +32% | +47% | +58% | 33% | 9% | 0% | 0% | -5% | 72% | 64% | 25% |
| spread ATM / 25% OTM | +10% | +31% | +51% | +63% | 32% | 11% | 0% | 0% | -7% | 69% | 62% | 24% |

### TLT, 90 days to expiry, 98% of the account in the structure

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 10% ITM | -17% | +16% | +50% | +70% | 22% | 10% | 3% | 27% | -12% | 31% | 30% | 20% |
| call ATM | -90% | -20% | +77% | +121% | 18% | 14% | 7% | 67% | -75% | 20% | 22% | 18% |
| spread 10% ITM / ATM | +22% | +34% | +37% | +44% | 48% | 2% | 0% | 16% | +25% | 58% | 61% | 33% |
| spread 10% ITM / 5% OTM | +0% | +39% | +57% | +59% | 34% | 20% | 0% | 21% | +7% | 47% | 46% | 29% |
| spread ATM / 5% OTM | -82% | +46% | +131% | +136% | 28% | 25% | 20% | 59% | -55% | 30% | 30% | 27% |
| spread ATM / 10% OTM | -88% | -2% | +111% | +166% | 22% | 19% | 12% | 64% | -70% | 24% | 24% | 23% |

### TLT, 150 days to expiry, 98% of the account in the structure

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 10% ITM | -17% | +12% | +44% | +61% | 19% | 8% | 2% | 22% | -12% | 29% | 28% | 19% |
| call ATM | -46% | -2% | +58% | +90% | 18% | 12% | 5% | 46% | -38% | 22% | 23% | 17% |
| spread 10% ITM / ATM | +6% | +24% | +34% | +38% | 24% | 1% | 0% | 12% | +9% | 47% | 50% | 18% |
| spread 10% ITM / 5% OTM | -0% | +25% | +41% | +48% | 25% | 5% | 0% | 14% | +4% | 42% | 42% | 20% |
| spread ATM / 5% OTM | -20% | +24% | +62% | +79% | 25% | 17% | 2% | 30% | -12% | 34% | 32% | 24% |
| spread ATM / 10% OTM | -30% | +16% | +66% | +89% | 23% | 16% | 3% | 38% | -22% | 28% | 29% | 22% |

### TLT, 180 days to expiry, 98% of the account in the structure

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 10% ITM | -16% | +11% | +42% | +56% | 19% | 7% | 2% | 19% | -12% | 29% | 28% | 18% |
| call ATM | -39% | +2% | +53% | +82% | 18% | 10% | 4% | 41% | -32% | 23% | 24% | 17% |
| spread 10% ITM / ATM | +3% | +21% | +32% | +37% | 20% | 1% | 0% | 10% | +7% | 43% | 46% | 16% |
| spread 10% ITM / 5% OTM | -1% | +21% | +36% | +44% | 23% | 3% | 0% | 12% | +3% | 40% | 40% | 19% |
| spread ATM / 5% OTM | -15% | +21% | +51% | +67% | 23% | 11% | 0% | 25% | -9% | 33% | 32% | 21% |
| spread ATM / 10% OTM | -22% | +17% | +56% | +74% | 22% | 13% | 2% | 29% | -16% | 30% | 29% | 21% |

### TLT, 90 days to expiry, 40% in the structure, 60% BIL

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 10% ITM | -7% | +7% | +20% | +29% | 7% | 1% | 0% | 0% | -4% | 28% | 27% | 9% |
| call ATM | -36% | -8% | +33% | +50% | 13% | 5% | 2% | 0% | -30% | 19% | 21% | 12% |
| spread 10% ITM / ATM | +10% | +14% | +15% | +18% | 1% | 0% | 0% | 0% | +10% | 43% | 48% | 9% |
| spread 10% ITM / 5% OTM | +0% | +16% | +23% | +24% | 4% | 0% | 0% | 0% | +3% | 37% | 38% | 11% |
| spread ATM / 5% OTM | -33% | +19% | +54% | +56% | 24% | 15% | 0% | 0% | -22% | 28% | 29% | 22% |
| spread ATM / 10% OTM | -36% | -1% | +47% | +69% | 18% | 10% | 0% | 0% | -28% | 23% | 24% | 17% |

### TLT, 150 days to expiry, 40% in the structure, 60% BIL

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 10% ITM | -6% | +5% | +18% | +25% | 5% | 1% | 0% | 0% | -5% | 29% | 26% | 7% |
| call ATM | -18% | -0% | +24% | +37% | 9% | 4% | 1% | 0% | -15% | 22% | 22% | 9% |
| spread 10% ITM / ATM | +3% | +10% | +14% | +16% | 1% | 0% | 0% | 0% | +4% | 38% | 35% | 5% |
| spread 10% ITM / 5% OTM | +0% | +10% | +17% | +20% | 1% | 0% | 0% | 0% | +2% | 37% | 34% | 6% |
| spread ATM / 5% OTM | -8% | +10% | +25% | +32% | 11% | 0% | 0% | 0% | -5% | 29% | 29% | 11% |
| spread ATM / 10% OTM | -12% | +7% | +27% | +36% | 13% | 2% | 0% | 0% | -9% | 27% | 27% | 11% |

### TLT, 180 days to expiry, 40% in the structure, 60% BIL

| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) | Beats p09 now | Beats median entry | Beats best entry |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| call 10% ITM | -6% | +5% | +17% | +23% | 4% | 1% | 0% | 0% | -5% | 29% | 26% | 7% |
| call ATM | -15% | +1% | +22% | +34% | 9% | 3% | 1% | 0% | -13% | 24% | 22% | 9% |
| spread 10% ITM / ATM | +2% | +9% | +13% | +15% | 1% | 0% | 0% | 0% | +3% | 38% | 33% | 4% |
| spread 10% ITM / 5% OTM | -0% | +9% | +15% | +18% | 1% | 0% | 0% | 0% | +2% | 36% | 33% | 4% |
| spread ATM / 5% OTM | -6% | +9% | +21% | +27% | 7% | 0% | 0% | 0% | -3% | 31% | 30% | 9% |
| spread ATM / 10% OTM | -9% | +7% | +23% | +30% | 9% | 1% | 0% | 0% | -6% | 27% | 27% | 9% |
