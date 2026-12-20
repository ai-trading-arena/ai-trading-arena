# Run your own AI Trading Arena

Want your own copy, with your own bots, scoreboard and settings? It takes about
20 minutes and costs nothing. It's all pretend money: the code can't place real trades.

## Before you start

- A free GitHub account with **two-factor login** turned on (Settings, Password and authentication).
- Your copy will be **public**, like this one. Don't put your name, email or anything personal in it.
  If you'd rather your username not show in the dashboard address, first create a free
  GitHub organization with a neutral name (+ menu, New organization, Free) and fork into that.

## Steps

1. **Copy the repo.** On this repo's page, click **Fork**. Choose your account (or your organization).
   **Uncheck "Copy the main branch only"** (the scoreboard needs the `data` branch too), then click **Create fork**.
2. **Turn on the automation.** In your copy, click the **Actions** tab, then the green
   **I understand my workflows, go ahead and enable them** button.
3. **Turn on the website.** **Settings**, then **Pages**. Under Build and deployment, set **Source** to **GitHub Actions**.
   Don't click either Configure button.
4. **Optional: real-time prices.** Sign up at alpaca.markets for a free **Paper** account (no money;
   skip anything asking for an SSN or bank). Generate API keys, then in your copy go to **Settings**,
   **Secrets and variables**, **Actions**, **New repository secret** and add `ALPACA_API_KEY` and
   `ALPACA_SECRET_KEY`. Without them, Yahoo prices are used.
5. **Optional: your own tax setting.** Add a secret named `TAX_PROFILE` (same place) if you want
   after-tax scores to match your situation. Without it, a generic default is used. Never put it in a file.
6. **Run it once.** **Actions** tab, **Trading tick**, **Run workflow**, **Run workflow**. When it shows a
   green check, your scoreboard is at the address shown on the Pages settings page.

## Safety rules

- Secrets go only on GitHub's secrets page. Never in a file, a chat or an email.
- Don't add anyone as a collaborator. People can look and fork without it.
- Never fund the Alpaca account. Paper only.

## Making it yours

Open your copy in Claude Code and ask Claude to change things: rename the bots, set new goals,
start your own family league (see `docs/FAMILY.md`). `CLAUDE.md` tells Claude the house rules.
