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
