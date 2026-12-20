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
3. Forward the readback to the family member. Once they say yes, Claude adds them to the **roster**.
4. The family follows the race on the private Family League page and the Saturday card. It is **not** on the public dashboard.

## Privacy: the roster is a secret

The Family League is private. Nothing in this repo names anyone:
- The roster (nicknames and recipes) lives only in the `FAMILY_LEAGUE` GitHub secret, as JSON:
  `{"competitors": {"p01": {"name": "<nickname>", "goal": null, "params": {<recipe>}}}}`.
- Ids are opaque (`p01`, `p02`, ...), so the trade ledgers on the `data` branch say "p03 bought AAPL", never who.
- `family-league` (Jan 4 to Apr 2) and `family-practice` (until Jan 3) are marked `"public": false`:
  they never appear on the dashboard, in its data files or in the public Action logs.
- The master copy of the roster lives in the owner's private **Family League** page on claude.ai, which also
  shows the standings. Its **Copy secret value** button builds the JSON; the owner pastes it into the secret
  (Settings, Secrets and variables, Actions, `FAMILY_LEAGUE`, Update).
- The **private-words guard** (`PRIVATE_WORDS` secret: real names, schools, towns) blocks any publish or
  commit that contains one of them. It covers the Saturday card too.

## Rules

- Nicknames only. No real names or initials, ages, schools, towns, teams or photos.
- Stocks, ETFs and crypto from `config/universe.json`. A stock that isn't listed yet can be added; its price history arrives with the next nightly run.
- No borrowing (margin), no options, no shorting. Weights add up to 100% or less.
- Recipes are locked once the season starts. Claude doesn't tune family entries.
- Any number of players.
- Kids never need a GitHub, Alpaca or Claude account: entries come in by text to the owner.
