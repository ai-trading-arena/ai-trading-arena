/* Shared helpers: DOM and SVG builders, number and date formatting, the one shared state object, race labels,
   bot personalities, plain-English trade reasons and the glossary. */
export const SVGNS = "http://www.w3.org/2000/svg";
export const state = { summary: null, season: null, basis: "after_tax", details: {}, backtest: null, highlight: "" };

// ---------------------------------------------------------------- helpers
export function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "style") n.style.cssText = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) n.setAttribute(k, v);
  }
  for (const c of kids.flat()) if (c !== null && c !== undefined) n.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return n;
}
export function svg(tag, attrs = {}, ...kids) {
  const n = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  for (const c of kids.flat()) if (c) n.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return n;
}
export const usd = (v, d = 0) => (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
// Trade prices and share counts (Dec 22): the ledger keeps 10 decimals, so pages round here. A price under $1 (a
// cheap option, $0.0012 a share) shows 3 significant digits instead of "$0.00".
export const usdPx = v => !v || Math.abs(v) >= 1 ? usd(v || 0, 2) : (v < 0 ? "-$" : "$") + Math.abs(v).toPrecision(3);
export const qtyFmt = v => (+v || 0).toLocaleString("en-US", { maximumFractionDigits: 4 });
export const usdK = v => Math.abs(v) >= 1e6 ? usd(v / 1e6, 2) + "M" : Math.abs(v) >= 1e4 ? usd(v / 1e3, 0) + "K" : usd(v);
export const pct = (v, d = 1) => Math.abs(v) < 0.5 * 10 ** -(d + 2) ? (0).toFixed(d) + "%" : (v > 0 ? "+" : "") + (v * 100).toFixed(d) + "%";
// Race lanes: one decimal near the start, rounded toward $100,000 from below, so $99,984 reads "$99.9K", not "$100K".
export const laneK = (v, start = 100000) => {
  if (Math.abs(v) < 1e4 || Math.abs(v) >= 1e6) return usdK(v);
  const k = (v < start ? Math.floor(v / 100) : Math.round(v / 100)) / 10;
  return usd(k, k % 1 ? 1 : 0) + "K";
};
// A gap in dollars against the S&P 500, never "-$0".
export const vsSP = d => Math.abs(d) < 0.5 ? "about even with the S&P 500" : `${d > 0 ? "+" : "-"}${usdK(Math.abs(d))} vs S&P`;
// Tiny changes get two decimals, so a near-tie doesn't read "0.0%" for everyone.
export const pctFine = v => pct(v, Math.abs(v) < 0.01 ? 2 : 1);
// SVG charts are drawn at about their on-screen width, so 11px text stays 11px on a phone instead of shrinking.
// The Bots tab puts these charts in the wider of two columns above 800px (see .bot-grid), so size for that column.
export const chartW = (max = 640) => {
  const vw = document.documentElement.clientWidth || 1000, main = Math.min(1100, vw) - 32;
  return Math.round(Math.min(max, Math.max(300, (vw > 800 ? (main - 12) * 1.6 / 2.6 : main) - 30)));
};
export const narrow = () => (document.documentElement.clientWidth || 1000) <= 600;
export const color = slot => `var(--series-${slot || 0})`;
// Identity never rests on color alone (some viewers are red-green color blind):
// every bot also has its own line pattern and marker shape, every line is named
// at its end, and any player can be put in focus (everyone else turns gray).
// Family players can outnumber the palette, so they are gray until focused;
// a focused family player is a thick ink line with star markers.
export const MARKS = { 0: { shape: null, dash: "5 4" }, 1: { shape: "circle", dash: "" }, 2: { shape: "square", dash: "10 4" },
  3: { shape: "triangle", dash: "10 3 2 3" }, 4: { shape: "diamond", dash: "1.5 4" },
  5: { shape: "tri-down", dash: "14 3 2 3 2 3" }, 6: { shape: "plus", dash: "5 2" }, 7: { shape: "hex", dash: "2 2 8 2" } };  // whale, crystal ball, claude
export const isFocus = c => !!state.highlight && c.id === state.highlight;
export const isContext = c => state.highlight ? !isFocus(c) && !c.benchmark : c.color_slot == null;  // the S&P stays as the yardstick
export const colorOf = c => isContext(c) ? "var(--series-ctx)" : c.color_slot == null ? "var(--series-hl)" : color(c.color_slot);
export const markOf = c => isContext(c) ? { shape: null, dash: "" } : c.color_slot == null ? { shape: "star", dash: "" } : (MARKS[c.color_slot] || MARKS[0]);
export function shape(kind, x, y, r, fill) {
  const ring = { fill, stroke: "var(--surface-1)", "stroke-width": 1.5 };
  const poly = pts => svg("polygon", { ...ring, points: pts.map(([a, b]) => `${(x + a * r).toFixed(1)},${(y + b * r).toFixed(1)}`).join(" ") });
  if (kind === "circle") return svg("circle", { ...ring, cx: x, cy: y, r });
  if (kind === "square") return svg("rect", { ...ring, x: x - r * 0.9, y: y - r * 0.9, width: r * 1.8, height: r * 1.8 });
  if (kind === "triangle") return poly([[0, -1.15], [1.05, 0.75], [-1.05, 0.75]]);
  if (kind === "diamond") return poly([[0, -1.25], [1.1, 0], [0, 1.25], [-1.1, 0]]);
  if (kind === "hex") return poly([...Array(6)].map((_, i) => [Math.cos(Math.PI / 3 * i), Math.sin(Math.PI / 3 * i)]));
  if (kind === "tri-down") return poly([[0, 1.15], [1.05, -0.75], [-1.05, -0.75]]);
  if (kind === "plus") return poly([[-0.4, -1.2], [0.4, -1.2], [0.4, -0.4], [1.2, -0.4], [1.2, 0.4], [0.4, 0.4], [0.4, 1.2], [-0.4, 1.2], [-0.4, 0.4], [-1.2, 0.4], [-1.2, -0.4], [-0.4, -0.4]]);
  if (kind === "star") return poly([...Array(10)].map((_, i) => { const a = -Math.PI / 2 + i * Math.PI / 5, k = i % 2 ? 0.5 : 1.3; return [Math.cos(a) * k, Math.sin(a) * k]; }));
  return null;
}
// Legend key: a short stretch of the line with its pattern and marker.
export function key(c) {
  const m = markOf(c), col = colorOf(c);
  return svg("svg", { class: "key", viewBox: "0 0 30 12", width: 30, height: 12, "aria-hidden": "true" },
    svg("line", { x1: 1, x2: 29, y1: 6, y2: 6, stroke: col, "stroke-width": 2, "stroke-dasharray": m.dash, "stroke-linecap": m.dash.startsWith("1.5") ? "round" : "butt" }),
    m.shape ? shape(m.shape, 15, 6, 4, col) : null);
}
export const fmtDate = t => new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric" });
export const fmtDT = t => new Date(t).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

export async function getJSON(path) {
  const r = await fetch(path + (path.includes("?") ? "&" : "?") + "t=" + Date.now());
  if (!r.ok) throw new Error(path + " " + r.status);
  return r.json();
}


// ---------------------------------------------------------------- which race am I looking at?
// Plain names, dates on the button, one sentence of context. No menu: a finished practice run disappears once the
// real race starts, and with only one race left the switch hides itself.
export const raceShort = s => s.mode === "rehearsal" ? (s.id.startsWith("family") ? "League practice" : "Practice run")
  : s.mode === "family" ? "The League" : s.mode === "combined" ? s.name : (s.name.split(":")[0] || s.name);
export const nyDate = t => new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "America/New_York" });
export const raceDates = s => `${nyDate(s.start)} to ${nyDate(s.end)}`;
// Status from the visitor's clock, not the (possibly hours-old) data.
export const raceStatus = s => { const n = Date.now(); return n < new Date(s.start) ? "upcoming" : n > new Date(s.end) ? "finished" : "live"; };
export function raceAbout(s) {
  const start = nyDate(s.start);
  if (s.mode === "rehearsal") return raceStatus(s) === "finished"
    ? "The practice run is over. These were warm-up results; the real race started fresh."
    : "A two-week warm-up on real prices, so problems get fixed before the real race. Scores are thrown away and everyone restarts at $100,000 on " + nyDate(new Date(s.end).getTime() + 6e4) + ".";
  if (raceStatus(s) === "upcoming") return `The real race. Everyone starts with $100,000 of pretend money on ${start} and races until ${nyDate(s.end)}.`;
  const who = s.mode === "family" ? "player" : "bot";
  if (raceStatus(s) === "live") return `The real race, ${raceDates(s)}. Every ${who} started with $100,000 of pretend money.`;
  return `Final results of the race that ran ${raceDates(s)}.`;
}
export function visibleRaces(seasons) {
  const realStarted = seasons.some(s => s.mode !== "rehearsal" && raceStatus(s) !== "upcoming");
  return seasons.filter(s => !(s.mode === "rehearsal" && raceStatus(s) === "finished" && realStarted));
}
export function raceSwitch(races, current, onPick) {
  const wrap = el("div", { class: "race-switch" });
  if (races.length > 1) wrap.append(el("div", { class: "seg", role: "group", "aria-label": "Which race" },
    races.map(s => el("button", { type: "button", "aria-pressed": String(s.id === current.id), onclick: () => onPick(s.id) },
      el("b", {}, raceShort(s)), el("span", { class: "rs-dates" }, raceDates(s))))));
  const about = raceAbout(current), dated = about.includes(nyDate(current.end));   // say the dates once (opening-week rehearsal)
  wrap.append(el("p", { class: "rs-about" }, races.length > 1 ? "" : [el("b", {}, raceShort(current)), dated ? ". " : ` (${raceDates(current)}). `], about));
  return wrap;
}

