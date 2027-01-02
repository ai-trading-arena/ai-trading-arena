/* The Leaderboard tab: race picker, cards, hero, insights, weeks, moves, detail, report,
   headline strip (rivals live in rivals.js), missed-update banner, final results. */
import { tone, NY, REASONS, avatar, newForSeason1, color, diaryLine, el, fmtDT, fmtDate, getJSON, isPayout, key, narrow, nyDate, nyDay, nyDayNum, nyToday, pct, pctFine, persona, raceShort, raceSwitch, recipeWords, richLines, state, stratOf, symName, term, tier2Lines, usd, usdK, vsSP, vsSpFair, why } from "./ui.js";
import { drawCurve, setHighlight, sparkline } from "./charts.js";
import { showTab } from "./router.js";
import { CUPS, cupFor, cupKey, cupSeason, joining, renderCupHero, rivalBest, rivalsNow } from "./cup.js";
// First visit: a three-step intro, dismissible, remembered on this device only.
export function renderIntro() {
  const box = document.getElementById("intro");
  let seen = false;
  try { seen = localStorage.getItem("arena-intro-seen") === "1"; } catch { /* private mode: show it */ }
  if (seen) return;
  box.hidden = false;
  box.replaceChildren(el("button", { class: "q-close", "aria-label": "Close the intro", onclick: () => { box.hidden = true; try { localStorage.setItem("arena-intro-seen", "1"); } catch { /* ignore */ } } }, "✕"),
    el("h2", { class: "intro-h" }, "New here? The arena in 10 seconds"),
    // Short on purpose (UX review, Dec 23): three one-line facts, so the leader's dollar number stays on the first screen.
    el("ul", { class: "intro-list" }, el("li", {}, el("b", {}, "Pretend money, real prices: "), "every bot gets $100,000 of fake money."),
      el("li", {}, el("b", {}, "Three teams, one cup: "), "our bots race two rival AI arenas, bucket by bucket."),
      el("li", {}, el("b", {}, "The bar to beat: "), "the S&P 500. Tap any bot to see why it trades.")));
}

// Market-hours banner (P-20261224-1): on holidays, half days and weekends the stock bots' numbers freeze while
// Crystal Ball and crypto keep moving. Decided with the visitor's clock in New York time from the calendar the
// site carries (summary.market_day), so it stays right when the data is hours old.
export function renderMarketDay() {
  const box = document.getElementById("market-day"), m = state.summary.market_day;
  const text = m ? marketDayText(m, new Date()) : "";
  box.hidden = !text;
  box.textContent = text;
}

// Crystal Ball on a closed stock-market day (owner approved, Control room P-20261226-2): stocks freeze while its game
// bets keep settling, so its card says so, with its biggest win or loss of the day (New York date, visitor's clock).
export function crystalClosedLine(m, moves, now) {
  const text = m ? marketDayText(m, now) : "";
  if (!text.startsWith("Stock market closed")) return "";
  const day = nyDay(now);
  const big = (moves || []).filter(x => x.bot === "crystal" && x.side === "settle" && typeof x.gain === "number" && nyDay(x.time) === day)
    .sort((a, b) => Math.abs(b.gain) - Math.abs(a.gain))[0];
  const tail = big ? ` Biggest today: ${big.gain >= 0 ? "won" : "lost"} ${usd(Math.abs(big.gain))} on "${big.sym}".` : "";
  return "Markets closed today; Crystal Ball's bets on games still settle." + tail;
}

export function marketDayText(m, now) {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", { timeZone: NY, year: "numeric", month: "2-digit",
    day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(now).map(x => [x.type, x.value]));
  const day = `${p.year}-${p.month}-${p.day}`, mins = +p.hour * 60 + +p.minute;
  if (!m.until || day > m.until) return "";   // calendar too old to trust: say nothing rather than guess
  const closed = m.closed || {}, half = m.half || {}, also = " Crystal Ball and crypto still trade.";
  if (closed[day]) return `Stock market closed today (${closed[day]}).` + also;
  let d = new Date(day + "T12:00:00Z");
  if (d.getUTCDay() === 0 || d.getUTCDay() === 6) {
    do d = new Date(d.getTime() + 864e5); while (d.getUTCDay() === 0 || d.getUTCDay() === 6 || closed[d.toISOString().slice(0, 10)]);
    return `Stock market closed for the weekend. It opens ${d.toLocaleDateString("en-US", { weekday: "long", timeZone: "UTC" })} at 9:30 AM ET.` + also;
  }
  if (half[day]) {
    const [h, mi] = half[day].split(":").map(Number);
    const at = `${h > 12 ? h - 12 : h}${mi ? ":" + String(mi).padStart(2, "0") : ""} ${h >= 12 ? "PM" : "AM"} ET`;
    return mins < h * 60 + mi ? `Half day: the stock market closes at ${at} today.` : `Half day: the stock market closed at ${at} today.` + also;
  }
  return "";
}

export async function selectSeason(id) {
  state.season = state.summary.seasons.find(s => s.id === id);
  document.getElementById("season-switch").replaceChildren(raceSwitch(state.races || [state.season], state.season, selectSeason));
  renderMeta();
  renderRecap();
  renderHero();
  renderInsights();
  renderCards();
  renderWeeks();
  renderAwardRace();
  renderMoves();
  renderReport();
  const comps = state.season.competitors.filter(c => c.started);
  await Promise.all(comps.map(async c => {
    const key = id + "/" + c.id;
    if (!state.details[key]) {
      try { state.details[key] = await getJSON(`data/${c.detail || id + "/" + c.id + ".json"}`); } catch { state.details[key] = { curve: [], trades: [] }; }
    }
  }));
  if (state.season.id === id) renderMoves();   // each bot's own file goes further back than the summary
  // Phones: lines bunch together on a small chart, so open focused on the leader (the S&P 500 always stays in color).
  // The Focus on menu switches to anyone, or back to everyone; a visitor's own choice is kept.
  if (narrow() && !state.userFocus) {
    const lead = comps.filter(c => !c.benchmark && !c.pending).sort((a, b) => b.after_tax - a.after_tax)[0];
    state.highlight = lead && comps.length > 3 ? lead.id : "";
    renderCards();
  }
  drawCurve();
}

// ---------------------------------------------------------------- season + cards
export function renderMeta() {
  const s = state.season;
  const start = new Date(s.start), end = new Date(s.end), now = new Date();
  // Count calendar days in New York time, starting at Day 1 on the first day of the race.
  const total = nyDayNum(end) - nyDayNum(start) + 1, done = Math.max(1, Math.min(total, nyDayNum(now) - nyDayNum(start) + 1));
  const bits = [
    el("span", {}, s.status === "upcoming" ? (d => d <= 1 ? "Starts tomorrow" : `Starts in ${d} days`)(Math.ceil((start - now) / 864e5)) : s.status === "live" ? `Day ${done} of ${total}` : "Finished"),
    el("span", {}, "Starting cash ", usd(s.starting_cash)),
  ];
  document.getElementById("season-meta").replaceChildren(...bits);
  const banner = document.getElementById("banner");
  banner.hidden = true;   // the race switch explains the practice run now
  banner.textContent = "Practice run: the bots are trading at live prices to shake out bugs. Everything resets to $100,000 at the opening bell on Jan 4.";
}

