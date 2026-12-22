# Dashboard design guide

How the AI Trading Arena site should look, read and feel. Read this before changing anything in `dashboard/`.
It is our own guide: the ideas were distilled from four reviewed sources (listed at the end); nothing from them is
installed, run or loaded by the site.

## Who it's for

- **The owner and family, kids included.** Plain words, no jargon without a one-line explanation, nothing scary.
- **A red-green color-deficient owner.** Color is never the only signal (see Color).
- **Phones first.** Most visits are on a phone. Every change is checked at phone width in light and dark.
- **Learners.** Every number should answer "compared to what?" (the S&P 500, the goal, yesterday).

## The one thing that matters most

The race: who is winning, by how much, and against what. The leaderboard hero and the race chart are where boldness
goes. Everything around them stays quiet: plain panels, one accent color, no decoration that does not carry
information. Before adding something, take one thing away.

## Identity (tokens)

Defined at the top of `dashboard/style.css`. Use the variables, never raw hex values in rules.

| Token | Role |
|---|---|
| `--bg`, `--surface-1`, `--surface-2` | Page, panels, inset areas |
| `--border` | Structure only: panel edges, table rules |
| `--text-primary`, `--text-secondary` | Content, then labels and notes |
| `--accent` | Links, focus rings, the selected tab. One accent, used sparingly |
| `--up`, `--down` (`--good`, `--bad`) | Gains and losses, always paired with a sign or arrow |
| `--series-0` to `--series-8` | Chart lines; `--series-0` (gray) is always the S&P 500 benchmark |

Type: the system font stack, one family. Sizes come from the existing scale (h1 20px, h2 16px, h3 14px, body 15px,
small 12-13px). Hero numbers are the only large type. No all-caps labels, no letter-spaced eyebrows above headings.

## Color

- **Never color alone.** Gains show `+` and `▲`; losses show `−` and `▼`. Chart lines also differ by marker shape and
  dash pattern, and are labeled at the line end. Win/loss lists use ✅ and ❌ with words.
- Check every new color pair in both themes. Text on a surface needs at least 4.5:1 contrast (3:1 for large numbers).
- `<meta name="theme-color">` should match the page background in each theme, not the accent.

## Numbers

- Changing numbers and number columns use `font-variant-numeric: tabular-nums`, so digits don't jiggle.
- Money is formatted with `Intl.NumberFormat`, dates with `Intl.DateTimeFormat` (Eastern time for market events).
- A number always has a label and, where it helps, a comparison ("vs S&P 500", "goal $125,000").
- Never show `null`, `undefined`, `NaN` or an empty `$`: show a dash or a plain sentence instead. The website check
  (`scripts/ui_smoke.py`) fails if those words appear on any tab.

## Words

- Plain, specific, active: "Crystal Ball buys the cheaper side", not "positions are initiated".
- Sentence case for headings and buttons. Name things by what visitors understand, not how the code works.
- No em dashes anywhere (house rule). Use `…` for loading text ("Loading…").
- Empty states say what will happen and when ("First bets after 10 AM ET on the first trading day"), never just "none".
- Every page repeats the safety line: pretend money, not investment advice.
- No real names, ever: nicknames only (see `docs/FAMILY.md`).

## Layout

- **Which race am I looking at?** Never a dropdown of internal names. Each tab opens on the race that matters now, with
  a two-button switch (name plus dates) only while there is a real choice, and one plain sentence saying what it is.
  A finished practice run disappears once the real race starts. Words like "rehearsal", "official" and "live" are
  code labels, not visitor words. (Owner feedback, Dec 21: "if I have to ask you to explain, rethink it.")

- Content is left-aligned; lines stay under about 75 characters.
- Panels are for grouping, not decoration. Don't wrap every block in an identical card; let hierarchy show through size
  and spacing.
- Long text (market questions, nicknames, option names) must wrap or truncate cleanly: flex children get `min-width: 0`.
- Headings use `text-wrap: balance`; short descriptions use `text-wrap: pretty`.
- Respect notches: full-width bars use `env(safe-area-inset-*)`.

## Interaction

- Real elements: `<button>` for actions, `<a>` for navigation, labels on every control, `aria-label` on icon buttons.
- Every interactive element has hover (on devices that hover), a visible `:focus-visible` ring, and a pressed state.
- Pressed feedback: a subtle `transform: scale(0.97)` on `:active` for buttons and tappable cards.
- Tabs work with arrow keys (roving tabindex) and the tab bar shows when more tabs are off-screen.
- `touch-action: manipulation` on controls, so taps respond without the double-tap zoom delay.
- Dialogs: `overscroll-behavior: contain`, Escape closes, focus returns to what opened them.
- Never disable pinch zoom.

## Motion

Ask first: how often will someone see it?

| How often | Decision |
|---|---|
| Every tap (tabs, filters, sorting) | No animation, instant |
| Now and then (opening a bot's quick view, expanding a section) | Short: 150-250ms |
| Rare (the race replay) | Can take its time; it's the one show-piece |

- Animate only `transform` and `opacity`. Never `transition: all`; list the properties.
- Entering and pressing use a strong ease-out: `cubic-bezier(0.23, 1, 0.32, 1)`. Never ease-in for interface motion.
- Things grow from where they came from (a popover from its trigger), from about 0.95 scale, never from 0.
- Animations can be interrupted; a second tap mid-animation must work.
- `prefers-reduced-motion: reduce` turns motion off while keeping the end state visible.
- No scroll-triggered fade-ins on every section; no motion that runs on its own except the replay the visitor started.

## Safety and performance (non-negotiable for a public site)

- No third-party scripts, fonts, images or CDNs. The Content-Security-Policy in `index.html` blocks them; keep it that
  way.
- Build the DOM with `el()` (in `dashboard/js/ui.js`) and text nodes; never `innerHTML` with data (market titles and filings are untrusted text).
- Data files stay small (`summary.json` under its 150 KB budget, about 55 KB now; `tests/test_budgets.py`); details load per bot on demand.
- No layout reads (`getBoundingClientRect`, `offsetWidth`) inside render loops; use CSS grid and flex.

## Review checklist (before pushing a dashboard change)

1. Phone and desktop, light and dark: `CHROMIUM_PATH=... python scripts/ui_smoke.py` passes and the screenshots look
   right.
2. Keyboard only: every control reachable, focus visible, Escape closes dialogs.
3. Grayscale test: can you still tell up from down and one bot from another?
4. Longest real content: a long market question, a long nickname, a number that gains a digit.
5. Empty and not-started states for every tab (before the season, before the first trade).
6. Reduced motion on: nothing moves, nothing is missing.
7. `scripts/security_check.sh` passes.

## Sources (read and reviewed Dec 21, 2026; nothing installed)

- Emil Kowalski, `emilkowalski/skills` (MIT), commit 82d613b: animation decisions, easing, durations, press feedback.
- Jakub Krehel, `jakubkrehel/make-interfaces-feel-better` (MIT), commit 2a1d3af: states, typography, truncation, changing numbers.
- Anthropic, `anthropics/skills` frontend-design (Apache 2.0), commit c82f95b: restraint, one bold element, plain copy, avoiding template looks.
- Vercel, `vercel-labs/agent-skills` web-design-guidelines (Apache 2.0), commit 18e8440: accessibility, focus, forms, touch, theming checklist.

Seven other design-skill repos were reviewed the same day and not used: they run scripts or hooks automatically, call
outside AI or image services, load code from CDNs, or install from third-party registries.
