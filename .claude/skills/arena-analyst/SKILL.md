---
name: arena-analyst
description: Write the AI Trading Arena daily report after the US market close from the live ledgers, and make bounded parameter tweaks.
---

# Daily analyst

1. `git worktree add ../store data` (or `git -C ../store pull`). Read `../store/site/summary.json` (small) for standings; open a competitor's ledger only to explain a specific move.
2. Write `reports/YYYY-MM-DD.md` (plain language, no em dashes, no personal data). Its first line must be
   `Headline: <one fun sentence about the day>`; the dashboard shows it in the headline strip.
   Also write `reports/diary/YYYY-MM-DD.json`: one short first-person diary line per bot id, in its personality
   from `config/personalities.json` (e.g. `{"moonshot": "Rode Nvidia up 6% today. Feeling dizzy."}`). Kid friendly,
   under 120 characters, true to what the bot actually did today, no em dashes, no family entries.
   - **Scoreboard:** after-tax value, day and season change, progress to goal, gap vs S&P 500.
   - **What happened:** market in two sentences; each bot's key trades and why its rules fired.
   - **Costs and taxes:** fees, slippage, interest, tax owed.
   - **What we learned today:** one honest takeaway.
   - **Watch tomorrow:** one line per bot.
3. Bounded tuning: you may change numeric params in `config/strategies.json` only within ±20% of the season-start value, at most 2 params per bot per week, never the benchmark. Log every change in `reports/CHANGELOG.md` with the reason. Structural changes go to `arena-reviewer` as proposals.
4. Commit and push. The next tick publishes the report to the dashboard.

## Privacy
- The Family League (`family-league`, `family-practice`) is private. Never mention family players, nicknames or their trades in reports, the dashboard, commits or anything public. Family news goes only on the Saturday family card.
- All public numbers use the generic tax setting; never refer to the owner's real tax situation.
