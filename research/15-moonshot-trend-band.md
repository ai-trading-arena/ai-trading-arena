# 15 Moonshot: a band around the trend line (Dec 26, 2026)

Why: in practice Moonshot sold Palantir on Dec 23 at about $204 and bought it back on Dec 24 at about $209, as the
stock crossed its 50-day trend line and back. Each flip costs spread and, in a counting season, short-term tax.

Rule tested (new optional setting `trend_band`, off unless set): a stock passes the trend test once it closes more
than the band above its trend line, and keeps passing until it closes more than the band below it. A price sitting
on the line no longer flips the test every day.

Method: every 63-day window, starting every 5 days, after fees, spreads and generic tax; 2014-2019 to choose,
2020 on to check. Columns: hit $1M / reached 2x / lost half / median after tax / average trades per window.

| Version | 2014-2019 | 2020 on |
|---|---|---|
| No band (current) | 5.0% / 11.9% / 70% / $20,121 / 75 | 2.1% / 15.9% / 53% / $44,607 / 66 |
| 1% band | 5.0% / 12.3% / 70% / $19,896 / 74 | 2.1% / 15.9% / 53% / $44,909 / 66 |
| 2% band | 5.0% / 12.3% / 71% / $19,029 / 74 | 2.1% / 15.9% / 53% / $45,392 / 65 |
| 3% band | 5.0% / 12.7% / 72% / $16,338 / 74 | 2.1% / 14.7% / 55% / $40,850 / 65 |

What it means: the band removes about one trade per window and changes nothing that matters. Most of Moonshot's
trades come from its momentum leader changing and from option rolls, not from stocks hovering on the trend line;
the Palantir flip was a rare case, not a pattern.

Verdict: reject. The setting stays in the code, off; Moonshot keeps its rules.
