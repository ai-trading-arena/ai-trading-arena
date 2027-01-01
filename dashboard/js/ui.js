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
// Ledger prices keep 10 decimals: round here; under $1 show 3 significant digits, not "$0.00".
export const usdPx = v => !v || Math.abs(v) >= 1 ? usd(v || 0, 2) : (v < 0 ? "-$" : "$") + Math.abs(v).toPrecision(3);
export const usdK = v => Math.abs(v) >= 1e6 ? usd(v / 1e6, 2) + "M" : Math.abs(v) >= 1e4 ? usd(v / 1e3, 0) + "K" : usd(v);
export const pct = (v, d = 1) => Math.abs(v) < 0.5 * 10 ** -(d + 2) ? (0).toFixed(d) + "%" : (v > 0 ? "+" : "") + (v * 100).toFixed(d) + "%";
// Race lanes: one decimal, rounded normally, but $99,984 rounds down to "$99.9K", not "$100K".
export const laneK = (v, start = 100000) => {
  if (Math.abs(v) < 1e4 || Math.abs(v) >= 1e6) return usdK(v);
  const k = (v < start && Math.round(v / 100) * 100 >= start ? Math.floor(v / 100) : Math.round(v / 100)) / 10;
  return usd(k, k % 1 ? 1 : 0) + "K";
};
// A dollar change with its sign; .up/.down add the ▲/▼ (style.css).
// Up/down color class: "up" at zero or above, "down" below; with `eps`, anything closer to zero than that is `flat`.
// A scrolling table: `heads` are header texts (or ready <th> elements), `body` is a <tbody> or a list of rows.
export const table = (heads, body, cls) => el("div", { class: "scroll" }, el("table", cls ? { class: cls } : {},
  el("thead", {}, el("tr", {}, ...heads.map(h => typeof h === "string" ? el("th", {}, h) : h))),
  body instanceof Node ? body : el("tbody", {}, body)));
export const tone = (v, eps = 0, flat = "") => eps && Math.abs(v) < eps ? flat : v >= 0 ? "up" : "down";
export const chg = (v, d = 0) => el("span", { class: tone(v, 0.5) }, (v >= 0.5 ? "+" : "") + usd(v, d));
// A gap in dollars against the S&P 500, never "-$0".
// A League player's gap to the S&P 500 since the player's own first day (sp_base, Dec 25), in dollars.
export const vsSpFair = (c, bench) => c.after_tax - (c.sp_base ? c.after_tax / (1 + (c.return_pct || 0)) * bench.after_tax / c.sp_base : bench.after_tax);
// A recipe's plain words with fund codes swapped for names ("SPY" -> "S&P 500 fund").
// League tier 2 (Dec 29): each spread as one plain line, the risk reversal pairing and LEAPS loans, written by
// arena/site.py (tier2_summary). Nothing for an account without them.
export function tier2Lines(c, cls = "fam-tier2") {
  const rows = [...(c.spreads || []).map(s => s.text), ...(c.risk_reversal || []), ...(c.leaps || []).map(x => x.text)];
  return rows.length ? el("ul", { class: cls + " small", "aria-label": "Spreads and LEAPS" }, rows.map(r => el("li", {}, recipeWords(r)))) : null;
}
export const recipeWords = t => (t || "").replace(/\b[A-Z][A-Z0-9-]{1,7}\b/g, w => (state.summary.symbols || {})[w] ? state.summary.symbols[w][0] : w);
// A League player's intro message (reports/league_profiles.json): lines, "" between paragraphs, **bold** and *italic*
// only. Built from text nodes, never HTML, so the file can't inject markup.
const richText = t => t.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/).filter(Boolean).map(x =>
  x.startsWith("**") && x.endsWith("**") ? el("b", {}, x.slice(2, -2)) : x.length > 2 && x.startsWith("*") && x.endsWith("*") ? el("i", {}, x.slice(1, -1)) : x);
