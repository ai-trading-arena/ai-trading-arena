# 07 Moonshot: crypto trend sleeve (Dec 23, 2026)

Idea: crypto has had strong, long trends (time-series momentum in Bitcoin is well documented, for example Liu and
Tsyvinski 2021, "Risks and Returns of Cryptocurrency"). Could a slice in a coin, held only while it is above its own
trend line, give Moonshot another big-upside bet next to its options?

Rule tested (new optional setting `crypto_sleeve`, off unless set): each day, if the coin closed above its N-day
average, a fixed share of the book goes to that coin, taken from the momentum part; the call-option slice and the
bold-play sizing are unchanged. Signals use closes through the day before; trades at the next open.

Not tested: the weekend effect. The backtest steps through stock-market days only, so it cannot hold a coin over a
weekend and sell it Monday morning. Testing that would need a calendar-day engine for crypto; not worth it unless the
sleeve itself showed promise.

Method: every 63-day window, starting every 5 days, after fees, spreads and generic tax; chosen on 2014-2019, checked
on 2020 on. Columns: hit $1M / reached 2x / lost half / median after tax.

| Version | 2014-2019 | 2020 on |
|---|---|---|
| Current (no sleeve) | 5.0% / 11.9% / 70% / $20,122 | 2.1% / 15.9% / 53% / $44,618 |
| Bitcoin 20%, 50-day trend | 5.0% / 11.9% / 71% / $20,849 | 2.1% / 16.2% / 52% / $45,590 |
| Bitcoin 40%, 50-day trend | 5.0% / 11.9% / 71% / $20,169 | 1.2% / 16.2% / 51% / $46,869 |
| Bitcoin 20%, 20-day trend | 5.0% / 11.5% / 71% / $20,739 | 1.8% / 17.1% / 53% / $45,968 |
| Ether 20%, 50-day trend | 5.0% / 11.5% / 71% / $20,496 | 2.1% / 15.9% / 53% / $45,997 |

(Ether's history starts in late 2017, so its sleeve is idle for most of the 2014-2019 windows.)

What it means: Moonshot's results come from its call options; a coin slice barely changes how often it reaches
$1M, and the bigger slice cut the 2020-on hit rate. Its momentum pool can already pick Bitcoin, Ether or Solana when
they lead.

Verdict: reject. The setting stays in the code, off. Moonshot keeps its Dec 21 rules (options with bold-play sizing).
