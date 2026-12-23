# 02 Moonshot: bold-play sizing of the options slice (Dec 21, 2026)

Question: Moonshot puts a fixed half of its book into call options on every roll. Bold-play theory (Dubins and
Savage, "How to Gamble If You Must") says a player who must reach a far target should bet big while far away and
only as much as needed when close. Does sizing the options slice by distance to the goal raise the chance of
reaching $1,000,000?

Rule tested (new optional setting `options.bold`, off when missing): on each roll day,
slice = premium_frac x (needed gain / ref) ^ power, kept between min and max. Needed gain = goal / after-tax value - 1
(9 at the start). Between rolls nothing changes (held options are left alone, as before). The rest of the book
follows the momentum engine, scaled to fit.

Method: every 63-day window, starting every 5 days, after fees, spreads and generic tax. Chosen on windows starting
2014 to 2019, checked on 2020 onward. Columns: hit $1M / reached 2x / lost half / median after tax.

| Version | 2014-2019 | 2020 on |
|---|---|---|
| Current (fixed 50% slice) | 3.8% / 9.6% / 60% / $36,085 | 0.9% / 13.0% / 48% / $52,741 |
| ref 9, power 0.5, 10% to 60% | 4.2% / 14.2% / 63% / $31,903 | 0.3% / 15.4% / 43% / $60,275 |
| ref 9, power 1, 5% to 60% | 3.8% / 16.5% / 62% / $33,036 | 0.0% / 16.6% / 42% / $63,791 |
| ref 9, power 0.5, 20% to 80% | 4.2% / 14.2% / 62% / $31,617 | 0.6% / 15.4% / 42% / $60,048 |
| ref 9, power 0.25, 15% to 60% | 4.6% / 11.5% / 62% / $32,214 | 1.5% / 14.2% / 46% / $56,596 |
| ref 6, power 0.5, 10% to 80% | 4.6% / 12.7% / 67% / $23,744 | 1.2% / 16.6% / 50% / $50,703 |
| ref 4, power 0.5, 10% to 60% | 4.6% / 11.2% / 68% / $26,161 | 1.2% / 16.0% / 49% / $51,096 |
| **ref 4, power 0.5, 10% to 80% (chosen)** | **5.0% / 11.9% / 70% / $20,113** | **2.1% / 16.0% / 54% / $44,740** |
| ref 4, power 0.5, 20% to 80% | 5.0% / 11.9% / 70% / $20,113 | 1.5% / 16.0% / 54% / $44,740 |
| ref 3, power 0.5, 10% to 80% | 5.0% / 11.5% / 72% / $18,220 | 3.0% / 15.7% / 56% / $41,138 |

What it means: at the start the chosen rule puts 75% of the book in calls (more than today's 50%), and it shrinks
the bet as the account climbs (about 30% at $400,000, the 10% floor near the goal). Every bold version beat the
fixed slice on reaching 2x, and the "bet big early" versions also beat it on hitting $1M in both periods. The cost
is a lower median and more windows that lose half: that is the trade the charter asks for (owner accepts ruin
for Moonshot).

Verdict: adopt ref 4, power 0.5, 10% to 80%. It ties for the best in-sample hit rate (ref 3 bets even harder for a
slightly better out-of-sample result but loses half more often) and more than doubles the out-of-sample hit rate.
Caveat: hits are rare (a handful of windows each), so the gap between close versions is noise; the direction
(bigger early bets, smaller near the goal) is consistent across all of them. Model option prices, not real quotes.
Next: days-left as a second input (bet harder late in the season if still far away).

## Dec 23 check: does the bold slice get its full size?

Question: the practice Moonshot put 60% of its money in a call on Dec 21, not the 75% bold play asks for at the
start. Is a margin limit shrinking the bet?

Findings:
- Dec 21 was not bold play. That trade ran at 09:52 ET under the settings of the time (a fixed 60% slice,
  `premium_frac` 0.6); bold sizing was adopted early on Dec 22, and the practice account has not rolled since
  (its next swap is a week before the Jan 8 expiry). So 60% was the rule then, not a cut.
- On roll days the slice gets its size. The stock sleeve is capped for a 50% slice before bold sizing, so with a
  75% slice options plus margin use reach about 92.5%, above Moonshot's 85% headroom target but below the
  broker's 98% cap, and the broker leaves it alone. Over 2,139 backtest roll days the intended slice averaged 68.5%
  and the slice actually held after the trades 71.6%; only 6.7% of rolls ended under 95% of the intended size.
- Between rolls the broker does trim. When a winning option grows, option plus sleeve go past 98% and
  `Account.rebalance` scales the whole mix down, option included: 1,458 option trims across the windows, a median
  of 12% of the account each. That contradicts the written "leave held options alone between rolls", so the
  strict version was tested too.

Variants (every 63-day window starting every 5 days, after fees, spreads and generic tax, Season 1 rules).
Columns: hit $1M (windows) / median / p10 / lost half / wiped out (fell to 5% or less).

| Version | 2014-2019 (260 windows) | 2020 on (338 windows) |
|---|---|---|
| **Current: broker trims between rolls (kept)** | **5.0% (13) / $20,113 / -$1,951 / 70% / 33.1%** | **2.1% (7) / $44,740 / $4,266 / 54% / 17.5%** |
| Headroom (85%) recomputed after bold sizing, roll days only | 5.0% (13) / $20,698 / -$1,778 / 71% / 33.1% | 1.8% (6) / $44,150 / $4,339 / 54% / 16.9% |
| Headroom on the final mix every day, stock sleeve shrinks first, option untouched | 5.4% (14) / $6,686 / -$1,548 / 78% / 58.1% | 3.3% (11) / $29,971 / $1,975 / 59% / 31.4% |
| Same, but the option trimmed to 85% when it alone is above | 5.0% (13) / $7,594 / -$1,548 / 77% / 56.9% | 3.0% (10) / $30,079 / $1,975 / 59% / 31.4% |
| Same as row 3 with a 98% cap | 5.4% (14) / $7,545 / -$1,445 / 76% / 55.8% | 3.3% (11) / $27,525 / $1,918 / 60% / 33.1% |

What it means: the extra $1M windows of the strict versions are neighbours of the same four episodes the current
rule already catches (Aug to Oct 2017, Oct 2019 to Jan 2020, Oct to Nov 2023, Mar to Apr 2026); no new episode
reaches the goal. Leaving a winning option untouched lets the win evaporate before the next roll, so wiped-out
windows roughly double and the median falls by a third to two thirds. Recomputing the headroom on roll days only
changes almost nothing.

Verdict: no change. The broker's trim between rolls acts as a profit-taking rule and stays; the docs now say so
(arena/options.py, Moonshot's strategy line). Not a strategy change: no setting moved.