export function richLines(lines) {
  const paras = [[]];
  for (const l of lines || []) l === "" ? paras.push([]) : paras[paras.length - 1].push(l);
  return paras.filter(p => p.length).map(p => el("p", {}, p.flatMap((l, i) => i ? [el("br"), ...richText(l)] : richText(l))));
}
export const vsSP = d => Math.abs(d) < 0.5 ? "about even with the S&P 500" : `${d > 0 ? "+" : "-"}${usdK(Math.abs(d))} vs S&P`;
// Tiny changes get two decimals, so a near-tie doesn't read "0.0%" for everyone.
export const pctFine = v => pct(v, Math.abs(v) < 0.01 ? 2 : 1);
// SVG charts are drawn at their on-screen width (the wider .bot-grid column above 800px), so 11px text stays 11px.
export const chartW = (max = 640) => {
  const vw = document.documentElement.clientWidth || 1000, main = Math.min(1100, vw) - 32;
  return Math.round(Math.min(max, Math.max(300, (vw > 800 ? (main - 12) * 1.6 / 2.6 : main) - 30)));
};
export const narrow = () => (document.documentElement.clientWidth || 1000) <= 600;
export const color = slot => `var(--series-${slot || 0})`;
// Never color alone: each bot has its own dash and marker, lines are named at their end, and the chart can focus
// one player (others gray). Family players are gray until focused (then ink with stars).
export const MARKS = { 0: { shape: null, dash: "5 4" }, 1: { shape: "circle", dash: "" }, 2: { shape: "square", dash: "10 4" },
  3: { shape: "triangle", dash: "10 3 2 3" }, 4: { shape: "diamond", dash: "1.5 4" },
  5: { shape: "tri-down", dash: "14 3 2 3 2 3" }, 6: { shape: "plus", dash: "5 2" }, 7: { shape: "hex", dash: "2 2 8 2" },
  9: { shape: "star", dash: "8 2 1.5 2" }, 10: { shape: "circle", dash: "6 2 1.5 2" },
  11: { shape: "triangle", dash: "3 2 3 6" } };
// League players' race slots: 8 distinct colors and markers (U4: slot 8 is the alert red, so the 8th player gets 9).
export const LEAGUE_SLOTS = [1, 2, 3, 4, 5, 6, 7, 9, 10, 11];  // a 9th player (Dec 29) gets cyan, a 10th crimson, not a repeat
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
// A bot's own look, whatever the line chart focuses (P2-2: after Replay racers turned gray).
export const ownColor = c => c.color_slot == null ? (isFocus(c) ? "var(--series-hl)" : "var(--series-ctx)") : color(c.color_slot);
export const ownMark = c => c.color_slot == null ? (isFocus(c) ? { shape: "star", dash: "" } : { shape: null, dash: "" }) : (MARKS[c.color_slot] || MARKS[0]);
// Legend key: a bit of line with its pattern and marker; focus = true gives the line chart's focus/gray look.
export function key(c, focus = false) {
  const m = focus ? markOf(c) : ownMark(c), col = focus ? colorOf(c) : ownColor(c);
  return svg("svg", { class: "key", viewBox: "0 0 30 12", width: 30, height: 12, "aria-hidden": "true" },
    svg("line", { x1: 1, x2: 29, y1: 6, y2: 6, stroke: col, "stroke-width": 2, "stroke-dasharray": m.dash, "stroke-linecap": m.dash.startsWith("1.5") ? "round" : "butt" }),
    m.shape ? shape(m.shape, 15, 6, 4, col) : null);
}
// Every time is New York time labeled "ET" (P1-3). A bare day ("2026-12-22", or "...T12:00:00") reads as-is anywhere.
export const NY = "America/New_York";
const dayOnly = t => typeof t === "string" && /^\d{4}-\d{2}-\d{2}(T12:00:00)?$/.test(t);
// One Intl formatter per format, made once (perf review: a new one per call cost ~1.3 ms).
const FMT = {}, fmt = (o, tz, loc = "en-US") => { const k = loc + tz + JSON.stringify(o); return FMT[k] || (FMT[k] = new Intl.DateTimeFormat(loc, { ...o, timeZone: tz })); };
const fmtIn = (t, o) => dayOnly(t) ? fmt(o, "UTC").format(new Date(t.slice(0, 10) + "T12:00:00Z")) : fmt(o, NY).format(new Date(t));
export const fmtDate = (t, o = { month: "short", day: "numeric" }) => fmtIn(t, o);
export const fmtWDay = t => fmtIn(t, { weekday: "short", month: "short", day: "numeric" });   // "Tue, Dec 22"
export const fmtDT = t => fmtIn(t, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) + " ET";
export const nyDay = t => fmt({}, NY, "en-CA").format(new Date(t));   // "2026-12-22", for comparing days
export const nyToday = () => nyDay(Date.now());
// A New York calendar day as a whole number (days since 1970), for counting days between dates.
export const nyDayNum = t => { const [y, m, d] = nyDay(t).split("-"); return Date.UTC(+y, m - 1, +d) / 864e5; };
// A stable number for today plus a key: picks the same daily line (or quiz) all day, a fresh one tomorrow.
export const dayHash = (k = "") => [...nyToday() + k].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7);

