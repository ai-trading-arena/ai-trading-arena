/* Insights on each bot's page (Dec 22): what drove its results and how it is deciding. The numbers come from
   arena/insights.py (in the bot's own detail file); this only lays them out. */
import { NY, chartW, chg, el, fmtDT, fmtDate, nyDay, optName, svg, term, usd, usdK } from "./ui.js";

const sgn = v => (v > 0 ? "+" : "") + usd(v);
const amt = v => el("b", {}, chg(v));
const nm = s => optName(s) || s;
const sub = t => el("h4", {}, t);
const list = (rows, f) => rows && rows.length ? el("ul", { class: "why ins" }, rows.map(r => el("li", {}, f(r)))) : null;
const cents = v => Math.round(v * 100) + "¢";
const q = b => `${b.side === "no" ? "NO" : "YES"} on "${b.q}"`;
const days = d => d < 0.75 ? "less than a day" : Math.round(d) === 1 ? "about a day" : `about ${Math.round(d)} days`;

export function insightsBox(c, d, settings = {}) {
  const x = d && d.insights;
  if (!c.started || !x) return null;
  const body = x.kind === "bets" ? bets(x, settings) : stocks(x, c);
  return body.some(Boolean) ? el("section", { class: "panel ins-box" }, el("h3", {}, "Insights"), ...body) : null;
}

function moved(label, m) {
  if (!m) return null;
  const one = m.rows.length === 1, oth = Math.abs(m.other) >= 1 ? `Interest, fees and cash: ${sgn(m.other)}.` : "";
  return [sub(label), el("p", {}, "Change in value (before tax): ", amt(m.total), one ? [", from ", nm(m.rows[0].sym), " ", amt(m.rows[0].pnl), "."] : m.rows.length ? ". Biggest pushes:" : "."),
    one ? null : list(m.rows.slice(0, 4), r => [nm(r.sym), " ", amt(r.pnl)]), oth ? el("p", { class: "muted small" }, oth) : null];
}

function stocks(x, c) {
  const t = x.trades || {}, h = x.hold || {}, p = x.pace || {}, many = (x.best || []).length + (x.worst || []).length > 1;
  const pace = p.days ? `${p.trades} trade${p.trades === 1 ? "" : "s"} so far, on ${p.trade_days} of its ${p.days} trading day${p.days === 1 ? "" : "s"}.` : "";
  const hold = [h.sold_after_days != null ? `When it sells, it has held for ${days(h.sold_after_days)} on average.` : "",
    h.held_for_days != null ? `What it owns now was bought ${days(h.held_for_days)} ago on average.` : ""].join(" ");
  const hint = { steady: term("momentum", "What is momentum?"), moonshot: term("momentum", "What is momentum?"),
    aggressive: term("RSI", "What is RSI?"), cautious: term("trend line", "What is a trend line?") }[c.strategy];
  return [
    (x.decides || []).length ? sub("How it's deciding right now") : null,
    list(x.decides, s => s), (x.decides || []).length && hint ? el("p", { class: "muted small" }, hint) : null,
    ...(moved(x.today && x.today.since !== nyDay(Date.now()) ? `What moved it on ${fmtWDay(x.today.since)}` : "What moved it today", x.today) || []),
    // "This week" only once it says more than "today" (P2-5).
    ...(x.week && !(x.today && Math.abs(x.week.total - x.today.total) < Math.max(25, 0.05 * Math.abs(x.week.total))) ? moved("What moved it this week", x.week) || [] : []),
    ...(many ? [(x.best || []).length ? sub("Best holdings since the start") : null,
      list(x.best, g => [nm(g.sym), " ", amt(g.gain), g.open ? " (still held)" : " (sold)"]),
      (x.worst || []).length ? sub("Worst holdings since the start") : null,
      list(x.worst, g => [nm(g.sym), " ", amt(g.gain), g.open ? " (still held)" : " (sold)"])] : []),
    t.best || t.worst ? sub("Biggest single sales") : null,
    list([t.best, t.worst].filter(Boolean), s => [amt(s.gain), ` selling ${nm(s.sym)}`, s.date ? ` on ${fmtDay(s.date)}` : "", "."]),
    pace || hold ? sub("How often it trades") : null, pace || hold ? el("p", {}, pace, " ", hold) : null,
    ...payouts(x.payouts),
  ];
}
// Cash payouts (dividends) from what it held (owner approved Dec 23): the total and where most of it came from.
function payouts(p) {
  if (!p || !p.n) return [];
  const from = (p.by || []).map(b => `${nm(b.sym)} ${usd(b.amount)}`).join(", ");
  return [sub("Fund payouts"), el("p", {}, "Funds and stocks it held have paid it ", amt(p.total), ` in cash so far (${p.n} payout${p.n === 1 ? "" : "s"}${from ? ": " + from : ""}). `,
    "Payouts count as taxable income in its after-tax value.")];
}
const fmtDay = s => fmtDate(s);
const fmtWDay = s => fmtDate(s, { weekday: "long", month: "short", day: "numeric" });
// New York midnights, like the rest of the site.
const nyOffset = t => { const d = new Date(t); return Date.parse(d.toLocaleString("en-US", { timeZone: NY })) - Date.parse(d.toLocaleString("en-US", { timeZone: "UTC" })); };
const nyMidnight = s => { const [y, m, d] = s.split("-").map(Number), u = Date.UTC(y, m - 1, d); return u - nyOffset(u); };
const nextDay = s => { const [y, m, d] = s.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10); };

