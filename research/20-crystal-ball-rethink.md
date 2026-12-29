# 20 Crystal Ball rethink: price band, stake size, total exposure and banking (Dec 29, 2026)

**Update (Dec 29, owner decision):** the goal is now $200,000 and Crystal Ball stops betting once it reaches it (`stop_at_goal`). Same setup as below: P(>$100K) 43% / 92% (unchanged), median $75K / $206K, P(lose half) 37% / 6%, P(reach $200K) 16% / 85% (13% / 82% when stakes aimed at $500K). Stakes aimed at $500K with the same stop scored about the same (15% / 86%); stakes aim at the goal so the bot bets no bigger than it needs to.

Why: after the Dec 26 to 28 practice weekend (research 19) we asked whether Crystal Ball should bet differently:
favorites instead of coin flips, fixed small stakes instead of bold play, a cap on the money riding at once, or
stopping once it is ahead. Season 1 also has a Prediction Cup, won by finishing above $100,000 against a rival that
doesn't bet, so P(finish above $100,000) matters as much as the $500,000 goal.

Simulation only. Nothing here changes the live bot: the goal ($500,000) and `config/prediction_markets.json` are
untouched, and every knob used is off by default.

## Data

The `kalshi-data` release asset `kalshi_daily.csv.gz`, refreshed Dec 29 at 15:29 UTC (kalshi.yml run 52510958874),
downloaded fresh: 161,528 market-days, 30,665 settled markets in 898 series, Aug 15 to Dec 29, 2026 (109 dates).
Every priority series the live bot bets on is there now:

| Series | Markets | Rows | First | Last |
|---|---|---|---|---|
| KXNFLSPREAD | 653 | 4,571 | Nov 30 | Dec 28 |
| KXNFLGAME | 206 | 2,400 | Nov 4 | Dec 28 |
| KXNFLTOTAL | 546 | 3,822 | Nov 20 | Dec 28 |
| KXNCAAFGAME | 614 | 7,818 | Oct 28 | Dec 28 |
| KXNCAAFSPREAD | 664 | 4,907 | Nov 23 | Dec 28 |
| KXNCAAFTOTAL | 518 | 3,306 | Nov 22 | Dec 28 |
| KXNBAGAME | 652 | 3,027 | Nov 6 | Dec 29 |
| KXNBASPREAD | 304 | 763 | Dec 21 | Dec 29 |
| KXNBATOTAL | 271 | 654 | Dec 21 | Dec 29 |
| KXNCAAMBGAME | 761 | 3,102 | Dec 2 | Dec 29 |
| KXNCAAWBGAME | 383 | 1,541 | Dec 2 | Dec 28 |
| KXNHLGAME | 482 | 3,174 | Nov 4 | Dec 29 |
| KXEPLGAME | 205 | 2,854 | Nov 8 | Dec 27 |
| KXITFMATCH | 353 | 416 | Dec 8 | Dec 29 |
| KXBTCD | 67 | 67 | Dec 21 | Dec 29 |

Before Oct 12 the file has a handful of rows a week; sports markets only become plentiful in November. So the
history that looks like what the bot trades is **8 weeks, Nov 2 to Dec 27**. An in-sample period before 2026-06-01
does not exist, and a 91-day season does not fit even once.

## Method

- Season 1 rules throughout: $100,000 start, Kalshi taker fee (7%, `config/arena.json` fees) and 1 cent slippage per
  contract, the kid-friendly filter, one bet per game, at most 25% of the account on one game, at most 10% of a
  market's daily volume, the generic tax setting. Same `predict.decide` code as live.
- In-sample: the 4 weeks Nov 2 to 29. Out-of-sample: the 4 weeks Nov 30 to Dec 27 (it includes the practice weekend).
- **Season bootstrap** (new, `--seasons`): 300 synthetic 91-day seasons per half, each built from 13 whole weeks
  drawn at random from that half. Each copy of a week gets new market names and moved dates, so it plays like new
  games. All settings see the same 300 draws. This is the only way to get season-length odds from 8 weeks, and it
  reuses each real week about 75 times, so treat the odds as rough.