export function renderCards() {
  if (!state.season.competitors.some(c => c.started)) return renderLineup();
  const s = state.season, comps = [...s.competitors].filter(c => !c.pending).sort((a, b) => b.after_tax - a.after_tax);
  const bench = comps.find(c => c.benchmark), grouped = cupSeason(s);
  // Bots still in research get their own cards at the end, unranked.
  const pendingCards = s.competitors.filter(c => c.pending).map(c =>
    el("div", { class: "card pending" },
      el("div", { class: "name" }, key(c), c.name),
      el("div", { class: "chips" }, el("span", { class: "chip" }, "Joins Jan 4")),
      el("div", { class: "value muted" }, "$100,000 start"),
      c.goal ? el("div", { class: "goal" }, `Goal ${usdK(c.goal)}`) : null,
      el("p", { class: "muted pend" }, c.pending)));
  const data = rivalsNow() || {};
  const card = (c, i) => {
    const vsBench = bench && !c.benchmark && bench.started ? c.after_tax - bench.after_tax : null;
    const chips = [];
    if (c.locked_in) chips.push("🔒 Goal banked, playing with the extra");
    if (c.margin_calls) chips.push(`⚠️ ${c.margin_calls} margin call${c.margin_calls > 1 ? "s" : ""}`);
    if (c.benchmark) chips.push("benchmark");
    const rb = grouped && c.bucket ? rivalBest(c, data, s) : null, gap = rb ? c.after_tax - rb.e.at : 0;
    return el("button", { class: "card" + (c.id === state.highlight ? " hl" : ""), onclick: () => { setHighlight(c.id === state.highlight ? "" : c.id); openQuick(c); } },
      c.started && !grouped ? el("span", { class: "rank" }, "#" + (i + 1)) : null,
      el("div", { class: "name" }, key(c), avatar(c), el("span", { class: "nm" }, shortName(c))),
      persona(c) ? el("div", { class: "tagline muted" }, persona(c).tagline) : null,
      el("div", { class: "value" }, usd(c.after_tax)),
      el("div", { class: "chg " + tone(c.return_pct || 0, 0.00005, "flat") }, `${pctFine(c.return_pct || 0)} `, term("after tax"),
        vsBench !== null ? el("span", { class: "muted" }, ` · ${vsSP(vsBench)}`) : null),
      rb ? el("div", { class: "vs-rival small" }, `vs ${rb.t.name}'s best (${rb.e.bot}): `,
        el("b", { class: tone(gap, 0.5) }, Math.abs(gap) < 0.5 ? "even" : (gap > 0 ? "+" : "-") + usdK(Math.abs(gap)))) : null,
      grouped ? quietGoal(c) : goalBlock(c),
      grouped ? null : oddsBar(c),
      diaryLine(c),
      c.id === "crystal" ? (t => t ? el("p", { class: "small cb-closed" }, t) : null)(crystalClosedLine(state.summary.market_day, (state.summary.moves || {})[s.id], new Date())) : null,
      sparkline(c),
      chips.length ? el("div", { class: "chips" }, chips.map(t => t === "benchmark" ? term("benchmark", "Benchmark", "chip") : el("span", { class: "chip" }, t))) : null);
  };
  const box = document.getElementById("cards");
  box.classList.toggle("grouped", grouped);
  if (!grouped) return box.replaceChildren(...comps.map(card), ...pendingCards);
  // The cup's line-up (Dec 29): our bots by the cup they race in, then the house bots, then the yardstick.
  const cup = cupFor(data, s), groups = [], soon = joining(s);
  for (const k of ["moonshot", "real_money", "active_alpha", "prediction"]) {
    const list = comps.filter(c => !c.benchmark && c.bucket && cupKey(c, cup) === k), later = soon.filter(c => c.bucket === k);
    if (list.length || later.length) groups.push([`${CUPS[k].emoji} ${CUPS[k].title} (${CUPS[k].pts} pt${CUPS[k].pts > 1 ? "s" : ""})`, CUPS[k].how, list,
      later.map(c => el("div", { class: "card pending soon" }, el("div", { class: "name" }, key(c), avatar(c), el("span", { class: "nm" }, shortName(c))),
        persona(c) ? el("div", { class: "tagline muted" }, persona(c).tagline) : null,
        el("div", { class: "chips" }, el("span", { class: "chip" }, `Joins at the opening bell, ${c.joins}`)),
        el("p", { class: "muted pend" }, "New for Season 1, so it isn't in the practice run.")))]);
  }
  const team = state.summary.team_name || "Our team";
  // House bots and the yardstick (owner, Dec 29: keep them compact): one line each, below the cup groups.
  const house = [...comps.filter(c => !c.benchmark && !c.bucket), ...s.competitors.filter(c => c.pending), ...(bench ? [bench] : [])];
  const line = c => el("li", {}, el("button", { class: "house-row" + (c.id === state.highlight ? " hl" : ""), onclick: () => { setHighlight(c.id === state.highlight ? "" : c.id); openQuick(c); } },
    key(c), el("span", { class: "hr-name" }, avatar(c), shortName(c), c.benchmark ? el("span", { class: "chip" }, "the yardstick") : c.pending ? el("span", { class: "chip" }, "joins Jan 4") : null),
    el("span", { class: "hr-v" }, c.pending ? "$100,000" : usd(c.after_tax)),
    c.pending ? el("span", { class: "hr-c muted" }, "in research") : el("span", { class: "hr-c " + tone(c.return_pct || 0, 0.00005) }, pctFine(c.return_pct || 0)),
    el("span", { class: "hr-s muted small" }, c.benchmark ? "Buys and holds. Every bot is measured against it." : c.pending ? "" : bench && bench.started ? vsSP(c.after_tax - bench.after_tax) : "")));
  const houseBox = house.length ? el("section", { class: "cgroup house", "aria-label": "Not in the cup" }, el("h3", {}, "Not in the cup: house bots and the yardstick"),
    el("p", { class: "muted small" }, "They race on this site only. Tap one for its profile."), el("ul", { class: "house-list" }, house.map(line))) : null;
  // Two cups to a row on wide screens, two card slots each (css-leaderboard.css), so every card is the same width.
  box.replaceChildren(el("h2", { class: "cards-h" }, `${team}'s bots, by cup`), ...groups.map(([h, sub, list, extra]) => {
    const n = list.length + (extra || []).length;
    // A cup with 3 or 4 bots (Moonshot takes Crystal Ball while the Prediction Cup is off) gets the whole row.
    return el("section", { class: "cgroup" + (n > 2 ? " wide" : ""), style: `--n:${n}`, "aria-label": h }, el("h3", {}, h), el("p", { class: "muted small" }, sub),
      el("div", { class: "cgroup-cards" }, ...list.map(card), ...(extra || [])));
  }), houseBox);
}
function goalBlock(c) {
  return c.goal ? el("div", { class: "goal" },
    `Goal ${usdK(c.goal)} · ${Math.round((c.progress || 0) * 100)}% of the way`,
    el("div", { class: "bar", role: "progressbar", "aria-valuenow": Math.round((c.progress || 0) * 100), "aria-valuemin": 0, "aria-valuemax": 100 },
      el("span", { style: `width:${Math.min(100, (c.progress || 0) * 100)}%;background:${c.color_slot == null ? "var(--series-hl)" : color(c.color_slot)}` })))
    : el("div", { class: "goal" }, c.benchmark ? "Buys the S&P 500 and holds. The bar to beat." : c.owner === "family" ? "League player's own portfolio"
      : c.strategy === "claude" && state.summary.claude_pick ? "Claude decides each night. Tap to read why." : "No goal: just trying to beat the S&P 500.");
}
// In the cup the S&P 500 and the rivals come first; each bot's own goal stays, in one quiet line.
function quietGoal(c) {
  if (c.benchmark) return null;
  if (!c.goal) return el("div", { class: "goal quiet" }, c.strategy === "claude" && state.summary.claude_pick ? "Claude decides each night. Tap to read why." : "Own goal: beat the S&P 500.");
  const o = c.strategy === "crystal" ? null : goalOdds(c);
  return el("div", { class: "goal quiet" }, `Own goal ${usdK(c.goal)}: ${Math.round((c.progress || 0) * 100)}% of the way`,
    o ? ` · ${o.p < 0.005 ? "under 1%" : Math.round(o.p * 100) + "%"} odds` : "");
}