// Phones: a wide table turns into one small card per row, each value labeled with its column name (see .stack in
// style.css). The labels are copied from the table's own header, as text.
export function stack(table) {
  const hs = [...table.querySelectorAll("thead th")].map(h => h.textContent.trim());
  for (const tr of table.querySelectorAll("tbody tr")) [...tr.children].forEach((td, i) => { if (hs[i] && !td.hasAttribute("colspan")) td.setAttribute("data-label", hs[i]); });
  table.classList.add("stack");
  return table;
}
export const kv = (k, v) => el("div", {}, el("small", {}, k), el("b", {}, v));

// ---------------------------------------------------------------- personalities
export const persona = c => (state.summary.personalities || {})[c.id];
export const avatar = c => persona(c) ? el("span", { class: "av", "aria-hidden": "true" }, persona(c).avatar) : null;
export function diaryLine(c) {
  const d = state.summary.diary, line = d && d.lines[c.id];
  return line ? el("p", { class: "diary" }, el("span", { class: "muted" }, `Diary, ${fmtDate(d.date + "T12:00:00")}: `), `"${line}"`) : null;
}

// ---------------------------------------------------------------- plain-English reasons
export const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
// Option symbols look like "NVDA 2026-01-16 C 150": show them as "NVDA call option, $150 strike, expires Jan 16".
export const optName = s => {
  const m = /^(\S+) (\d{4})-(\d{2})-(\d{2}) ([CP]) ([\d.]+)$/.exec(s);
  if (!m) return null;
  return `${m[1]} ${m[5] === "C" ? "call" : "put"} option, $${m[6]} strike, expires ${MONTHS[+m[3] - 1]} ${+m[4]}`;
};
export const symName = s => { const o = optName(s); if (o) return o; const i = (state.summary.symbols || {})[s]; return i ? `${i[0]} (${s})` : s; };
// Each strategy's own reason, in plain words: [bought (one), sold (one), bought (several), sold (several)].
// The ledger only records "entry", "exit" or "rebalance", so the why comes from what the bot is built to do.
export const REASONS = {
  moonshot: ["it's one of the hottest movers, the kind of bet that could multiply", "it cooled off, so the money moves to a hotter bet",
    "they're among the hottest movers right now", "they cooled off"],
  aggressive: ["it dropped sharply while its longer trend is still up, a swing-trade setup", "the bounce came (or the setup failed), so the swing trade is over",
    "they dropped sharply while their longer trends are still up", "the swing trades are over"],
  steady: ["it's among the strongest steady climbers right now", "its climb faded, so it stepped aside",
    "they're among the strongest steady climbers right now", "their climbs faded"],
  cautious: ["it's part of a spread-out mix, sized to keep the ride smooth", "the mix shifted to keep the ride smooth",
    "they're part of a spread-out mix, sized to keep the ride smooth", "the mix shifted to keep the ride smooth"],
  whale: ["company bosses have been buying big amounts of their own stock", "the insiders' buying is old news now, so it moved on",
    "company bosses have been buying big amounts of their own stock", "the insiders' buying is old news now"],
  claude: ["Claude chose it in its nightly plan", "Claude dropped it from its nightly plan",
    "Claude chose them in its nightly plan", "Claude dropped them from its nightly plan"],
  sp500: ["it buys the whole market once and holds", "the market fund is all it ever owns", "it buys the whole market once and holds", "the market fund is all it ever owns"],
  family: ["it's part of the player's recipe", "it's no longer in the player's recipe", "they're part of the player's recipe", "they're no longer in the player's recipe"],
  other: ["its rules picked it", "it no longer fits its rules", "its rules picked them", "they no longer fit its rules"],
};
export const stratOf = c => !c ? "other" : c.owner === "family" ? "family" : c.strategy;
// Crystal Ball's bets in plain words. "bet" is the side it took: "no" means it bet the question would NOT happen,
// so a win on "Team X wins" with bet "no" means Team X lost. Wins and losses say how much money moved.
export function betSide(x) {
  const q = `"${String(x.sym).replace(/\?\s*\(.*\)\s*$/, "?").trim()}"`;    // "Will it snow? (Above 2 in)" -> "Will it snow?"
  return x.bet === "no" ? `NO on ${q} (that it won't happen)` : x.bet === "yes" ? `YES on ${q} (that it will happen)` : `on ${q}`;
}
export function betWhy(x) {
  const r = (x.reason || "").toLowerCase(), g = x.gain || 0;
  if (r === "bold play") return `Bet ${usd(x.qty * x.price)} ${betSide(x)}, at ${Math.round(x.price * 100)}¢ a contract (the crowd's odds). If it's right, each contract pays $1.`;
  if (r === "settled: won") return el("span", {}, el("span", { class: "up" }, `Won ${usd(g)}`), `: it bet ${betSide(x)} and was right. Each contract paid $1.`);
  if (r === "settled: lost") return el("span", {}, el("span", { class: "down" }, `Lost ${usd(Math.abs(g))}`), `: it bet ${betSide(x)} and was wrong. Those contracts paid nothing.`);
  return x.reason || "";
}
export function why(x, c) {
  const r = (x.reason || "").toLowerCase(), buy = isBuy(x);
  const stop = r.match(/trailing stop (\d+)%/);
  if (stop) return `Safety net: ${x.sym} fell ${stop[1]}% from its high, so it sold.`;
  const pstop = r.match(/stop (\d+)% below purchase/);
  if (pstop) return `Safety net: ${x.sym} fell ${pstop[1]}% below what it paid, so it sold.`;
  const park = r.match(/parked in (\S+) after a stop/);
  if (park) return `Parked the money in ${park[1]} until the next rebalance.`;
  if (r === "bold play" || r.startsWith("settled")) return betWhy(x);
  const nm = symName(x.sym);
  const rs = REASONS[stratOf(c)] || REASONS.other, tw = c && (c.last_targets || {})[x.sym];
  const target = tw > 0.005 ? ` Target: ${Math.round(tw * 100)}% of the account.` : "";
  // Where a bot parks spare money (Aggressive's waiting fund, Whale Watcher's S&P 500 filler) and Moonshot's option
  // swaps need their own words: the bot's usual reason would be wrong for them. Read from the bot's real settings.
  const st = c && c.owner !== "family" ? ((state.summary.bots || {})[c.id] || {}).settings || {} : {};
  const spare = st.idle || st.fallback;
  if (spare && x.sym === spare && (r === "entry" || r === "exit")) {
    const what = st.idle ? "until the next sharp dip" : "because there isn't enough big insider buying to fill every slot";
    return buy ? `Bought ${nm}: spare money waits here ${what}.${target}` : `Sold ${nm}: it needed the spare money for a new pick.`;
  }
  if (r === "exit" && / /.test(x.sym) && c && c.strategy === "moonshot")
    return `Sold ${nm}: Moonshot swaps its call option for a fresh one on its strongest pick about a week before it expires (or drops it when nothing is climbing).`;
  // T-bills are where most bots keep money their rules don't put to work, not a pick (Dec 22: read "hottest mover").
  if (x.sym === "BIL" && (r === "entry" || r === "exit") && !["claude", "family", "sp500"].includes(stratOf(c)))
    return buy ? `Bought ${nm}: this is where it keeps money its rules aren't using, earning interest.${target}` : `Sold ${nm}: it needed that money for its picks.`;
  if (r === "entry") return `Bought ${nm}: ${rs[0]}.${target}`;
  if (r === "exit") return `Sold ${nm}: ${rs[1]}.`;
  if (r === "rebalance") return (buy ? `Added ${nm}: it had shrunk below its share of the mix.` : `Trimmed ${nm}: it had grown past its share of the mix.`) + target;
  if (r === "margin call") return `Forced sale of ${x.sym}: it borrowed too much and the account dropped (a margin call).`;
  if (r === "account wiped out") return "Account wiped out: everything was sold.";
  if (r.startsWith("expired worthless")) return `${x.sym} expired worth nothing.`;
  if (r.startsWith("expired")) return `${x.sym} expired and was settled for its value.`;
  return x.reason || "";
}