export async function getJSON(path) {
  const r = await fetch(path + (path.includes("?") ? "&" : "?") + "t=" + Date.now());
  if (!r.ok) throw new Error(path + " " + r.status);
  return r.json();
}


// ---------------------------------------------------------------- which race am I looking at?
// Plain names, dates, one sentence. A finished practice run disappears once the real race starts.
export const raceShort = s => s.mode === "rehearsal" ? (s.id.startsWith("family") ? "League practice" : "Practice run")
  : s.mode === "family" ? "The League" : s.mode === "combined" ? s.name : (s.name.split(":")[0] || s.name);
export const nyDate = t => fmtDate(t);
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

// Phones: a wide table becomes one card per row, each value labeled from the header (.stack in style.css).
export function stack(table) {
  const hs = [...table.querySelectorAll("thead th")].map(h => h.textContent.trim());
  for (const tr of table.querySelectorAll("tbody tr")) [...tr.children].forEach((td, i) => { if (hs[i] && !td.hasAttribute("colspan")) td.setAttribute("data-label", hs[i]); });
  table.classList.add("stack");
  return table;
}

// ---------------------------------------------------------------- personalities
export const persona = c => (state.summary.personalities || {})[c.id];
// A League player's avatar is the emblem from their own intro (L0); a bot's comes from its personality.
export const avatar = c => c.profile && c.profile.emblem ? el("span", { class: "av", "aria-hidden": "true" }, c.profile.emblem)
  : persona(c) ? el("span", { class: "av", "aria-hidden": "true" }, persona(c).avatar) : null;
export function diaryLine(c) {
  const d = state.summary.diary, line = d && d.lines[c.id];
  return line ? el("p", { class: "diary" }, el("span", { class: "muted" }, `Diary, ${fmtDate(d.date + "T12:00:00")}: `), `"${line}"`) : null;
}

