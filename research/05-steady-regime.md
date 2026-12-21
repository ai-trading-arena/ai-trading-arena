# 05 Steady: regime detection and exits (Dec 21, 2026)

Goal: $125,000 from $100,000 in a 63-trading-day window. Engine stays momentum (distinct from Cautious's risk parity).

Tested on 2014-2019 (choose) and checked on 2020+ (confirm), generic tax setting.

| Variant | In: goal hit | In: made money | In: lost 10%+ | Out: goal hit | Out: made money | Out: lost 10%+ |
|---|---|---|---|---|---|---|
| Current (VIX over 35 cuts size to 60%) | 4.6% | 54% | 16% | 10.7% | 64% | 12% |
| VIX over 25 cuts size to half | 4.6% | 54% | 15% | 9.8% | 63% | 11% |
| VIX over 30 goes to zero | 4.6% | 54% | 15% | 10.1% | 63% | 11% |
| Breadth: 50% of its pool above trend | 4.6% | 51% | 22% | 10.7% | 64% | 11% |
| Breadth: 60% | 4.6% | 49% | 22% | 9.8% | 63% | 10% |
| Breadth 50% plus VIX over 25 half | 4.6% | 50% | 21% | 9.8% | 64% | 10% |
| Trailing stop 8% | 4.6% | 55% | 15% | 8.3% | 61% | 14% |
| Trailing stop 18% | 4.6% | 53% | 17% | 10.7% | 65% | 12% |

## Decision
Keep the current rules. No regime filter raised the chance of reaching $125,000; the VIX filters shaved about one point off bad windows but also cost goal hits, and breadth made the 2014-2019 period worse. Steady's existing 200-day market trend switch and VIX cut already catch the big regime changes.

The engine now has optional knobs (`breadth_min`, `vix_level`, `vix_scale`) whose defaults keep today's behavior, so the weekly tuner can try them later inside `_limits` if conditions change.

## Next ideas
- VIX term structure (needs VIX3M history, not in the data yet).
- Momentum crash protection: scale down after the momentum factor itself falls sharply.

## Crash protection and sizing (Dec 21, later)

| Variant | In: goal hit | In: made money | Out: goal hit | Out: made money | Out: lost 10%+ |
|---|---|---|---|---|---|
| Current | 4.6% | 54% | 10.7% | 64% | 12% |
| Skip a leader down 8%+ in 10 days | 3.8% | 54% | 11.2% | 64% | 12% |
| Skip a leader down 12%+ in 10 days | 4.6% | 54% | 10.7% | 64% | 13% |
| Skip a leader down 8%+ in 5 days | 4.6% | 53% | 10.1% | 63% | 12% |
| Size with real correlations | 4.6% | 57% | 10.1% | 60% | 13% |
| Real correlations plus 12% skip | 4.6% | 57% | 9.8% | 60% | 13% |

No change: each idea helped one period and hurt the other. Optional settings `skip_drop`, `skip_days` and `true_cov` stay off. Steady's rules look close to their best for this engine; next work should aim at consistency (fewer bad windows) rather than more goal hits.
