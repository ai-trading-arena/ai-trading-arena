/* The Learn tab: lessons, the daily quiz and the glossary list. */
import { GLOSSARY, el, fmtDate, state, term, usd } from "./ui.js";
import { openQuick } from "./leaderboard.js";
// ---------------------------------------------------------------- learn hub
export const LESSONS = [
  ["📈", "The yardstick", "S&P 500", "Most professional investors fail to beat simply owning the whole market. Every bot here is measured against it.", "sp500"],
  ["🧮", "After-tax is what counts", "after tax", "Quick gains are taxed like a paycheck. A 10% win can shrink to about 8% after tax, so the arena scores what you'd keep.", "cautious"],
  ["⚡", "Leverage cuts both ways", "leverage", "Borrowing doubles your gains and your losses. Watch Moonshot and Aggressive: big swings both ways.", "moonshot"],
  ["🎢", "3x funds leak in choppy markets", "leveraged ETF", "A fund that moves 3x a day doesn't give 3x over a month. Up 10%, down 10% loses money, and 3x makes it worse.", "aggressive"],
  ["🪂", "Safety nets", "safety net", "A stop-loss sells after a set drop. It prevents disasters but can sell right before a bounce.", "steady"],
  ["🐋", "Do insiders know more?", "insider buying", "Company bosses must report their own trades. When several buy at once, is it a signal? Whale Watcher tests it.", "whale"],
  ["🔮", "Prices are probabilities", "prediction market", "In a prediction market a 30¢ contract means a 30% chance. If the crowd is right on average, fees make betting a slow loser. Crystal Ball tests whether bold bets can beat that.", "crystal"],
  ["🎯", "Options: small cost, big multiplier", "option", "An option can multiply in value or expire worthless. Moonshot buys call options because they are its best shot at a big goal: $200,000 in three months.", "moonshot"],
  ["🧠", "Judgment vs rules", "backtest", "Rule bots can be tested on the past. Magnum Opus, Claude's own pick, can't: judgment changes with the news. Which wins?", "claude"],
];
// Why Moonshot bets more when it's far behind (P-20261222-3): exact coin-flip odds from arena/coinflip.py
// (summary.coin_lesson) and Moonshot's real options bet from the site build (P-20261222-2).
const odds = x => x >= 0.01 ? `about ${Math.round(x * 100)} times in 100 (${(x * 100).toFixed(1)}%)` : `about ${Math.round(x * 10000)} times in 10,000 (${(x * 100).toFixed(2)}%)`;
export function moonshotBet() {
  const live = state.summary.seasons.filter(x => ["official", "rehearsal"].includes(x.mode));
  const m = live.map(x => x.competitors.find(c => c.id === "moonshot" && c.started && c.option_bet)).find(Boolean);
  const st = ((state.summary.bots || {}).moonshot || {}).settings || {}, sl = st.option_slice;
  return { bet: m ? m.option_bet : null, start: sl ? sl[0] : null, low: sl ? sl[1] : null, goal: m ? m.goal : null };
}
function boldCard(byId) {
  const L = state.summary.coin_lesson;
  if (!L) return null;
  const b = moonshotBet(), goal = b.goal || (byId.moonshot || {}).goal, pc = v => Math.round(v * 100) + "%";
  const cash = (state.summary.seasons.find(x => x.mode === "official") || {}).starting_cash || 100000;
  const cut = b.bet && b.bet.spent != null && b.bet.frac - b.bet.spent >= 0.03 ? ` (a limit on borrowed money cut what it spent to ${pc(b.bet.spent)})` : "";
  const now = b.bet ? `Its latest options bet (${fmtDate(b.bet.date + "T12:00:00")}) was ${pc(b.bet.frac)} of its money${cut}.`
    : b.start != null ? `It starts the race with ${pc(b.start)} of its money in options.` : "";
  return el("article", { class: "lesson" }, el("div", { class: "lesson-ic" }, "🪙"), el("h3", {}, "Why Moonshot bets more when it's far behind"),
    el("p", {}, `Say you have $${L.start} and need $${L.goal}, betting on coin flips you win ${Math.round(L.p * 100)}% of the time (the house keeps a small edge, like fees). Two plans:`),
    el("ul", { class: "why" }, el("li", {}, el("b", {}, "Many small bets"), ` ($1 a flip): reaches $${L.goal} ${odds(L.timid)}.`),
      el("li", {}, el("b", {}, "A few big bets"), ` (everything, or just what it still needs): ${odds(L.bold)}.`)),
    el("p", {}, `Every flip costs a little on average, so the more flips a plan needs, the more the edge eats it. Even on a fair coin, where both plans win ${pc(L.fair)} of the time, $1 bets take about ${L.fair_flips} flips on average, and a game with a deadline doesn't last that long.`),
    goal ? el("p", {}, `Moonshot needs to turn ${usd(cash)} into ${usd(goal)} in 3 months, so it plays bold. ${now}${b.low != null ? ` As it gets closer to the goal, the bet shrinks, never under ${pc(b.low)}.` : ""}`) : null,
    el("p", { class: "small muted" }, "This is math for a game with a far-off goal and a deadline. It is not how to invest real money: there, big bets usually lose it."),
    el("p", { class: "small" }, term("option", "Definition"), byId.moonshot ? el("span", {}, " · ", el("button", { class: "linkbtn", onclick: () => openQuick(byId.moonshot) }, `Watch ${byId.moonshot.name} →`)) : null));
}
// Daily quiz (new feature, Dec 21): three questions a day, built from the live race and the bots' rules, the same for
// every visitor that day. Score and streak stay in this browser only.
export function quizQuestions() {
  const s = state.season, bots = s.competitors.filter(c => !c.pending && !c.benchmark);
  const nm = c => c.name.replace(" (buy & hold)", "");
  const byId = Object.fromEntries(s.competitors.map(c => [c.id, c]));
  const day = new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" });
  let seed = [...day].reduce((a, ch) => (a * 31 + ch.charCodeAt(0)) >>> 0, 7);
  const rnd = () => (seed = (seed * 1664525 + 1013904223) >>> 0) / 2 ** 32;
  const shuffle = a => a.map(x => [rnd(), x]).sort((p, q) => p[0] - q[0]).map(x => x[1]);
  const pick = (right, wrong) => ({ right, options: shuffle([right, ...shuffle(wrong.filter(w => w !== right)).slice(0, 3)]) });
  const others = id => bots.filter(c => c.id !== id).map(nm);
  const qs = [];
  const live = bots.filter(c => c.started);
  if (live.length > 2) {
    const lead = [...live].sort((a, b) => b.after_tax - a.after_tax)[0];
    qs.push({ q: "Which bot is in the lead right now?", ...pick(nm(lead), others(lead.id)), why: `${nm(lead)} has ${usd(lead.after_tax)} after tax.` });
    const bench = s.competitors.find(c => c.benchmark && c.started);
    if (bench) {
      const n = live.filter(c => c.after_tax > bench.after_tax).length;
      qs.push({ q: "How many bots are beating the S&P 500 right now?", ...pick(String(n), ["0", "1", "2", "3", "4", "5", "6", "7"].filter(x => +x <= live.length)),
        why: `${n} of ${live.length}. Beating simply owning the market is harder than it sounds.` });
    }
  }
  if (byId.moonshot && byId.moonshot.goal) qs.push({ q: "Moonshot's goal is to turn $100,000 into how much in 3 months?",
    ...pick(byId.moonshot.goal >= 1e6 ? `$${+(byId.moonshot.goal / 1e6).toFixed(1)} million` : `$${Math.round(byId.moonshot.goal / 1000)}K`, ["$250K", "$500K", "$2 million", "$125K", "$1 million"]), why: "A huge goal needs huge risk: Moonshot uses options and borrowed money, so it can also crash." });
  const L = state.summary.coin_lesson;
  if (byId.moonshot && L) qs.push({ q: "Moonshot is far from its goal. Why does it put a big share of its money in options?",
    ...pick("With a far goal and a deadline, a few big bets have the better chance", ["Big bets are safer", "Options can't lose money", "It's the best way to invest real money"]),
    why: `On a coin you win ${Math.round(L.p * 100)}% of the time, $1 bets turn $${L.start} into $${L.goal} only ${(L.timid * 100).toFixed(2)}% of the time; bold bets do it ${(L.bold * 100).toFixed(1)}%. That's math for a game, not how to invest real money.` });
  if (byId.crystal) qs.push({ q: "What does Crystal Ball bet on?", ...pick("Yes-or-no questions about future events", ["Gold and silver", "Bitcoin", "What company insiders buy"]),
    why: "Prediction markets: each contract pays $1 if the answer is yes. It never bets on violence, crime or death." });
  if (byId.whale) qs.push({ q: "Whale Watcher copies the trades of whom?", ...pick("Company insiders buying their own stock", ["Famous celebrities", "Other bots", "Random picks"]),
    why: "Executives must report when they buy their own company's shares; big buys can be a confident signal." });
  const fd = state.summary.fed_days;
  if (fd) qs.push({ q: "On days the Fed announces interest rates, the S&P 500 usually moves...", ...pick("More than on other days", ["Less than on other days", "Exactly the same", "Not at all: markets close"]),
    why: `Since ${fd.since}: ${(fd.avg_fed * 100).toFixed(2)}% on Fed days vs ${(fd.avg_other * 100).toFixed(2)}% on other days, on average.` });
  qs.push({ q: "Why does the arena score money after tax?", ...pick("Because tax is part of what you really keep", ["To make the numbers bigger", "Bots don't pay tax", "It's the law for games"]),
    why: "Quick gains are taxed like a paycheck, so a 10% win can shrink to about 8%." });
  qs.push({ q: "What does a trailing stop do?", ...pick("Sells after a set drop from the highest price", ["Buys more when prices fall", "Stops trading at night", "Pays the bot's taxes"]),
    why: "It locks in some gains and limits losses, but a quick dip can shake you out right before a rebound." });
  qs.push({ q: "Borrowing money to invest more (leverage) does what?", ...pick("Makes both gains and losses bigger", ["Only makes gains bigger", "Removes all risk", "Lowers taxes"]),
    why: "With 2x leverage, a 10% drop costs you about 20%." });
  return { day, list: shuffle(qs).slice(0, 3) };
}
export function quizPanel() {
  const { day, list } = quizQuestions();
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("arena-quiz") || "{}"); } catch (e) {}
  const today = saved.day === day ? saved : { day, answers: {}, streak: saved.day && saved.done && (new Date(day) - new Date(saved.day)) / 864e5 <= 3 ? saved.streak || 0 : 0 };
  const box = el("section", { class: "panel quiz", "aria-labelledby": "quiz-h" });
  const draw = () => {
    const done = list.length && list.every((_, i) => today.answers[i] != null);
    const score = list.filter((q, i) => today.answers[i] === q.right).length;
    box.replaceChildren(el("h3", { id: "quiz-h" }, "🧩 Today's quiz"),
      el("p", { class: "muted small" }, "Three questions about the race and the bots. New ones every day."),
      ...list.map((q, i) => el("div", { class: "quiz-q" }, el("p", {}, el("b", {}, `${i + 1}. ${q.q}`)),
        el("div", { class: "quiz-opts" }, q.options.map(o => el("button", { type: "button", disabled: today.answers[i] != null,
          class: today.answers[i] == null ? "" : o === q.right ? "right" : o === today.answers[i] ? "wrong" : "",
          onclick: () => { today.answers[i] = o; if (list.every((_, j) => today.answers[j] != null) && !today.done) { today.done = true; today.streak = (today.streak || 0) + 1; }
            try { localStorage.setItem("arena-quiz", JSON.stringify(today)); } catch (e) {} draw(); } }, o))),
        today.answers[i] != null ? el("p", { class: "small" }, today.answers[i] === q.right ? "✅ Right! " : `❌ Not quite: ${q.right}. `, q.why) : null)),
      ...(done ? [el("p", {}, el("b", {}, `You got ${score} of ${list.length}.`), today.streak > 1 ? ` ${today.streak} days in a row!` : " Come back tomorrow for new questions.")] : []));
  };
  draw();
  return box;
}
export function renderLearn() {
  const s = state.summary.seasons.find(x => x.mode === "official");
  const byId = Object.fromEntries((s ? s.competitors : []).map(c => [c.id, c]));
  const fd = state.summary.fed_days;
  const fedCard = fd ? el("article", { class: "lesson" }, el("div", { class: "lesson-ic" }, "🏛️"), el("h3", {}, "Fed days are bumpier"),
    el("p", {}, `On the ${fd.n} days the Fed announced an interest-rate decision since ${fd.since}, the S&P 500 moved ${(fd.avg_fed * 100).toFixed(2)}% on average, versus ${(fd.avg_other * 100).toFixed(2)}% on other days. It moved more than 1% on ${Math.round(fd.big_fed * 100)}% of Fed days, versus ${Math.round(fd.big_other * 100)}% of the rest.`),
    el("p", { class: "small muted" }, "From this site's own price history. Look for the dotted \"Fed\" lines on each bot's chart.")) : null;
  const cd = state.summary.cpi_days;
  const cpiCard = cd ? el("article", { class: "lesson" }, el("div", { class: "lesson-ic" }, "🧾"), el("h3", {}, "Inflation report days"),
    el("p", {}, `Once a month the government reports how fast prices are rising (the CPI). On those ${cd.n} days since ${cd.since}, the S&P 500 moved ${(cd.avg_fed * 100).toFixed(2)}% on average, versus ${(cd.avg_other * 100).toFixed(2)}% on other days.`),
    el("p", { class: "small muted" }, cd.n < 40 ? "An early read: too few reports yet to be sure." : "From this site's own price history.")) : null;
  const lessons = LESSONS.map(([ic, t, word, body, bot]) => el("article", { class: "lesson" },
    el("div", { class: "lesson-ic" }, ic), el("h3", {}, t), el("p", {}, body),
    el("p", { class: "small" }, term(word, "Definition"), byId[bot] ? el("span", {}, " · ", el("button", { class: "linkbtn", onclick: () => openQuick(byId[bot]) }, `Watch ${byId[bot].name} →`)) : null)));
  // The coin-flip card sits right after the options card it builds on.
  const at = LESSONS.findIndex(x => x[2] === "option") + 1;
  lessons.splice(at || lessons.length, 0, boldCard(byId));
  document.getElementById("learn").replaceChildren(quizPanel(), ...[fedCard, cpiCard, ...lessons].filter(Boolean));
}

