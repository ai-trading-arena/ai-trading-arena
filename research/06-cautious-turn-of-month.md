# 06 Cautious: turn-of-month tilt (Dec 22, 2026)

Idea: stocks have historically earned much of their return in the last trading day of a month and the first few of
the next (the "turn of the month" effect, Ariel 1987; Lakonishok and Smidt 1988; McConnell and Xu 2008, who found it
in most countries). If it still holds, Cautious could carry a little more risk on those days and less cash.

Rule tested (new optional settings, off unless `tom_scale` is set): on the last `tom_before` and first `tom_after`
trading days of each month, scale Cautious's risk funds up by `tom_scale`, paid from T-bills, never above
`max_gross` (1.95) or the 60% per-fund cap. The rest of the month is unchanged. Uses only the trading calendar,
which is known in advance, so there is no look-ahead.

Method: every 63-day window, starting every 5 days, after fees and generic tax; chosen on 2014-2019, checked on 2020
on. Columns: reached $110,000 / made money / median / lost 10% or more.

| Version | 2014-2019 | 2020 on |
|---|---|---|
| Current (no tilt) | 6.5% / 65% / $101,669 / 6.9% | 11.8% / 60% / $101,962 / 5.6% |
| x1.3, 1 day before, 3 after | 6.9% / 65% / $101,669 / 6.9% | 12.7% / 60% / $101,989 / 5.3% |
| x1.6 | 6.9% / 65% / $101,608 / 6.9% | 12.7% / 60% / $101,972 / 5.6% |
| x2.0 | 6.9% / 65% / $101,591 / 6.9% | 12.7% / 60% / $101,972 / 5.6% |
| x1.3, 2 before, 4 after | 6.9% / 66% / $101,673 / 7.3% | 12.7% / 60% / $101,989 / 5.0% |
| x1.3 with the 60% per-fund cap kept | 6.9% / 65% / $101,674 / 6.9% | 12.1% / 59% / $101,960 / 5.6% |
| x2.0 with the 60% per-fund cap kept | 6.9% / 65% / $101,674 / 6.9% | 12.1% / 59% / $101,960 / 5.6% |

(The first rows were run before the tilt respected the per-fund cap; the last two are the version in the code.)

What it means: almost nothing changes, and x1.3 and x2.0 give the same result. Cautious's risk-parity book already
sits near its leverage limit (1.95x) and its 60% per-fund cap whenever its funds are in an uptrend, so there is little
room to add risk on those days. When its funds are below trend it holds T-bills, and the tilt adds nothing to an empty
book. The gain in goal odds is one or two windows: noise.

Verdict: reject. The setting stays in the code, off. Cautious keeps its Dec 21 rules.
Not covered tonight: a pre-Fed-meeting tilt (research 10 found no gain for Steady from cutting risk into Fed days; a
tilt up for Cautious would hit the same caps) and tax-aware execution (lots, wash sales, harvesting), which is now a
backlog item.