// ---------------------------------------------------------------- plain-English reasons
export const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
// Option symbols look like "NVDA 2026-01-16 C 150": show them as "NVDA call option, $150, ends Jan 16".
export const optName = s => {
  const m = /^(\S+) (\d{4})-(\d{2})-(\d{2}) ([CP]) ([\d.]+)$/.exec(s);
  if (!m) return null;
  return `${m[1]} ${m[5] === "C" ? "call" : "put"} option, $${m[6]}, ends ${MONTHS[+m[3] - 1]} ${+m[4]}`;
};
export const optShort = s => optName(s) ? s.split(" ")[0] + " option" : s;   // "NUGT option", for tight spots
export const symName = s => { const o = optName(s); if (o) return o; const i = (state.summary.symbols || {})[s]; return i ? `${i[0]} (${s})` : s; };
// Why, from what each bot is built to do (the ledger says only entry/exit/rebalance): [buy 1, sell 1, buy n, sell n].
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
// Crystal Ball's bets in plain words. bet "no" means it bet it would NOT happen (a win on "X wins" means X lost).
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
// A move's own note from the site build (Moonshot's options bet size and why, P-20261222-2) follows its reason.
export function why(x, c) {
  const w = whyText(x, c);
  return x.note ? (typeof w === "string" ? `${w} ${x.note}` : el("span", {}, w, " ", x.note)) : w;
}
function whyText(x, c) {
  const r = (x.reason || "").toLowerCase(), buy = isBuy(x);
  if (isPayout(x) && +x.qty < 0) return `Paid ${usd(Math.abs(x.amount != null ? x.amount : x.qty * x.price), 2)} to the lender: a short owes every payout ${x.sym} makes (${usdPx(x.price)} a share on ${qtyText(-x.qty)} borrowed shares).`;
  if (isPayout(x)) return `Fund payout: ${usd(x.amount != null ? x.amount : x.qty * x.price, 2)} from ${x.sym} (${usdPx(x.price)} a share on ${qtyText(x.qty)} shares it held).`;
  // League shorts (owner decision Dec 24): sold borrowed shares, later bought back.
  const sstop = r.match(/short stop (\d+)% above (its low|where it sold)/);
  if (sstop) return `Safety net: ${x.sym} rose ${sstop[1]}% above ${sstop[2] === "its low" ? "its low" : "where it sold short"}, so it bought the shares back.`;
  if (r === "short") return `Sold ${symName(x.sym)} short: it borrowed shares and sold them, betting the price falls. It owes the shares back.`;
  if (r === "short more") return `Sold more ${symName(x.sym)} short, back to its share of the mix.`;
  if (r === "cover") return `Bought back ${symName(x.sym)} to close its short${x.gain != null ? (x.gain >= 0 ? `, a gain of ${usd(x.gain)}` : `, a loss of ${usd(-x.gain)}`) : ""}.`;
  if (r === "cover some") return `Bought back some ${symName(x.sym)} to shrink its short to its share of the mix.`;
  if (r === "sold to pay for an option in cash") return `Sold some ${symName(x.sym)}: options are paid in cash, never with borrowed money.`;
  if (r === "margin call" && String(x.side).toUpperCase() === "COVER") return `Forced buy-back of ${x.sym}: the short rose too far for the account (a margin call).`;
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
  // Spare-money parking (from the bot's settings) and Moonshot's option swaps need their own words.
  const st = c && c.owner !== "family" ? ((state.summary.bots || {})[c.id] || {}).settings || {} : {};
  const spare = st.idle || st.fallback;
  if (spare && x.sym === spare && (r === "entry" || r === "exit")) {
    const what = st.idle ? "until the next sharp dip" : "because there isn't enough big insider buying to fill every slot";
    return buy ? `Bought ${nm}: spare money waits here ${what}.${target}` : `Sold ${nm}: it needed the spare money for a new pick.`;
  }
  if (r === "exit" && / /.test(x.sym) && c && c.strategy === "moonshot")
    return `Sold ${nm}: Moonshot swaps its call option for a fresh one on its strongest pick about a week before it expires (or drops it when nothing is climbing).`;
  // T-bills hold money a bot's rules aren't using: not a pick.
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
  "short": "Selling borrowed shares, betting the price falls, then buying them back later. If the price rises instead, the loss has no limit.",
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

// Ledger sides: "BUY"/"SELL", "SHORT"/"COVER" (League shorts) or "buy"/"settle" (bets); qty is positive except on a
// payout a short owes. A cover is a buy.
export const isBuy = t => ["buy", "cover"].includes(String(t.side || "").toLowerCase());
// A cash payout (dividend) row: side "DIVIDEND", qty = shares held, price = dollars per share, amount = cash received.
export const isPayout = t => String(t.side || "").toUpperCase() === "DIVIDEND";
const qtyText = q => (+q).toLocaleString("en-US", { maximumFractionDigits: 2 });

export const symInfo = s => (state.summary.symbols || {})[s];
export const SEG = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)", "var(--series-5)", "var(--series-6)", "var(--series-7)", "var(--series-8)"];

// Season 1 bots that aren't in the practice run (Jan 1: Distortion), for the practice views: the race, the chart
// legend, latest moves. Marked pending, with the day they join. Empty for any other race.
export function newForSeason1(s) {
  if (!s || s.mode !== "rehearsal" || String(s.id).startsWith("family")) return [];
  const s1 = (state.summary.seasons || []).find(x => x.mode === "official");
  if (!s1) return [];
  return s1.competitors.filter(c => !c.benchmark && !c.pending && !s.competitors.some(x => x.id === c.id))
    .map(c => ({ ...c, started: false, pending: `New for Season 1: joins at the opening bell, ${fmtDate(s1.start)}` }));
}