// "1 were too lopsided" reads wrong: one market gets the singular verb.
const sing = (n, t) => n !== 1 ? t : t.replace(/^were\b/, "was").replace(/^weren't\b/, "wasn't").replace(/^end\b/, "ends")
  .replace(/^would have been bets too small/, "would have been a bet too small");
// Why a market was passed over (arena/predict.py skip_reason and decide), in plain words.
function reasons(st) {
  const b = st.odds_band || [0.35, 0.65];
  return {
    off_limits: "were off-limits topics (violence, crime or death)", no_quote: "had no prices to trade at",
    too_soon: "end too soon (within hours)", too_late: `end more than ${st.max_days_to_close || 7} days away`,
    lopsided: `were too lopsided (crowd odds outside ${Math.round(b[0] * 100)}% to ${Math.round(b[1] * 100)}%)`,
    wide_spread: "had buyers and sellers too far apart on price", thin: "had too little trading",
    held: "already had its bet", same_game: "were on the same game or event as a bet it already holds", full: `came after it already had ${st.max_positions || 12} bets open`,
    covered: "weren't needed: its open bets already cover the goal", no_cash: "came after its cash ran out",
    too_small: "would have been bets too small to place",
  };
}

function bets(x, st) {
  const r = x.record, s = x.scan, R = reasons(st);
  const fair = r ? r.n * r.avg_odds : 0;
  const luck = r ? (r.won > fair + 0.5 ? "more than the crowd expected" : r.won < fair - 0.5 ? "fewer than the crowd expected" : "about what the crowd expected") : "";
  const why = s ? Object.entries(s.skipped || {}).sort((a, b) => b[1] - a[1]) : [];
  return [
    r ? el("p", {}, `It has won ${r.won} of ${r.n} finished bets, net `, amt(r.net), `. The crowd gave those bets ${Math.round(r.avg_odds * 100)}% odds on average, so about ${Math.round(fair)} wins was a fair guess: it won ${luck}. `,
      r.n < 30 ? "That's too few bets to tell skill from luck yet." : "") : el("p", { class: "muted" }, "No bets have finished yet. Wins and losses show here once the first questions are decided."),
    // P-20261223-2: say so when one game holds more than a quarter of its money.
    x.big_game ? el("p", {}, el("b", {}, `One ${x.big_game.is_game === false ? "question" : "game"} holds ${Math.round(x.big_game.share * 100)}% of its money`),
      ": a loss there would cost about that much.", el("span", { class: "muted small" }, ` ("${x.big_game.q}")`)) : null,
    x.wins.length ? sub("Biggest wins (the jumps up on its chart)") : null,
    list(x.wins, b => [amt(b.gain), " ", q(b), `, bought at ${cents(b.odds)}`]),
    x.losses.length ? sub("Biggest losses") : null,
    list(x.losses, b => [amt(b.gain), " ", q(b), `, bought at ${cents(b.odds)}`]),
    x.longshots.some(b => b.odds < 0.45) ? sub("Underdogs that won") : null,
    list(x.longshots.filter(b => b.odds < 0.45), b => [q(b), `: the crowd gave it only ${cents(b.odds)}, and it paid `, amt(b.gain)]),
    x.movers.length ? sub("Open bets that moved the most") : null,
    list(x.movers, b => [q(b), `: bought at ${cents(b.odds)}, now ${cents(b.now)} `, amt(b.change)]),
    x.risky.some(b => b.now < 0.4) ? sub("Open bets the crowd now doubts") : null,
    list(x.risky.filter(b => b.now < 0.4), b => [q(b), `: bought at ${cents(b.odds)}, the crowd now gives it ${cents(b.now)}`]),
    x.topics.length ? sub("What it bets on") : null,
    list(x.topics, t => [el("b", {}, t.topic + ": "), `${t.bets} bet${t.bets === 1 ? "" : "s"}`, t.won + t.lost ? `, ${t.won} won, ${t.lost} lost, ` : "", t.won + t.lost ? amt(t.net) : ""]),
    r || s ? sub("How it picked") : null,
    s ? el("p", {}, `${s.date === nyDay(Date.now()) ? "Its latest look" : "Its last look"} (${fmtDT(s.time)}) checked ${s.looked.toLocaleString()} markets. `,
      `${s.fits} fit every rule${s.bought ? ` and it bought ${s.bought}` : ""}. It looked ${s.scans} time${s.scans === 1 ? "" : "s"} that day and placed ${s.bought_today} bet${s.bought_today === 1 ? "" : "s"}.`) : r ? el("p", { class: "muted" }, "The record of its latest look for bets (10 AM to 4 PM ET on trading days) isn't saved yet.") : el("p", { class: "muted" }, "Its next look for bets (10 AM to 4 PM ET on trading days) shows here: how many markets it checked and why it skipped them."),
    why.length ? el("ul", { class: "why ins" }, why.map(([k, n]) => el("li", {}, el("b", {}, n.toLocaleString()), " " + sing(n, R[k] || k),
      (s.examples || {})[k] && k !== "off_limits" ? el("details", { class: "ex" }, el("summary", {}, "Examples"), el("ul", {}, s.examples[k].map(t => el("li", { class: "small" }, t)))) : null))) : null,
    el("details", { class: "more" }, el("summary", {}, "Its picking rules"), list(x.rules, s => s)),
  ];
}

// Crystal Ball's bet timeline: a row per bet, placed to decided (dashed while open), thicker for bigger stakes.
export function betTimeline(rows) {
  if (!rows || !rows.length) return el("p", { class: "muted" }, "Each bet shows here as a bar from the day it's placed to the day it's decided.");
  const now = Date.now(), T = s => new Date(s).getTime();
  const lo = Math.min(...rows.map(b => T(b.start))), hi = Math.max(now, ...rows.map(b => T(b.end || b.start)));
  const W = chartW(560), rh = 18, top = 18, lab = 50, H = top + rows.length * rh + 4, big = Math.max(...rows.map(b => b.stake)) || 1;
  const X = t => 4 + (t - lo) / Math.max(1, hi - lo) * (W - lab - 12);
  const k = v => (v < 0 ? "-" : "+") + usdK(Math.abs(v));
  const note = el("p", { class: "small", "aria-live": "polite" }, "Tap a bar to see the question.");
  const marks = [];
  for (let day = nextDay(nyDay(lo)), d = nyMidnight(day); d < hi; day = nextDay(day), d = nyMidnight(day))
    marks.push(svg("line", { x1: X(d), x2: X(d), y1: 12, y2: H, class: "tl-day" }), svg("text", { x: X(d) + 2, y: 10, class: "pay-axis" }, fmtDay(day)));
  const bars = rows.map((b, i) => {
    const y = top + i * rh + rh / 2, th = 3 + 8 * Math.sqrt(b.stake / big), cls = b.status === "won" ? "tl-won" : b.status === "lost" ? "tl-lost" : "tl-open";
    const end = b.end ? T(b.end) : hi;
    const what = `${q(b)}: staked ${usd(b.stake)}, ${b.status === "open" ? "still open" + (b.close ? ", decided by " + fmtDT(b.close) : "") : (b.status === "won" ? "won " : "lost ") + usd(Math.abs(b.gain))}`;
    const g = svg("g", { class: "tl-row", tabindex: 0, role: "button", "aria-label": what },
      svg("title", {}, what),
      svg("rect", { x: 0, y: y - rh / 2, width: W, height: rh, class: "tl-hit" }),
      svg("line", { x1: X(T(b.start)), x2: Math.max(X(T(b.start)) + 3, X(end)), y1: y, y2: y, class: cls + (b.end ? "" : " tl-tail"), "stroke-width": th }),
      svg("text", { x: W - 2, y: y + 4, "text-anchor": "end", class: "pay-label" }, b.status === "open" ? "open" : k(b.gain)));
    const show = () => { note.textContent = what + "."; };
    g.addEventListener("click", show);
    g.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); show(); } });
    return g;
  });
  const won = rows.filter(b => b.status === "won").length, lost = rows.filter(b => b.status === "lost").length;
  return el("div", {}, svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "timeline", role: "group", "aria-label": `${rows.length} bets: ${won} won, ${lost} lost, ${rows.length - won - lost} still open` }, ...marks, ...bars), note,
    el("p", { class: "muted small" }, "Each bar is one bet, from when it was placed to when it was decided. Dashed bars are still open. Thicker bars are bigger bets; the number on the right is what it won or lost."));
}