// Before a race starts every card would read "$100,000 · 0.00%" (UX review P2-7): one compact line-up instead.
function renderLineup() {
  const s = state.season, rows = [...s.competitors].sort((a, b) => (a.benchmark - b.benchmark) || (!!a.pending - !!b.pending));
  const odds = c => {
    if (c.pending) return "Still in research";
    if (c.benchmark) return "The yardstick: buys and holds";
    if (c.strategy === "crystal") return `Goal ${usdK(c.goal)} · odds too new to measure`;
    const o = goalOdds(c);
    return c.goal ? `Goal ${usdK(c.goal)}` + (o ? ` · ${o.p < 0.005 ? "under 1%" : Math.round(o.p * 100) + "%"} odds from history` : "") : "Goal: beat the S&P 500";
  };
  document.getElementById("cards").replaceChildren(el("section", { class: "panel lineup" },
    el("h2", {}, `The line-up: everyone starts at $100,000 on ${nyDate(s.start)}`),
    el("ul", { class: "lineup-list" }, rows.map(c => el("li", {}, el("button", { class: "lineup-row", onclick: () => openQuick(c) },
      key(c), el("span", { class: "lu-name" }, `${avatarText(c)} ${shortName(c)}`), el("span", { class: "muted small" }, odds(c))))))));
}

