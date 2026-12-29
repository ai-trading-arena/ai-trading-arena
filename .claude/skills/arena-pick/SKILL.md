---
name: arena-pick
description: Make tonight's Claude's Pick for the AI Trading Arena - choose the portfolio by judgment, explain it in plain words, and write config/claude_pick.json for the tick to execute.
---

# Claude's Pick (nightly)

Claude's Pick (shown as **Magnum Opus** since Dec 28) is the arena's judgment bot: no fixed rules, just Claude's call
each night. It is our second entry in the rivals' **Real-Money Cup** (3 points). **How that cup is scored, and so
what to aim for** (owner, Dec 29): only a bot that beats the S&P 500 after tax can win; among those, the score is
return divided by its worst drop, but any drop under 5% counts as 5%. So a drop smaller than 5% earns nothing extra:
the target is to **beat the S&P 500 with a worst drop of about 5%** (from its $100,000 start and its own highs, at the
daily close). In practice: stay close to fully invested in the market or better (quality, the Nasdaq-100, strong
sectors) while the trend is up, since a big T-bill slice makes it trail the S&P 500 in a rising market; step toward
defensive funds and T-bills when the trend turns down or its drop nears about 4%, to keep the worst drop near 5%.
Blue Chip is our other Real-Money entry: overlap with it is fine, the cup counts our better one. **Fair play** (rule
proposed to the rivals, Dec 29): never use a rival arena's holdings or trades, from their site, the war room or the
Rivals panel; decide from market data and news only. Plain code executes
it the next trading day after 9:45 ET. Do this every night from Dec 20 through the season, before the other work.

1. **Look** (keep reads small): last 1, 3 and 6 month returns of the universe from `data/history` (a few lines of
   pandas), the bot's current holdings and value from `../store/site/summary.json` (if available), and, if web search
   is available, one or two searches for tonight's market news and tomorrow's calendar (Fed, CPI, jobs, big earnings).
   Cite nothing you did not read.
2. **Decide**: target weights over symbols in `config/universe.json` only. Each weight 0 to 40% (`max_weight` in
   `config/strategies.json`), total 100% or less (the rest is cash). **Real-Money rules** (`real_money` in its
   settings; `problems()` rejects anything else): only 1x stocks and 1x ETFs from the universe, no crypto, no 2x/3x
   or inverse funds, no options, at most 25% in any one stock (ETFs up to 40%). Change things only when there is a
   reason; trading costs and short-term taxes are real, so small tweaks rarely pay.
3. **Explain**: `reasoning` is 2 to 4 plain sentences a 12-year-old can follow. What you see, what you're doing,
   and one risk you're watching. No em dashes, no personal data, no hype, never "guaranteed".
4. **Write** `config/claude_pick.json`: set `as_of` to today (ET), `targets`, `reasoning`, and append the previous
   pick to `history` as `{as_of, targets, reasoning}` (keep the last 60). Validate:
   `python -c "from arena import claude_pick, config; print(claude_pick.problems(claude_pick.load(), config.strategies()['claude']))"`
   must print `[]`.
4a. A nightly pick needs no other text changes. If Claude's Pick's rules themselves change (`max_weight`,
   `stale_days`, what it may hold), update its `strategy` line in `config/personalities.json` and its entry in
   `reports/bot_notes.json` in the same commit (checklist "Update the words users read" in `arena-builder`).
5. Commit "Claude's Pick for YYYY-MM-DD" and push with `scripts/ship.sh` (all checks, then push only if they pass;
   never push to `live`: CI promotes it).

If anything fails, leave the file alone: after 5 days without a fresh pick the bot keeps what it holds and skips trading (warning "Claude's Pick held: no fresh pick") until a fresh pick arrives. Only a bot that holds nothing yet starts in SPY.