// ---------------------------------------------------------------- learn it in 10 seconds
export const GLOSSARY = {
  "option": "A contract that gives the right to buy (a call) or sell (a put) a stock at a set price before a set date. Small cost, big leverage: it can multiply or go to zero.",
  "ETF": "Exchange-traded fund: one ticker that holds a basket of many stocks or bonds, traded like a single stock.",
  "leveraged ETF": "A fund built to move 2 or 3 times the daily move of an index. Great in steady trends, painful in choppy markets.",
  "T-bills": "Short-term US government IOUs. The closest thing to cash that still earns interest.",
  "volatility": "How much something bounces around. Higher volatility means bigger swings both ways.",
  "after tax": "What the bot would keep if it sold everything today and paid the tax. Short-term gains are taxed like a paycheck, so this is the number that counts.",
  "tax owed": "The income tax due on gains if everything were sold today.",
  "goal": "The amount each bot is trying to reach by the final bell. Most goals are wildly ambitious on purpose.",
  "benchmark": "The S&P 500 bot just buys the market once and holds. If a bot can't beat that, all its trading isn't helping.",
  "safety net": "A stop-loss: an automatic sale when something falls a set percent from its highest price, to limit the damage.",
  "leverage": "Investing borrowed money on top of your own. Gains and losses both get bigger.",
  "margin call": "When an account that borrowed money drops too far, the broker forces a sale to cover the loan.",
  "backtest": "Running a strategy on past prices to see how it would have done. Useful, but the past never repeats exactly.",
  "S&P 500": "An index of 500 big US companies. Buying it is the simplest way to invest in the whole market.",
  "insider buying": "When a company's own executives buy its stock with their own money. They must report it publicly within 2 business days.",
  "momentum": "How fast something has been climbing lately. Momentum bots buy the strongest climbers, betting the climb keeps going for a while.",
  "trend line": "The average price over a long stretch, like the last 150 days. Above it, the long trend is up; below it, down.",
  "RSI": "Relative strength index: a 0 to 100 gauge of how hard something rose or fell over the last few days. Under 10 means a sharp drop.",
  "prediction market": "A market on a yes-or-no question, like 'Will it snow in Chicago on Friday?'. A contract pays $1 if the answer is yes, so its price is the crowd's guess at the odds.",
};
export function term(word, label = word, cls = "") {
  return el("button", { class: "term " + cls, type: "button", "aria-label": `What does ${word} mean?`, onclick: e => {
    e.stopPropagation();
    const g = document.getElementById("gloss"), r = e.currentTarget.getBoundingClientRect();
    g.replaceChildren(el("strong", {}, word.charAt(0).toUpperCase() + word.slice(1)), el("p", {}, GLOSSARY[word]));
    g.hidden = false;
    g.style.left = Math.max(8, Math.min(window.innerWidth - g.offsetWidth - 8, r.left)) + "px";
    g.style.top = (r.bottom + window.scrollY + 6) + "px";
  } }, label);
}

// Ledger rows say "BUY"/"SELL" (stocks, options) or "buy"/"settle" (prediction bets), always with a positive qty.
export const isBuy = t => String(t.side || "").toLowerCase() === "buy";

export const symInfo = s => (state.summary.symbols || {})[s];
export const SEG = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)", "var(--series-5)", "var(--series-6)", "var(--series-7)", "var(--series-8)"];