// ---------------------------------------------------------------- report + health
export function renderReport() {
  const r = state.summary.report, box = document.getElementById("report");
  if (!r) {
    // No report yet (Dec 22): say when the next one is written. The nightly session writes it around 11:45 PM ET
    // on trading days (weekdays; market holidays are skipped too, so this can be a day early).
    const today = nyToday(), d = new Date(today + "T12:00:00Z");   // today's New York date, as a calendar day
    while (d.getUTCDay() === 0 || d.getUTCDay() === 6) d.setUTCDate(d.getUTCDate() + 1);
    const when = d.toISOString().slice(0, 10) === today ? "tonight" : d.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric", timeZone: "UTC" }) + " night";
    box.replaceChildren(el("p", { class: "muted" }, `No report yet. Claude writes one after each trading day, around 11:45 PM ET; the next one is due ${when}.`));
    return;
  }
  // The report covers the practice run until Season 1 starts; a not-yet-started race gets no stale report (UX review P2-7).
  const s = state.season;
  if (s && !s.competitors.some(c => c.started)) {
    const prac = (state.races || []).find(x => x.mode === "rehearsal" && x.competitors.some(c => c.started));
    box.replaceChildren(el("p", { class: "muted" }, `Claude's daily reports start after the first trading day of ${raceShort(s)}.`,
      prac ? [" Until then they cover the practice run: ", el("button", { class: "linkbtn", onclick: () => selectSeason(prac.id) }, "read the latest one"), "."] : ""));
    return;
  }
  const take = document.getElementById("hero-take"), panel = box.closest(".daily");
  if (!take) { delete document.body.dataset.take; panel.classList.remove("folded"); box.replaceChildren(...reportCard(r)); return; }
  // Claude's take sits in the cup hero; the full report folds into one line further down (owner review, Jan 1).
  const card = reportCard(r), full = card.find(n => n.classList && n.classList.contains("rep-full"));
  const day = new Date(r.date + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  full.querySelector("summary").textContent = `📝 Claude's full report for ${day}`;
  panel.classList.add("folded");
  document.body.dataset.take = "1";
  box.replaceChildren(full);
  const head = card.find(n => n.classList && n.classList.contains("rep-head")), keys = card.find(n => n.classList && n.classList.contains("rep-key"));
  if (keys) [...keys.children].slice(3).forEach(li => li.remove());
  const s0 = state.season, older = s0 && s0.start && r.date < s0.start.slice(0, 10);
  take.replaceChildren(...[el("small", {}, older ? "🎙️ Claude's take: the last practice report" : "🎙️ Claude's take"), head, keys,
    older ? el("p", { class: "small take-note" }, "The first Season 1 report comes tonight, after the close (around 11:45 PM ET).") : null,
    el("button", { class: "linkbtn take-more", onclick: () => { full.open = true; panel.scrollIntoView({ behavior: "smooth", block: "start" }); } }, `Written ${day} · read the full report ↓`)].filter(Boolean));
}
// The front page shows the report short (UX review P1-1, P1-4): headline, when it was written, 3 to 5 key points.
// The rest opens under "Read the full report"; the scoreboard section is left out (the cards above are the scoreboard,
// and they are newer), and the bugs and costs sections sit behind their own fold.
const BEHIND = /^(odd things|costs and taxes)/i, SKIP = /^scoreboard/i;
export function reportCard(r) {
  const lines = r.markdown.split("\n"), head = (lines.find(l => /^Headline:/.test(l)) || "").replace(/^Headline:\s*/, "");
  const asOf = (lines.find(l => /^As of:/i.test(l)) || "").replace(/^As of:\s*/i, "");
  const secs = [{ title: "", body: [] }];
  for (const l of lines) {
    if (/^(Headline|As of):/i.test(l)) continue;
    const h = l.match(/^#\s+(.*)/);
    if (h) secs.push({ title: h[1], body: [] }); else secs[secs.length - 1].body.push(l);
  }
  const find = re => secs.find(x => re.test(x.title));
  const bullets = sec => sec ? sec.body.filter(l => /^\s*[-*]\s+/.test(l)).map(l => l.replace(/^\s*[-*]\s+/, "")) : [];
  const leads = sec => sec ? sec.body.map(l => (l.match(/^\*\*([^*]+)\*\*/) || [])[1]).filter(Boolean) : [];
  let pts = bullets(find(/^key points/i));
  if (!pts.length) pts = leads(find(/^who is leading/i)).concat(leads(find(/^what happened/i)));
  if (!pts.length) pts = bullets(find(/^watch tomorrow/i));
  pts = pts.slice(0, 5);
  const day = new Date(r.date + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  const md = sec => markdown((sec.title ? "# " + sec.title + "\n" : "") + sec.body.join("\n"));
  const main = secs.filter(x => !SKIP.test(x.title) && !BEHIND.test(x.title) && !/^key points/i.test(x.title));
  const behind = secs.filter(x => BEHIND.test(x.title));
  return [
    el("p", { class: "muted small" }, `Written ${day}` + (asOf ? ` from the ${asOf} prices.` : " from that evening's prices.") +
      " The scores at the top of this page update every 15 minutes, so they may be newer."),
    head ? el("p", { class: "rep-head" }, el("b", {}, head)) : null,
    pts.length ? el("ul", { class: "rep-key" }, pts.map(k => el("li", {}, ...markdown(k).flatMap(n => [...n.childNodes])))) : null,
    el("details", { class: "rep-full" }, el("summary", {}, "Read the full report"),
      ...main.flatMap(md),
      behind.length ? el("details", { class: "rep-behind" }, el("summary", {}, "Behind the scenes: bugs found, costs and taxes"), ...behind.flatMap(md)) : null),
  ].filter(Boolean);
}

export function markdown(src) {
  // Minimal, safe renderer: headings, bullets, paragraphs, **bold**. No HTML passthrough.
  const out = [];
  let list = null;
  const inline = text => {
    const n = el("span");
    text.split(/(\*\*[^*]+\*\*)/).forEach(part => n.append(part.startsWith("**") && part.endsWith("**") ? el("strong", {}, part.slice(2, -2)) : document.createTextNode(part)));
    return n;
  };
  for (const line of src.split("\n")) {
    const h = line.match(/^(#{1,3})\s+(.*)/), li = line.match(/^\s*[-*]\s+(.*)/);
    if (li) { if (!list) { list = el("ul"); out.push(list); } list.append(el("li", {}, inline(li[1]))); continue; }
    list = null;
    if (h) out.push(el("h" + (h[1].length + 1), {}, h[2]));
    else if (line.trim()) out.push(el("p", {}, inline(line)));
  }
  return out;
}

export function renderHealth() {
  const t = state.summary.tick || {};
  const bits = [`Prices updated ${fmtDT(t.time || state.summary.generated)}`];
  if (t.quote_source) bits.push(`prices from ${({ alpaca: "Alpaca (real-time)", "alpaca+yahoo": "Alpaca, a few from Yahoo", yahoo: "Yahoo", "yahoo (backup)": "Yahoo (backup, Alpaca was down)" })[t.quote_source] || t.quote_source}`);
  const sess = { pre: "before the opening bell", regular: "market open", post: "after the close", closed: "market closed" }[t.session];
  if (sess) bits.push(sess);
  // "No active season" is normal between seasons, so it is not shown as a warning.
  const warn = (t.warnings || []).filter(w => w !== "no active season");
  if (warn.length) bits.push("⚠️ " + warn.join("; "));
  bits.push("Simulated money only. No real trades.");
  document.getElementById("health").textContent = bits.join(" · ");
  const late = lateBy();
  const alert = document.getElementById("alert");
  alert.hidden = !late;
  if (late) alert.textContent = `⚠️ Trading updates are running late: the last one was ${late} ago, so the numbers here are stale and the bots may be paused. It usually fixes itself within the hour; if not, Claude checks the next night.`;
}

// ---------------------------------------------------------------- hero, market strip, moves, odds
export const goalOdds = c => ((state.summary.odds || {}).bots || {})[c.id];
export function oddsBar(c) {
  const o = goalOdds(c);
  // Crystal Ball's past prices cover only a few months, too few to measure its odds: plain words, no bar
  // (a bar would read as progress). With fair bets, bold play's best chance is starting cash over the goal
  // ($100,000 to $200,000: about 1 in 2).
  if (c.strategy === "crystal") {
    const n = c.goal && state.season?.starting_cash ? Math.round(c.goal / state.season.starting_cash) : 0;
    return el("p", { class: "odds small muted" }, "Only a few months of past prices exist, too few to measure its odds." +
      (n > 1 ? ` Even if every bet were fair, its best chance would be about 1 in ${n}.` : ""));
  }
  if (!o) return null;
  const p = o.p;
  return el("div", { class: "odds", title: `Based on ${o.n || "past"} historical stretches of ${state.summary.odds.days_left} trading days` },
    el("div", { class: "obar" }, el("span", { style: `width:${Math.max(1, p * 100)}%` })),
    el("span", { class: "small" }, el("b", {}, p < 0.005 ? "<1%" : Math.round(p * 100) + "%"), " odds today of reaching its goal"));
}
export function renderHero() {
  const box = document.getElementById("hero"), s = state.season, strip = document.getElementById("cup-strip");
  if (cupSeason(s)) {
    renderCupHero(box, s).then(() => { if (state.season === s) { renderCards(); renderReport(); } });   // cards add each rival's best once rivals.json is in
    return;
  }
  box.classList.remove("cup-hero");
  strip.hidden = true;
  const live = s.competitors.filter(c => c.started && !c.pending);
  const ranked = [...live].sort((a, b) => b.after_tax - a.after_tax);
  const bench = live.find(c => c.benchmark);
  if (!ranked.length) {
    const days = Math.max(0, Math.ceil((new Date(s.start) - new Date()) / 864e5));   // races outside the cup only (Dec 29)
    box.replaceChildren(el("div", { class: "hero-main" }, el("small", {}, raceShort(s)), el("div", { class: "hero-num" }, days <= 0 ? "Today" : days === 1 ? "Tomorrow" : `${days} days`),
      el("p", {}, "until the opening bell. One yardstick: the S&P 500.")));
    return;
  }
  const lead = ranked[0], beat = bench ? ranked.filter(c => !c.benchmark && c.after_tax > bench.after_tax).length : 0;
  box.replaceChildren(el("div", { class: "hero-main" }, el("small", {}, "Leader"),
      el("div", { class: "hero-num" }, `${avatarText(lead)} ${usd(lead.after_tax)}`),
      el("p", {}, el("b", {}, lead.name), ` ${pctFine(lead.return_pct)} since the start`, lead.day_change != null ? [", ", el("span", { class: tone(lead.day_change) }, `${pct(lead.day_change)} today`)] : null, " (after tax)")),
    el("div", { class: "hero-side" }, el("small", {}, "Bots beating the S&P 500"), el("b", { class: "hero-mid" }, `${beat} of ${ranked.filter(c => !c.benchmark).length}`),
      bench ? el("p", { class: "muted small" }, `S&P 500: ${pctFine(bench.return_pct)} after tax`) : null));
}
export const avatarText = c => (persona(c) || {}).avatar || "";
// Insight cards: interesting facts about the bots and what they hold (not a generic price ticker).
// UX review P2-15 (Dec 23): at most 3 cards, never a repeat of the hero, and only cards about one bot are buttons.
// Market moves carry their own day (the gauges come from the nightly closes, which can be a day older than the board).
const marketDay = m => m.date ? "on " + new Date(m.date + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }) : "last session";
export function renderInsights() {
  const box = document.getElementById("market"), s = state.season;
  const bots = s.competitors.filter(c => !c.pending);
  const live = bots.filter(c => c.started && !c.benchmark && (c.positions || []).length);
  const name = c => `${avatarText(c)} ${shortName(c)}`;
  const cards = [];
  const add = (ic, label, text, c) => cards.push(el(c ? "button" : "div", { class: "insight", ...(c ? { onclick: () => openQuick(c), "aria-label": `${label}: ${text}` } : {}) },
    el("small", {}, ic + " " + label), el("span", {}, text)));
  // Event calendar (backlog, Dec 21): the next Fed decision or inflation report within two weeks moves markets.
  const ev = (state.summary.events || [])[0];
  if (ev) {
    const d = new Date(ev.date + "T12:00:00"), days = Math.round((d - new Date(new Date().toDateString())) / 864e5);
    if (days >= 0 && days <= 14) add(ev.kind === "fed" ? "🏛️" : "🧾", "Coming up",
      `${ev.label}, ${d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })}${days === 0 ? " (today)" : days === 1 ? " (tomorrow)" : ` (in ${days} days)`}. ${ev.kind === "fed" ? "Interest-rate news can swing every bot." : "Inflation news can move stocks and bonds."}`);
  }
  if (live.length) {
    const leader = bots.filter(c => c.started && !c.benchmark).sort((a, b) => b.after_tax - a.after_tax)[0];
    const bench = bots.find(c => c.benchmark);
    const holders = {};
    for (const c of live) for (const p of c.positions) if (p.weight > 0.02 && p.sym !== "BIL") (holders[p.sym] = holders[p.sym] || []).push(c);
    // Best and worst today only on a trading day once the market has opened (owner review, Jan 1: "Best today: Tempo
    // 0.0%" on a holiday said nothing).
    const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", { timeZone: NY, weekday: "short", hour: "numeric", minute: "numeric", hour12: false })
      .formatToParts(new Date()).map(x => [x.type, x.value]));
    const traded = !["Sat", "Sun"].includes(p.weekday) && (+p.hour % 24) * 60 + +p.minute >= 570 && !((state.summary.market_day || {}).closed || {})[nyToday()];
    const today = traded ? bots.filter(c => c.day_change != null && !c.benchmark).sort((a, b) => b.day_change - a.day_change) : [];
    if (today.length && today[0] !== leader) add("🔥", "Best today", `${name(today[0])} ${pct(today[0].day_change)}`, today[0]);
    if (today.length > 1) add("🧊", "Worst today", `${name(today[today.length - 1])} ${pct(today[today.length - 1].day_change)}`, today[today.length - 1]);
    const mk = (state.summary.market || []).filter(m => holders[m.sym] && m.sym !== "SPY").sort((a, b) => Math.abs(b.change) - Math.abs(a.change))[0];
    if (mk) add(mk.change >= 0 ? "📈" : "📉", "Market move that matters", `${mk.name} ${pct(mk.change)} ${marketDay(mk)}, held by ${holders[mk.sym].map(shortName).join(", ")}`);
    const big = live.flatMap(c => c.positions.filter(p => p.sym !== "BIL").map(p => [c, p])).sort((a, b) => b[1].weight - a[1].weight)[0];
    if (big) add("🎯", "Biggest single bet", `${name(big[0])}: ${Math.round(big[1].weight * 100)}% in ${symName(big[1].sym)}`, big[0]);
    // Streaks (new, Dec 21): the longest current run of up or down days, 3 or more.
    const run = bots.filter(c => c.streak && c.streak.days >= 3 && !c.benchmark).sort((a, b) => b.streak.days - a.streak.days)[0];
    if (run) add(run.streak.dir === "up" ? "📈" : "🥶", run.streak.dir === "up" ? "Hot streak" : "Cold streak",
      `${name(run)} has ${run.streak.dir === "up" ? "gained" : "lost"} value ${run.streak.days} days in a row`, run);
    const safe = live.map(c => [c, (c.cash || 0) / (c.equity || 1) + c.positions.filter(p => p.sym === "BIL").reduce((a, p) => a + p.weight, 0)]).sort((a, b) => b[1] - a[1])[0];
    if (safe && safe[1] > 0.3) add("🛟", "Playing it safest", `${name(safe[0])}: ${Math.round(Math.min(1, safe[1]) * 100)}% in cash and T-bills`, safe[0]);
    if (bench && bench.day_change != null) add(bench.day_change >= 0 ? "📈" : "📉", "The yardstick today", `S&P 500 ${pct(bench.day_change)}, the number every bot has to beat`);
  } else {
    // The hero already names the best odds, so it is not repeated here.
    const pk = state.summary.claude_pick, cl = bots.find(c => c.strategy === "claude");
    if (pk && cl) add("🧠", "Claude's latest call", pk.reasoning.split(". ")[0] + ".", cl);
    const sp = (state.summary.market || []).find(m => m.sym === "SPY");
    if (sp) add("📈", "The yardstick", `S&P 500 ${pct(sp.change)} ${marketDay(sp)}, the number every bot has to beat`);
    const lg = state.summary.seasons.find(x => x.id === "family-league");
    if (lg) add("👨‍👩‍👧", "The League", `${lg.competitors.filter(c => !c.benchmark).length} players signed up so far`);
  }
  box.setAttribute("aria-label", "Insights about the bots");
  box.replaceChildren(...cards.slice(0, 3));
}

export function groupMoves(list) {
  const out = [];
  for (const t of list) {
    const last = out[out.length - 1];
    if (last && last.bot === t.bot && last.time.slice(0, 16) === t.time.slice(0, 16) && last.reason === t.reason && ["entry", "rebalance", "exit"].includes(t.reason)) {
      last.syms.push(t.sym);
      if (t.note) last.note = t.note;   // Moonshot's options bet line stays with its group
    } else out.push({ ...t, syms: [t.sym] });
  }
  return out;
}
export function whyGroup(g, c) {
  if (g.syms.length < 2) return why(g, c);
  const names = g.syms.map(symName).join(", "), r = REASONS[stratOf(c)] || REASONS.other, note = g.note ? " " + g.note : "";
  return (g.reason === "entry" ? `Bought ${names}: ${r[2]}.` : g.reason === "exit" ? `Sold ${names}: ${r[3]}.` : `Rebalanced ${names} back to its target mix.`) + note;
}
// Bot of the week (new, Dec 21): who won each finished week, newest first, with everyone's week as small bars.
export function renderWeeks() {
  const box = document.getElementById("weeks"), panel = weeksPanel(state.season, "🏆 Bot of the week");
  box.hidden = !panel;
  if (panel) box.replaceChildren(...panel.childNodes);
}
export function weeksPanel(season, title) {
  const rows = ((state.summary.weeks || {})[season.id] || []).slice().reverse();
  if (!rows.length) return null;
  const box = el("section", { class: "panel" });
  const byId = Object.fromEntries(season.competitors.map(c => [c.id, c]));
  const nm = id => byId[id] ? `${avatarText(byId[id])} ${byId[id].name.replace(" (buy & hold)", "")}`.trim() : id;
  const wins = {};
  for (const r of rows) wins[r.winner] = (wins[r.winner] || 0) + 1;
  const ranked = Object.entries(wins).sort((a, b) => b[1] - a[1]);
  const most = ranked[0] && ranked[0][1] > 1 && !(ranked[1] && ranked[1][1] === ranked[0][1]) ? ranked[0] : null;
  box.replaceChildren(el("h2", {}, title),
    ...(most ? [el("p", { class: "muted small" }, `Most weekly wins: ${nm(most[0])} (${most[1]} of ${rows.length}).`)] : []),
    el("ol", { class: "weeks" }, rows.map(r => {
      const sorted = Object.entries(r.changes).sort((a, b) => b[1] - a[1]), top = Math.max(0.001, ...sorted.map(([, v]) => Math.abs(v)));
      return el("li", {}, el("div", { class: "wk-head" }, el("span", { class: "muted small" }, `Week of ${fmtDate(r.week + "T12:00:00")}`),
          el("b", {}, nm(r.winner)), el("span", { class: "up" }, pct(r.changes[r.winner]))),
        el("details", {}, el("summary", { class: "small" }, "Everyone's week"),
          el("ul", { class: "wk-bars" }, sorted.map(([id, v]) => el("li", {}, el("span", { class: "small" }, nm(id)),
            el("span", { class: "wbar" + (v < 0 ? " neg" : "") }, el("span", { style: `width:${Math.round(Math.abs(v) / top * 100)}%` })),
            el("span", { class: "small " + tone(v) }, pct(v)))))));
    })));
  return box;
}
// Award race (new, Dec 22): who is leading each end-of-season award right now, while the season runs.
export function renderAwardRace() {
  const box = document.getElementById("awardrace"), panel = awardRacePanel(state.season);
  box.hidden = !panel;
  if (panel) box.replaceChildren(...panel.childNodes);
}
export function awardRacePanel(season) {
  // From the race's first full week (Jan 1 opening-day check: day one said "Most patient: only 0 trades so far").
  const week = season.start && Date.now() - new Date(season.start) >= 5 * 864e5;
  const list = season.status === "live" && week ? season.award_race || [] : [];
  if (!list.length) return null;
  return el("section", { class: "panel awards award-race" }, el("h2", {}, "🏅 Award race: leading right now"),
    el("p", { class: "muted small" }, "The awards handed out when the season ends, and who would win each one today."),
    el("ul", {}, list.map(a => el("li", {}, el("span", { class: "aw-emoji", "aria-hidden": "true" }, a.emoji),
      el("div", {}, el("b", {}, `${a.award}: ${a.name.replace(" (buy & hold)", "")}`), el("div", { class: "muted small" }, a.detail))))));
}
// Latest moves (rethought Dec 22, owner: "only has Crystal Ball, doesn't scroll, doesn't let me filter by bot").
// Chips pick everyone or one bot. "All" folds each bot's moves in one tick into one line and shows at most two lines
// per bot per day ("and N more" opens the rest), so a bot that bets all day can't drown the others. Moves come from
// the summary first (a few per bot), then from each bot's own file (up to 250) once those load.
const MOVES_KEY = "arena-moves-bot", PER_BOT_DAY = 2;
const nyTime = t => new Date(t).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", timeZone: NY }) + " ET";
function dayLabel(day) {
  const today = nyToday(), yest = nyDay(Date.now() - 864e5);
  return day === today ? "Today" : day === yest ? "Yesterday"
    : new Date(day + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
}
// Latest moves come from data/moves.json (Jan 1: out of summary.json for its budget), loaded the first time the
// panel draws; each bot's own file, once loaded, has its full list and wins.
let movesLoad = null;
function loadMoves() {
  movesLoad = movesLoad || getJSON("data/moves.json").then(m => { state.moves = m || {}; }, () => { state.moves = {}; })
    .then(() => renderMoves());
  return movesLoad;
}
export function seasonMoves(season) {
  if (!state.moves) loadMoves();
  const sum = ((state.moves || state.summary.moves || {})[season.id]) || [], out = [];
  for (const c of season.competitors.filter(x => x.started)) {
    const d = state.details[season.id + "/" + c.id], own = d && (d.trades || []).length ? d.trades : sum.filter(t => t.bot === c.id);
    for (const t of own) if (t && t.time) out.push({ ...t, bot: c.id, ms: Date.parse(t.time) });
  }
  return out.sort((a, b) => b.ms - a.ms);
}
const shortName = c => c.name.replace(" (buy & hold)", "");
const money = v => el("span", { class: tone(v) }, (v >= 0 ? "+" : "") + usd(v));
// One tick of one bot, several moves, in one plain line: bets won and lost with their dollars, then trades.
export function tickLine(list, c) {
  const won = list.filter(x => (x.reason || "").toLowerCase() === "settled: won"), lost = list.filter(x => (x.reason || "").toLowerCase() === "settled: lost");
  const placed = list.filter(x => (x.reason || "").toLowerCase() === "bold play"), paid = list.filter(isPayout);
  const rest = list.filter(x => !won.includes(x) && !lost.includes(x) && !placed.includes(x) && !paid.includes(x));
  const sum = xs => xs.reduce((a, x) => a + (x.gain || 0), 0), n = (k, w) => `${k} ${w}${k === 1 ? "" : "s"}`, parts = [];
  if (paid.length === 1 && list.length === 1) return why(paid[0], c);
  if (paid.length) parts.push(`${parts.length ? "got" : "Got"} ${usd(paid.reduce((a, x) => a + (x.amount != null ? x.amount : x.qty * x.price), 0), 2)} in fund payouts from ${[...new Set(paid.map(x => x.sym))].join(", ")}`);
  if (won.length) parts.push(el("span", {}, `Won ${n(won.length, "bet")} (`, money(sum(won)), ")"));
  if (lost.length) parts.push(el("span", {}, `${won.length ? "lost" : "Lost"} ${n(lost.length, "bet")} (`, money(sum(lost)), ")"));
  if (placed.length) parts.push(`${parts.length ? "placed" : "Placed"} ${n(placed.length, "new bet")} (${usd(placed.reduce((a, x) => a + x.qty * x.price, 0))})`);
  const groups = groupMoves(rest);
  if (groups.length === 1 && !parts.length) return whyGroup(groups[0], c);
  if (groups.length) {
    const verb = { entry: "bought", exit: "sold", rebalance: "rebalanced" };
    const by = {};
    for (const x of rest) { const v = verb[x.reason] || "traded"; (by[v] = by[v] || []).push(x.sym); }
    const txt = Object.entries(by).map(([v, syms]) => `${v} ${[...new Set(syms)].join(", ")}`).join("; ");
    parts.push(parts.length ? txt : txt[0].toUpperCase() + txt.slice(1));
  }
  return el("span", {}, ...parts.flatMap((p, i) => i ? [", ", p] : [p]), ".");
}
function feedItem(c, time, body, each, who) {
  const at = el("span", { class: "muted small" }, nyTime(time));
  return el("li", {}, ...(who ? [el("button", { class: "feed-who linkbtn", onclick: () => feedOpen(c), "aria-label": `Open ${shortName(c)}'s profile` }, avatar(c), shortName(c)), at] : [at, el("span", {})]),
    el("div", {}, body),
    each && each.length > 1 ? el("details", { class: "feed-each" }, el("summary", { class: "small" }, `See each (${each.length})`),
      el("ul", { class: "why" }, each.map(x => el("li", {}, whyGroup(x, c))))) : null);
}
function dayTally(list) {
  const w = list.filter(x => (x.reason || "").toLowerCase() === "settled: won"), l = list.filter(x => (x.reason || "").toLowerCase() === "settled: lost");
  if (!w.length && !l.length) return `${list.length} move${list.length === 1 ? "" : "s"}`;
  const net = [...w, ...l].reduce((a, x) => a + (x.gain || 0), 0);
  return el("span", {}, `${w.length} won, ${l.length} lost, net `, money(net));
}
export function renderMoves() {
  const box = document.getElementById("moves"), season = state.season;
  const comps = season.competitors.filter(c => c.started), byId = Object.fromEntries(season.competitors.map(c => [c.id, c]));
  let pick = "";
  try { pick = sessionStorage.getItem(MOVES_KEY) || ""; } catch { /* private mode */ }
  if (!byId[pick] || !byId[pick].started) pick = "";
  const all = seasonMoves(season), list = pick ? all.filter(x => x.bot === pick) : all;
  const soon = newForSeason1(season), soonNote = soon.length ? el("p", { class: "small muted moves-soon" }, soon.map(c => c.name).join(", "),
    ` join${soon.length > 1 ? "" : "s"} at the opening bell on Jan 4: ${soon.length > 1 ? "their" : "its"} first moves show up here then.`) : null;
  if (!all.length) return box.replaceChildren(...[el("p", { class: "muted" }, "No trades yet. The first ones happen at 9:45 AM ET on the first trading day."), soonNote].filter(Boolean));
  const choose = id => { try { sessionStorage.setItem(MOVES_KEY, id); } catch { /* ignore */ } state.movesDays = 0; renderMoves(); };
  const count = id => all.filter(x => x.bot === id).length;
  const cupFirst = c => (cupSeason(season) && c.id in (state.summary.cup_entry?.roster || {}) ? 1 : 0);
  const chips = el("div", { class: "moves-pick", role: "group", "aria-label": "Show moves by" },
    el("button", { class: "pill" + (pick ? "" : " on"), "aria-pressed": String(!pick), onclick: () => choose("") }, "All"),
    [...comps].sort((a, b) => cupFirst(b) - cupFirst(a)).filter(c => count(c.id)).map(c => el("button", { class: "pill" + (c.id === pick ? " on" : ""), "aria-pressed": String(c.id === pick), onclick: () => choose(c.id) }, avatar(c), shortName(c))));
  // Days, newest first; show a few, then "Show older days".
  const days = [];
  for (const x of list) { const d = nyDay(x.ms); if (!days.length || days[days.length - 1].day !== d) days.push({ day: d, moves: [] }); days[days.length - 1].moves.push(x); }
  const shown = days.slice(0, (pick ? 5 : 3) + (state.movesDays || 0));
  // Owner review (Jan 1): under All, the cup bots' moves come first; bots not racing in the cup fold underneath.
  const roster = cupSeason(season) ? state.summary.cup_entry?.roster || {} : {}, split = !pick && Object.keys(roster).length > 0;
  const inCup = x => !split || x.bot in roster;
  const ul = el("ul", { class: "feed" }), ulOut = el("ul", { class: "feed" });
  const outBots = split ? comps.filter(c => !(c.id in roster) && count(c.id)) : [];
  for (const [list2, keep] of [[ul, inCup], ...(split ? [[ulOut, x => !inCup(x)]] : [])])
  for (const d0 of shown) {
    const d = { day: d0.day, moves: d0.moves.filter(keep) }, ul = list2;
    if (!d.moves.length) continue;
    ul.append(el("li", { class: "moves-day" }, el("span", {}, dayLabel(d.day)), pick ? el("span", { class: "small muted" }, dayTally(d.moves)) : null));
    if (pick) { for (const g of groupMoves(d.moves)) ul.append(feedItem(byId[pick], g.time, whyGroup(g, byId[pick]), null, false)); continue; }
    // All: one line per bot per tick, at most PER_BOT_DAY lines per bot per day, the rest behind "and N more".
    const ticks = [], seen = {};
    for (const x of d.moves) { const k = x.bot + "|" + x.time.slice(0, 16); if (!seen[k]) ticks.push(seen[k] = { bot: x.bot, time: x.time, moves: [] }); seen[k].moves.push(x); }
    const perBot = {}, hidden = {}, lastShown = {};
    for (const t of ticks) {
      const c = byId[t.bot] || { id: t.bot, name: t.bot }, li = feedItem(c, t.time, tickLine(t.moves, c), groupMoves(t.moves), true);
      perBot[t.bot] = (perBot[t.bot] || 0) + 1;
      if (perBot[t.bot] <= PER_BOT_DAY) { ul.append(lastShown[t.bot] = li); continue; }
      li.hidden = true;
      (hidden[t.bot] = hidden[t.bot] || []).push(li);
      ul.append(li);
    }
    for (const [bot, lis] of Object.entries(hidden)) {
      const c = byId[bot] || { id: bot, name: bot }, n = lis.length;
      const more = el("li", { class: "moves-more" }, el("button", { class: "linkbtn small", onclick: () => { lis.forEach(li => (li.hidden = false)); more.remove(); } },
        `${n} more update${n === 1 ? "" : "s"} from ${shortName(c)} that day`));
      lastShown[bot].after(more);
    }
  }
  const older = days.length > shown.length ? el("button", { class: "pill moves-older", onclick: () => { state.movesDays = (state.movesDays || 0) + 5; renderMoves(); } }, `Show older days (${days.length - shown.length} more)`) : null;
  const c = pick && byId[pick];
  box.replaceChildren(...[chips, soonNote,
    c ? el("p", { class: "small" }, el("button", { class: "linkbtn", onclick: () => feedOpen(c) }, `See ${shortName(c)}'s full profile →`)) : null,
    el("div", { class: "moves-list", tabindex: "0", "aria-label": "Latest moves list" }, ul, older),
    outBots.length && ulOut.children.length ? el("details", { class: "moves-out" },
      el("summary", {}, `Not in the cup: ${outBots.map(c => shortName(c)).join(", ")}`), ulOut) : null].filter(Boolean));
  const on = chips.querySelector(".on");
  if (pick && on) chips.scrollLeft = on.offsetLeft - chips.offsetLeft - 40;   // keep the picked bot's chip in view
}
function feedOpen(c) {
  if (["official", "rehearsal"].includes(state.season.mode)) { state.botPick = c.id; showTab("bots"); window.scrollTo({ top: 0, behavior: "smooth" }); } else openQuick(c);
}

// ---------------------------------------------------------------- quick view
export function openQuick(c) {
  if (c.owner === "family") return openPlayer(c);
  const dlg = document.getElementById("quick"), p = persona(c) || {}, info = (state.summary.bots || {})[c.id] || {}, ch = info.charter || {};
  const top = (c.positions || []).slice(0, 3);
  dlg.replaceChildren(...[el("div", { class: "q-head" }, el("span", { class: "bot-av" }, p.avatar || ""),
      el("div", {}, el("h2", {}, c.name), el("p", { class: "muted" }, p.tagline || "")),
      el("button", { class: "q-close", "aria-label": "Close", onclick: () => dlg.close() }, "✕")),
    el("div", { class: "bot-stats" }, el("div", {}, el("small", {}, "Value after tax"), el("b", {}, usd(c.after_tax))),
      el("div", {}, el("small", {}, "Change after tax"), el("b", { class: tone(c.return_pct || 0) }, pctFine(c.return_pct || 0))),
      el("div", {}, el("small", {}, "Goal"), el("b", {}, c.goal ? usdK(c.goal) : "Beat the S&P"))),
    // Plain words first (UX review P2-11): the short bio, not the charter text or the change log (those are on the profile).
    el("h3", {}, "How it plays"), el("p", {}, p.bio || ch.core || ""),
    top.length ? el("p", {}, el("b", {}, "Owns most of: "), top.map(x => `${symName(x.sym)} ${Math.round(x.weight * 100)}%`).join(" · ")) : null,
    el("div", { class: "q-actions" }, el("button", { class: "btn-primary", onclick: () => { dlg.close(); state.botPick = c.id; showTab("bots"); window.scrollTo({ top: 0, behavior: "smooth" }); } }, "Full profile →"))].filter(Boolean));
  dlg.showModal();
}

// A League player's quick view (Dec 26: it used to show a bot's empty template, and "Full profile" opened the Bots
// tab, which has no players, so it fell back to the first bot). Their portfolio in plain words, what they own now,
// how they stand against the S&P 500 since they joined, and a link to their card on the League tab.
function openPlayer(c) {
  const dlg = document.getElementById("quick");
  const season = state.summary.seasons.find(s => s.competitors.some(x => x.id === c.id && x.owner === "family") && (!state.familySeason || s.id === state.familySeason))
    || state.summary.seasons.find(s => s.competitors.some(x => x.id === c.id && x.owner === "family"));
  const bench = season && season.competitors.find(x => x.benchmark), gap = bench && bench.started && c.started ? vsSpFair(c, bench) : null;
  const owns = (c.positions || []).filter(x => !x.short && !x.spread).slice(0, 6);
  const toCard = () => {
    dlg.close(); showTab("family");
    const find = (n = 0) => { const card = document.getElementById("fam-" + c.id);
      if (card) { card.scrollIntoView({ behavior: "smooth", block: "center" }); card.focus({ preventScroll: true }); card.classList.add("hl"); setTimeout(() => card.classList.remove("hl"), 2000); }
      else if (n < 40) setTimeout(() => find(n + 1), 50); };
    find();
  };
  dlg.replaceChildren(...[el("div", { class: "q-head" }, el("span", { class: "bot-av" }, (c.profile && c.profile.emblem) || "🙂"),
      el("div", {}, el("h2", {}, c.name), el("p", { class: "muted" }, (c.profile && (c.profile.tagline || c.profile.style)) || "League player: a family member's own portfolio")),
      el("button", { class: "q-close", "aria-label": "Close", onclick: () => dlg.close() }, "✕")),
    el("div", { class: "bot-stats" }, el("div", {}, el("small", {}, "Value after tax"), el("b", {}, usd(c.after_tax))),
      el("div", {}, el("small", {}, "Change after tax"), el("b", { class: tone(c.return_pct || 0) }, pctFine(c.return_pct || 0))),
      el("div", {}, el("small", {}, "vs the S&P 500"), el("b", { class: gap == null ? "" : tone(gap, 0.5) },
        gap == null ? "Not started" : Math.abs(gap) < 0.5 ? "Even" : (gap > 0 ? "+" : "-") + usdK(Math.abs(gap))))),
    c.profile && c.profile.latest ? [el("h3", {}, "Latest from Claude"), el("p", {}, c.profile.latest.text, el("span", { class: "muted small" }, ` (${fmtDate(c.profile.latest.date + "T12:00:00")})`))] : null,
    c.profile && c.profile.intro ? [el("h3", {}, "Their intro to the family"), el("div", { class: "intro" }, richLines(c.profile.intro))] : null,
    el("h3", {}, "Their portfolio"), el("p", {}, c.recipe ? recipeWords(c.recipe) : "Not shown yet."),
    owns.length ? el("p", {}, el("b", {}, "Owns now: "), owns.map(x => `${((c.profile || {}).labels || {})[x.sym] || symName(x.sym)} ${Math.round(x.weight * 100)}%`).join(" · ")) : null,
    tier2Lines(c, "q-tier2"),
    c.profile && c.profile.rule ? el("p", {}, el("b", {}, (c.profile.rule.name || "Rule") + ": "), c.profile.rule.text) : null,
    el("div", { class: "q-actions" }, el("button", { class: "btn-primary", onclick: toCard }, "See their card →"))].flat().filter(Boolean));
  dlg.showModal();
}

// ---------------------------------------------------------------- headline strip
export function renderHeadline() {
  const box = document.getElementById("headline"), r = state.summary.report;
  const line = r && (r.markdown.match(/^Headline:\s*(.+)$/m) || [])[1];
  let text = line, tag = line ? "Today" : "Coming up";
  if (!text) {
    const now = new Date(), live = state.summary.seasons.find(s => s.status === "live" && s.mode !== "combined" && !s.id.startsWith("family") && s.mode !== "family")
      || state.summary.seasons.find(s => s.status === "live" && s.mode !== "combined");
    const next = state.summary.seasons.filter(s => s.status === "upcoming").sort((a, b) => new Date(a.start) - new Date(b.start))[0];
    const when = s => new Date(s.start).toLocaleString("en-US", { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: NY }) + " ET";
    if (live) tag = "Live now";
    text = live ? `${live.mode === "rehearsal" ? "The " + raceShort(live).toLowerCase() : raceShort(live)} is on. Tap any lane in the race to see what that bot is doing and why.`
      : next ? `Next up: ${raceShort(next)} starts ${when(next)}.` : "Between seasons. Check the final results in the season menu.";
  }
  // Opening day (new, Dec 21): on the official season's first day, say when the first trades land and count them.
  const off = state.summary.seasons.find(s => s.mode === "official");
  if (off && nyDay(off.start) === nyToday()) {
    const bots = off.competitors.filter(c => !c.benchmark && !c.pending), traded = bots.filter(c => c.started && c.n_trades > 0).length;
    tag = "Opening day";
    text = traded ? `${traded} of ${bots.length} bots have made their first trades. Watch them land in Latest moves below.`
      : `${raceShort(off)} ${Date.now() >= new Date(off.start).getTime() ? "is open" : "opens at 9:30 AM ET"}. The bots place their first trades from 9:45 AM (Crystal Ball after 10 AM).`;
  }
  box.replaceChildren(el("span", { class: "hl-tag" }, tag), el("span", {}, text));
}

// ---------------------------------------------------------------- missed updates and the live light
// True on a weekday between `from` (minutes after midnight, New York) and 4 PM.
const etMins = (now, from) => {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", { timeZone: NY, weekday: "short", hour: "numeric", minute: "numeric", hour12: false })
    .formatToParts(now).map(x => [x.type, x.value])), m = (+p.hour % 24) * 60 + +p.minute;
  return !["Sat", "Sun"].includes(p.weekday) && m >= from && m <= 960;
};
const ago = m => m < 2 ? "just now" : m < 60 ? `${Math.round(m)} min ago` : m < 2880 ? `${Math.round(m / 60)} hr ago` : `${Math.round(m / 1440)} days ago`;

// The header's live light (owner, Dec 30): green while the market is open and updates are on time, gray otherwise,
// amber when lateBy() would show the late banner. late: lateBy's answer. Judged by the visitor's clock.
export function liveLight(sum, late, now = new Date()) {
  const last = (sum.tick || {}).time || sum.generated;
  if (!last) return { level: "idle", text: "Waiting for the first update" };
  const age = ago((now - new Date(last)) / 6e4);
  if (late) return { level: "late", text: `Updates late · last ${age}` };
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: NY }).format(now);
  const racing = (sum.seasons || []).some(s => s.mode !== "combined" && new Date(s.start) <= now && now <= new Date(s.end));
  if (racing && etMins(now, 570) && !((sum.market_day || {}).closed || {})[today]) return { level: "live", text: `Live · updated ${age}` };
  return { level: "idle", text: `${racing ? "Market closed" : "Between races"} · updated ${age}` };
}
export function renderLiveLight() {
  const box = document.getElementById("live-light");
  const paint = () => {
    const l = liveLight(state.summary, lateBy());
    box.dataset.level = l.level;
    box.lastChild.textContent = l.text;
  };
  paint();
  setInterval(paint, 60000);
}

export function lateBy() {
  // Judge by the visitor's clock and the last TRADING tick (a dashboard redeploy refreshes "generated" but trades nothing).
  const now = new Date();
  const live = state.summary.seasons.some(s => s.mode !== "combined" && new Date(s.start) <= now && now <= new Date(s.end));
  if (!live) return null;
  const last = (state.summary.tick || {}).time || state.summary.generated;
  const age = (now - new Date(last)) / 6e4;
  const limit = etMins(now, 9 * 60 + 45) ? 45 : 12 * 60;  // every 15 min in market hours; overnight ticks (crypto only) are sparse
  if (age <= limit) return null;
  return age < 120 ? `${Math.round(age)} minutes` : `${Math.round(age / 60)} hours`;
}

// ---------------------------------------------------------------- final results
export function renderRecap() {
  const s = state.season, box = document.getElementById("recap");
  if (s.status !== "finished") { box.hidden = true; return; }
  const ranked = s.competitors.filter(c => c.started).sort((a, b) => b.after_tax - a.after_tax);
  const bench = ranked.find(c => c.benchmark);
  const medals = ["🥇", "🥈", "🥉"];
  box.hidden = false;
  const awardsBox = (s.awards || []).length ? el("div", { class: "awards" }, el("h3", {}, "Awards"),
    el("ul", {}, s.awards.map(a => el("li", {}, el("span", { class: "aw-emoji", "aria-hidden": "true" }, a.emoji),
      el("div", {}, el("b", {}, a.award + ": " + a.name), el("div", { class: "muted small" }, a.detail)))))) : null;
  box.replaceChildren(el("h2", {}, `Final results: ${s.name}`),
    el("p", { class: "muted" }, `Final bell ${fmtDate(new Date(s.end))}. Scored on value after tax.`),
    el("ol", { class: "podium" }, ranked.map((c, i) => el("li", {}, el("span", { class: "medal" }, medals[i] || `#${i + 1}`), key(c), el("b", {}, c.name),
      el("span", {}, ` ${usd(c.after_tax)} (${pct(c.return_pct)})`),
      c.goal ? el("span", { class: "muted" }, c.after_tax >= c.goal ? " · reached its goal" : ` · goal ${usdK(c.goal)} missed`) : null,
      bench && !c.benchmark ? el("span", { class: "muted" }, c.after_tax >= bench.after_tax ? " · beat the S&P 500" : " · lost to the S&P 500") : null))),
    awardsBox);
}