- Rolling 28-day windows every 3 days (10 windows, all starting in the in-sample half) as a second, unsampled view.
- Grid (162 settings plus today's): price band (coin flips 0.35 to 0.65, cheaper side; favorites 0.65 to 0.85 and
  0.75 to 0.92, buying the side in the band) x sizing (bold play aimed at $500K, $150K or $125K; fixed 2%, 3.5%, 5% of
  the account per bet) x total open exposure cap (none, 50%, 35%) x banking (off; stop new bets above $110K or $125K
  after tax). Bold play already banks at its own goal; "bank" here is the extra stop.

Run: `python scripts/crystal_experiments.py --data <file> --start 2026-11-02 --split 2026-11-30 --window-days 28
--step 3 --seasons 300` (about 2 hours on 4 cores). Every row is in `out/crystal_experiments/results.csv`.

## First check: is there an edge anywhere?

Each market bought once, flat, on the first day it qualifies, after fee and slippage (sports and everything else
that passes the filters, Nov 2 to Dec 27):

| Price of the side bought | In-sample markets | Return per $1 | Out-of-sample markets | Return per $1 |
|---|---|---|---|---|
| 0.35 to 0.50 (today's cheaper side) | 671 | -10.3% | 1,101 | -6.3% |
| 0.50 to 0.65 | 675 | -3.0% | 1,118 | -6.1% |
| 0.65 to 0.75 | 376 | -4.5% | 405 | +2.8% |
| 0.75 to 0.85 | 358 | -6.5% | 339 | -2.3% |
| 0.85 to 0.92 | 301 | -4.8% | 210 | -0.1% |

No band wins in both halves. Costs take 2 to 6 cents per dollar and the prices are about fair, so every rule here
is a game that loses a little on average. What a rule can change is the shape of the outcome: how often the season
ends above $100,000 and how often it ends below $50,000.

## Results: bootstrapped 91-day seasons

P(>$100K) wins the Prediction Cup against a rival that doesn't bet. "Lose half" is finishing at or below $50,000.
Stakes are the money put on each bet, fee included.

The key rows (coin-flip band unless marked):

| Setting | P(>$100K) in / out | P(>$110K) in / out | Median in / out | P(lose half) in / out | P($500K goal) in / out | Bets/day in / out | Avg stake in / out | Median stake in / out |
|---|---|---|---|---|---|---|---|---|
| **Today** (bold $500K, no cap, no extra bank) | 43% / 92% | 41% / 92% | $75,452 / $363,587 | 37% / 6% | 0% / 12% | 3.1 / 3.2 | $2,503 / $4,207 | $1,011 / $1,447 |
| Bold $500K, cap 50% | 53% / 79% | 48% / 79% | $105,151 / $336,004 | 13% / 18% | 0% / 12% | 3.1 / 3.0 | $2,455 / $4,011 | $973 / $1,415 |
| Bold $500K, cap 35% | 71% / 69% | 62% / 68% | $124,566 / $292,146 | 7% / 28% | 0% / 11% | 3.0 / 2.8 | $2,378 / $3,814 | $925 / $1,400 |
| Bold $500K, bank $110K | 70% / 95% | 70% / 95% | $119,797 / $126,353 | 25% / 5% | 0% / 0% | 1.2 / 0.6 | $2,289 / $3,365 | $973 / $1,242 |
| Bold $500K, cap 50%, bank $110K | 78% / 89% | 76% / 88% | $119,797 / $125,133 | 8% / 11% | 0% / 0% | 1.1 / 0.5 | $2,218 / $2,826 | $887 / $1,222 |
| Bold $500K, cap 35%, bank $110K | 91% / 82% | 90% / 82% | $120,331 / $125,529 | 3% / 17% | 0% / 0% | 0.7 / 0.6 | $2,136 / $2,781 | $800 / $1,285 |
| Bold $500K, cap 35%, bank $125K | 80% / 79% | 78% / 79% | $132,791 / $128,231 | 6% / 19% | 0% / 0% | 1.4 / 0.7 | $2,186 / $2,806 | $800 / $1,300 |
| Bold $150K, no cap | 50% / 93% | 49% / 92% | $101,395 / $189,890 | 36% / 6% | 0% / 8% | 2.7 / 2.5 | $2,220 / $3,863 | $883 / $1,369 |
| Bold $125K, no cap | 61% / 95% | 60% / 95% | $124,333 / $127,306 | 30% / 5% | 0% / 6% | 2.5 / 2.1 | $2,043 / $3,648 | $800 / $1,304 |
| Bold $125K, cap 35% | 79% / 79% | 75% / 79% | $125,431 / $125,008 | 6% / 19% | 0% / 5% | 2.4 / 1.8 | $1,817 / $3,241 | $692 / $1,242 |
| Fixed 2%, no cap | 3% / 67% | 1% / 51% | $65,064 / $111,414 | 12% / 0% | 0% / 0% | 3.2 / 3.3 | $1,088 / $1,466 | $1,084 / $1,447 |
| Fixed 3.5%, no cap | 17% / 65% | 11% / 58% | $65,010 / $119,558 | 28% / 3% | 0% / 0% | 3.2 / 3.3 | $1,533 / $2,050 | $1,250 / $1,471 |
| Fixed 5%, no cap | 31% / 76% | 23% / 72% | $74,427 / $156,532 | 28% / 5% | 0% / 0% | 3.2 / 3.3 | $1,836 / $2,550 | $1,257 / $1,471 |
| Fixed 5%, cap 35%, bank $110K | 68% / 87% | 66% / 86% | $113,602 / $115,365 | 8% / 3% | 0% / 0% | 1.6 / 1.0 | $1,635 / $1,998 | $973 / $1,304 |
| Favorites 0.65-0.85, bold $500K | 1% / 2% | 1% / 1% | $12,829 / $30,674 | 91% / 84% | 0% / 0% | 2.6 / 3.6 | $3,488 / $2,836 | |
| Favorites 0.65-0.85, fixed 2% | 4% / 7% | 1% / 0% | $72,543 / $84,375 | 0% / 0% | 0% / 0% | 3.5 / 3.7 | $1,518 / $1,391 | |
| Favorites 0.65-0.85, best row (bold, bank $110K) | 35% / 27% | 35% / 27% | $20,043 / $33,382 | 63% / 68% | 0% / 0% | 1.8 / 2.8 | $3,322 / $2,775 | |
| Favorites 0.75-0.92, bold $500K | 0% / 0% | 0% / 0% | $12,606 / $27,696 | 100% / 89% | 0% / 0% | 3.1 / 3.6 | $3,403 / $2,529 | |
| Favorites 0.75-0.92, fixed 2% | 0% / 1% | 0% / 0% | $73,393 / $75,240 | 0% / 1% | 0% / 0% | 3.7 / 3.9 | $1,444 / $1,207 | |

Rolling 28-day windows (10, Nov 2 to Dec 27, real order, no resampling): today's setting finished above $100,000
in 4 of 10 (median $92,044); cap 50% with a $110K bank in 7 of 10; fixed 5%, cap 35%, bank $110K in 8 of 10; every
favorites setting in at most 5 of 10.

Full grid: 163 rows, in `out/crystal_experiments/results.csv` from the command above. Patterns across all of it:

- **Favorites lose, every way they were tried.** No favorites setting reaches 40% for P(>$100K) in either half.
  Bold play on favorites needs huge stakes to aim at the goal and loses half the account in 31% to 100% of seasons;
  fixed stakes on favorites bleed slowly to medians of $51K to $89K. Reject.
- **Fixed stakes lose to bold play** for both the Cup and the goal (they never reach $500,000, and without a bank P(>$100K)
  is 3% to 41% in-sample). In this history the 10%-of-volume cap, not the 2% to 5%, sets most stakes: the median stake
  barely moves between 2% and 5% ($1.1K to $1.3K). Reject.
- **The exposure cap trades halves against each other.** In-sample (a bad month for the bot) a 35% or 50% cap
  lifts P(>$100K) from 43% to 53% to 71% and cuts P(lose half) from 37% to 13% or 7%. Out-of-sample (a good month)
  it costs: 92% to 79% or 69%, and P(lose half) rises from 6% to 18% or 28%, because a capped bot that falls behind
  keeps betting longer. The goal odds barely change (12%, 12%, 11%). Not a robust improvement either way.
- **Banking at $110K is the only change that is good in both halves** (with any bold goal): 70% to 91% for
  P(>$100K) in-sample and 82% to 95% out-of-sample. It works by stopping as soon as it is ahead, so it can never
  reach $500,000 (P(goal) 0%), and the typical finish is about $120,000.
- The bold-play goal is a strong lever too: aiming at $125K instead of $500K lifts in-sample P(>$100K) from 43% to
  61% with the same out-of-sample odds, but also ends the $500K chase (P(goal) 6% out-of-sample instead of 12%).

## Backtest stakes vs live

| | Median stake | Average stake |
|---|---|---|
| Live practice, Dec 21 to 28 (research 19) | $4,853 | |
| Today's setting, bootstrap in-sample / out-of-sample | $1,011 / $1,447 | $2,503 / $4,207 |
| Today's setting, rolling 28-day windows | $1,090 | |

The new history closes much of the gap (research 19's first backtest had a $245 median), but the typical backtest
bet is still a quarter to a third of a live one, because live decides during the day on a rolling 24-hour volume
that peaks near game time while the backtest uses each day's closing candle. The average is closer, since the big
bets on busy games do show up. So the backtest still risks less than live: real P(lose half) is likely higher than
these tables say, for every setting.

## Caveats

- 8 weeks of the right kind of history, 4 per half. The two halves disagree a lot (today's setting: 43% vs 92%
  for P(>$100K)), which says the luck of a handful of NFL weekends drives the result more than any setting does.
- The halves are not alike: the in-sample weeks have no NFL spread markets (they start Nov 30) and no college
  basketball (it starts Dec 2); the out-of-sample weeks are late college football, bowl season and NFL with spreads.
- The bootstrap treats weeks as independent and reuses each one many times. A 91-day season from 4 distinct weeks is
  a rough stand-in, not a forecast. The rolling windows are only 28 days.
- Settled markets only: the file holds a market once it has a result, so the last days before the download (Dec 28
  to 29) are thin and were left out.
- 162 settings were tried on the same 8 weeks: the best rows are partly luck. The patterns above (favorites and fixed
  stakes lose, banking at $110K helps the Cup in both halves) are much broader than any single row.

## Recommendation

1. **Keep today's band, side and sizing** (coin flips, cheaper side, bold play). Favorites and fixed stakes were worse
   in both halves; nothing here supports switching. No change to the live config tonight.
2. **Exposure cap: not yet.** A 35% or 50% cap helps a bad month and hurts a good one, with no change to the goal
   odds. Re-test when January adds 4 or more new weeks (NFL playoffs, more college basketball), and adopt the cap
   only if it helps in both halves.
3. **The big lever is the goal, and that is the owner's call.** Every pricing and sizing rule here loses a little
   on average (no edge after costs), so what decides the Cup is when the bot stops. Stopping new bets once it is
   worth $110,000 after tax (or aiming bold play at $125,000) lifts the chance of a bad month ending above $100,000
   from 43% to 70% (91% with a 35% cap) and keeps it at 82% to 95% in a good month, but gives up the $500,000 goal. If the owner cares more about winning
   the Prediction Cup than about the long-shot $500,000, the matching change is a lower goal (for example $125,000)
   or a $110,000 lead lock; both are ready as off-by-default knobs (`bank_above`, the goal itself).
4. Keep treating Crystal Ball's published odds as optimistic: the backtest still bets smaller than live.

What is whose call:

- **Owner (goal):** lowering the $500,000 goal, or a stop at $110,000 or $125,000 that ends the $500,000 chase. Either
  changes the bot's goal and charter ("staking just enough that winning reaches $500,000").
- **Claude (strategy within the charter, backtest first):** the price band, the side, fixed or bold sizing and the
  total exposure cap, all while still chasing $500,000. On this evidence none of them is adopted; the cap is
  re-tested in January.

## What changed in code

`scripts/crystal_experiments.py` (research tool only, nothing live): bold play aimed at $500K / $150K / $125K as
experiment inputs, exposure caps none / 50% / 35%, banking none / $110K / $125K, `--start`, `--split`, `--band`,
the season bootstrap (`--seasons`, `--seed`), the average stake and P(goal) columns, and a faster replay that drops
markets a setting can never buy (results are identical, tested). Tests in `tests/test_predict.py`.