export function renderGlossary() {
  const box = document.getElementById("glossary");
  if (box) box.replaceChildren(...Object.entries(GLOSSARY).map(([k, v]) => el("div", { class: "gl" }, el("dt", {}, k.charAt(0).toUpperCase() + k.slice(1)), el("dd", {}, v))));
}


// About tab, "The competitors": each bot's own "strategy" line from config/personalities.json, so the About tab says
// what the bots do today (it used to be hand-written here and fell behind strategy changes).
export function renderAboutBots() {
  const box = document.getElementById("about-bots"), pers = state.summary.personalities || {};
  const s = state.summary.seasons.find(x => x.mode === "official") || state.summary.seasons[0];
  if (!box || !s) return;
  // One fold-out per bot (UX review Dec 28): on a phone the full list was a wall of text.
  box.replaceChildren(...s.competitors.filter(c => pers[c.id] && (pers[c.id].strategy || pers[c.id].bio)).map(c =>
    el("li", {}, el("details", { class: "about-bot" }, el("summary", {}, el("span", { "aria-hidden": "true" }, (pers[c.id].avatar || "") + " "),
      el("strong", {}, c.name.replace(" (buy & hold)", "")), pers[c.id].tagline ? el("span", { class: "muted" }, `: ${pers[c.id].tagline}`) : null),
      el("p", {}, pers[c.id].strategy || pers[c.id].bio)))));
}
