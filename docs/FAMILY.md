# Family League: how to play

Family members join with a **portfolio recipe**: what to buy with $100,000 of
pretend money, plus a couple of optional rules. No apps, no accounts, no code.

## The message to send family

> Want to play in the AI Trading Arena? You get $100,000 of pretend money to
> invest from Jan 4 to Apr 2, against the AI bots and the S&P 500. Reply with:
>
> 1. **A nickname.** The scoreboard is public, so not your real name.
> 2. **Your portfolio.** What to buy and how much, adding up to 100% or less (the rest stays in cash).
>    Example: 50% Apple, 30% Nvidia, 20% Bitcoin.
> 3. **Optional rules:**
>    - Rebalance: never, every week, every month, or every 3 months.
>    - Safety net: sell anything that drops X% from its high.
>
> Entries close Jan 2. You'll get a plain-English readback to approve first.

## What happens next

1. Paste the reply into a Claude Code session for this repo, with the nickname.
2. Claude turns it into a recipe and runs `python -m arena.recipe --json '<recipe>'`.
   That prints the readback and how the recipe did in every three-month window since 2014, next to the S&P 500.
3. Forward the readback to the family member. Once they say yes, Claude adds them
   to `config/seasons/family-league.json` (and to the practice season if it's still running).
4. They appear on the dashboard under **Family League** and **All players: bots + family**,
   and on the Saturday family card.

## Rules

- Nicknames only. No real names, ages, schools, towns or photos.
- Stocks, ETFs and crypto from `config/universe.json`. A stock that isn't listed yet can be added; its price history arrives with the next nightly run.
- No borrowing (margin), no options, no shorting. Weights add up to 100% or less.
- Recipes are locked once the season starts. Claude doesn't tune family entries.
- Any number of players. On the chart, family lines are gray and one player at a time is highlighted (pick a name, or tap their card). Cards and the leaderboard list everyone by nickname.
