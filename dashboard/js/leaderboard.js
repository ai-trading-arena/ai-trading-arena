/* The Leaderboard tab: race picker, cards, hero, insights, weeks, moves, detail, report, rivals,
   headline strip, missed-update banner, final results. */
import { REASONS, avatar, color, diaryLine, el, fmtDT, fmtDate, getJSON, key, kv, narrow, pct, pctFine, persona, qtyFmt, raceShort, raceSwitch, state, stratOf, symName, term, usd, usdK, usdPx, vsSP, why } from "./ui.js";
import { drawCurve, renderRace, setHighlight, sparkline } from "./charts.js";
import { showTab } from "./router.js";
// First visit: a three-step intro, dismissible, remembered on this device only.
export function renderIntro() {
  const box = document.getElementById("intro");
  let seen = false;
  try { seen = localStorage.getItem("arena-intro-seen") === "1"; } catch { /* private mode: show it */ }
  if (seen) return;
  box.hidden = false;
  box.replaceChildren(el("button", { class: "q-close", "aria-label": "Close the intro", onclick: () => { box.hidden = true; try { localStorage.setItem("arena-intro-seen", "1"); } catch { /* ignore */ } } }, "✕"),
    el("h2", { class: "intro-h" }, "New here? The arena in 10 seconds"),
    el("ol", {}, el("li", {}, el("b", {}, "Pretend money, real prices. "), "Every bot gets $100,000 of fake money and trades real stocks, funds, crypto and prediction markets, with real costs and taxes."),
      el("li", {}, el("b", {}, "AI bots chase wild goals. "), "Some aim for $1 million in 3 months. Watch the race to see who gets close and who crashes."),
      el("li", {}, el("b", {}, "The bar to beat: the S&P 500. "), "Simply owning the market. Most pros can't beat it. Can AI? Tap any bot to see its strategy and every trade, explained.")));
}

export async function selectSeason(id) {
  state.season = state.summary.seasons.find(s => s.id === id);
  document.getElementById("season-switch").replaceChildren(raceSwitch(state.races || [state.season], state.season, selectSeason));
  document.getElementById("detail").hidden = true;
  renderMeta();
  renderRecap();
  renderHero();
  renderInsights();
  renderRace();
  renderCards();
  renderWeeks();
  renderAwardRace();
  renderMoves();
  const comps = state.season.competitors.filter(c => c.started);
  await Promise.all(comps.map(async c => {
    const key = id + "/" + c.id;
    if (!state.details[key]) {
      try { state.details[key] = await getJSON(`data/${c.detail || id + "/" + c.id + ".json"}`); } catch { state.details[key] = { curve: [], trades: [] }; }
    }
  }));
  renderRace();   // now that curves are loaded, the replay slider can appear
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
  const nyN = t => { const [y, mo, d] = new Date(t).toLocaleDateString("en-CA", { timeZone: "America/New_York" }).split("-"); return Date.UTC(+y, +mo - 1, +d) / 864e5; };
  const total = nyN(end) - nyN(start) + 1, done = Math.max(1, Math.min(total, nyN(now) - nyN(start) + 1));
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
  const comps = [...state.season.competitors].filter(c => !c.pending).sort((a, b) => b.after_tax - a.after_tax);
  const bench = comps.find(c => c.benchmark);
  // Bots still in research get their own cards at the end, unranked.
  const pendingCards = state.season.competitors.filter(c => c.pending).map(c =>
    el("div", { class: "card pending" },
      el("div", { class: "name" }, key(c), c.name),
      el("div", { class: "chips" }, el("span", { class: "chip" }, "Joins Jan 4")),
      el("div", { class: "value muted" }, "$100,000 start"),
      c.goal ? el("div", { class: "goal" }, `Goal ${usdK(c.goal)}`) : null,
      el("p", { class: "muted pend" }, c.pending)));
  const cards = comps.map((c, i) => {
    const vsBench = bench && !c.benchmark && bench.started ? c.after_tax - bench.after_tax : null;
    const chips = [];
    if (c.locked_in) chips.push("🔒 Goal banked, playing with the extra");
    if (c.margin_calls) chips.push(`⚠️ ${c.margin_calls} margin call${c.margin_calls > 1 ? "s" : ""}`);
    if (c.benchmark) chips.push("benchmark");
    const goalBlock = c.goal ? el("div", { class: "goal" },
      `Goal ${usdK(c.goal)} · ${Math.round((c.progress || 0) * 100)}% of the way`,
      el("div", { class: "bar", role: "progressbar", "aria-valuenow": Math.round((c.progress || 0) * 100), "aria-valuemin": 0, "aria-valuemax": 100 },
        el("span", { style: `width:${Math.min(100, (c.progress || 0) * 100)}%;background:${c.color_slot == null ? "var(--series-hl)" : color(c.color_slot)}` })))
      : el("div", { class: "goal" }, c.benchmark ? "Buys the S&P 500 and holds. The bar to beat." : c.owner === "family" ? "League player's own portfolio"
        : c.strategy === "claude" && state.summary.claude_pick ? "Claude decides each night. Tap to read why." : "No goal: just trying to beat the S&P 500.");
    return el("button", { class: "card" + (c.id === state.highlight ? " hl" : ""), onclick: () => { setHighlight(c.id === state.highlight ? "" : c.id); openQuick(c); } },
      c.started ? el("span", { class: "rank" }, "#" + (i + 1)) : null,
      el("div", { class: "name" }, key(c), avatar(c), c.name),
      persona(c) ? el("div", { class: "tagline muted" }, persona(c).tagline) : null,
      el("div", { class: "value" }, usd(c.after_tax)),
      el("div", { class: "chg " + (Math.abs(c.return_pct || 0) < 0.00005 ? "flat" : c.return_pct > 0 ? "up" : "down") }, `${pctFine(c.return_pct || 0)} `, term("after tax"),
        vsBench !== null ? el("span", { class: "muted" }, ` · ${vsSP(vsBench)}`) : null),
      goalBlock,
      oddsBar(c),
      diaryLine(c),
      sparkline(c),
      chips.length ? el("div", { class: "chips" }, chips.map(t => t === "benchmark" ? term("benchmark", "Benchmark", "chip") : el("span", { class: "chip" }, t))) : null);
  });
  document.getElementById("cards").replaceChildren(...cards, ...pendingCards);
}

// ---------------------------------------------------------------- detail
export function openDetail(c) {
  const panel = document.getElementById("detail");
  document.getElementById("detail-title").textContent = c.name;
  const body = [];
  if (persona(c)) body.push(el("p", { class: "bio" }, el("span", { class: "big-av" }, persona(c).avatar), " ", persona(c).bio));
  if (diaryLine(c)) body.push(diaryLine(c));
  if (!c.started) {
    const pk0 = state.summary.claude_pick;
    if (c.strategy === "claude" && pk0) body.push(el("div", { class: "pick" }, el("h3", {}, `Claude's latest call (${pk0.as_of})`), el("p", {}, pk0.reasoning),
      el("p", { class: "muted" }, Object.entries(pk0.targets).map(([s, w]) => `${s} ${Math.round(w * 100)}%`).join(" · "))));
    body.push(el("p", { class: "muted" }, "Not trading yet."));
  } else {
    const t = c.tax || {};
    const pk = state.summary.claude_pick;
    if (c.strategy === "claude" && pk) body.push(el("div", { class: "pick" }, el("h3", {}, `Claude's latest call (${pk.as_of})`), el("p", {}, pk.reasoning),
      el("p", { class: "muted" }, Object.entries(pk.targets).map(([s, w]) => `${s} ${Math.round(w * 100)}%`).join(" · "))));
    body.push(el("div", { class: "kv" },
      kv("Value after tax", usd(c.after_tax)), kv("Value before tax", usd(c.equity)), kv(term("tax owed", "Tax owed if sold now"), usd(t.total || 0)),
      kv("Cash", usd(c.cash)), kv("Trades", c.n_trades), kv("Strategy", c.strategy)));
    const costs = { ...c.costs, "income tax": Math.max(0, t.total || 0) };
    const maxC = Math.max(1, ...Object.values(costs));
    body.push(el("h3", {}, "What it has cost so far"),
      ...Object.entries(costs).filter(([, v]) => v > 0.005).sort((a, b) => b[1] - a[1]).map(([k, v]) =>
        el("div", { class: "hbar" }, el("span", {}, k.replace(/_/g, " ")), el("div", { class: "track" }, el("div", { class: "fill", style: `width:${(v / maxC) * 100}%` })), el("span", {}, usd(v, 2)))));
    body.push(el("h3", {}, "Positions"), c.positions.length ? el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["Symbol", "Qty", "Price", "Value", "Weight", "Unrealized"].map(h => el("th", {}, h)))),
      el("tbody", {}, c.positions.map(p => el("tr", {}, el("td", {}, p.sym), el("td", {}, p.qty), el("td", {}, usdPx(p.price)), el("td", {}, usd(p.value)),
        el("td", {}, (p.weight * 100).toFixed(1) + "%"), el("td", { class: p.unrealized >= 0 ? "up" : "down" }, usd(p.unrealized)))))))
      : el("p", { class: "muted" }, "All cash."));
    const d = state.details[state.season.id + "/" + c.id];
    const trades = (d && d.trades) || [];
    if (trades.length) body.push(el("h3", {}, "Why did it do that?"),
      el("ul", { class: "why" }, trades.slice(0, 5).map(x => el("li", {}, el("b", {}, fmtDT(x.time) + ": "), why(x, c)))));
    body.push(el("h3", {}, "Recent trades"), trades.length ? el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["When", "Side", "Symbol", "Qty", "Price", "Fees", "Gain", "Why"].map(h => el("th", {}, h)))),
      el("tbody", {}, trades.slice(0, 50).map(x => el("tr", {}, el("td", {}, fmtDT(x.time)), el("td", {}, x.side), el("td", {}, x.sym), el("td", {}, qtyFmt(x.qty)),
        el("td", {}, usdPx(x.price)), el("td", {}, usd(x.fees, 2)), el("td", { class: (x.gain || 0) >= 0 ? "up" : "down" }, x.gain != null ? usd(x.gain) : ""), el("td", {}, why(x, c)))))))
      : el("p", { class: "muted" }, "No trades yet."));
  }
  document.getElementById("detail-body").replaceChildren(...body);
  panel.hidden = false;
  panel.scrollIntoView({ behavior: "smooth", block: "start" });
}
// ---------------------------------------------------------------- report + health
export function renderReport() {
  const r = state.summary.report, box = document.getElementById("report");
  if (!r) {
    // No report yet (Dec 22): say when the next one is written. The nightly session writes it around 11:45 PM ET
    // on trading days (weekdays; market holidays are skipped too, so this can be a day early).
    const ny = new Date(new Date().toLocaleString("en-US", { timeZone: "America/New_York" })), d = new Date(ny);
    while (d.getDay() === 0 || d.getDay() === 6) d.setDate(d.getDate() + 1);
    const when = d.getDate() === ny.getDate() ? "tonight" : d.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric" }) + " night";
    box.replaceChildren(el("p", { class: "muted" }, `No report yet. Claude writes one after each trading day, around 11:45 PM ET; the next one is due ${when}.`));
    return;
  }
  box.replaceChildren(el("p", { class: "muted" }, "Report for " + r.date), ...markdown(r.markdown));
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
  if (t.session) bits.push(`market ${t.session}`);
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
  // (a bar would read as progress). 1 in 5 is the bold-play ceiling for fair bets: $100,000 to $500,000.
  if (c.strategy === "crystal") return el("p", { class: "odds small muted" }, "Only a few months of past prices exist, too few to measure its odds. Even if every bet were fair, its best chance would be about 1 in 5.");
  if (!o) return null;
  const p = o.p;
  return el("div", { class: "odds", title: `Based on ${o.n || "past"} historical stretches of ${state.summary.odds.days_left} trading days` },
    el("div", { class: "obar" }, el("span", { style: `width:${Math.max(1, p * 100)}%` })),
    el("span", { class: "small" }, el("b", {}, p < 0.005 ? "<1%" : Math.round(p * 100) + "%"), " chance to reach its goal from here"));
}
export function renderHero() {
  const box = document.getElementById("hero"), s = state.season;
  const live = s.competitors.filter(c => c.started && !c.pending);
  const ranked = [...live].sort((a, b) => b.after_tax - a.after_tax);
  const bench = live.find(c => c.benchmark);
  if (!ranked.length) {
    const start = new Date(s.start), days = Math.max(0, Math.ceil((start - new Date()) / 864e5));
    const best = s.competitors.filter(c => goalOdds(c)).sort((a, b) => goalOdds(b).p - goalOdds(a).p)[0];
    box.replaceChildren(el("div", { class: "hero-main" }, el("small", {}, s.mode === "rehearsal" ? "Practice run" : "Season 1"),
      el("div", { class: "hero-num" }, days <= 0 ? "Today" : days === 1 ? "Tomorrow" : `${days} days`),
      el("p", {}, `until the opening bell. ${s.competitors.length - 1} bots, $100,000 of pretend money each, one yardstick: the S&P 500.`)),
      best ? el("div", { class: "hero-side" }, el("small", {}, "Best odds to hit its goal"), el("b", {}, `${avatarText(best)} ${best.name}`), oddsBar(best)) : null);
    return;
  }
  const lead = ranked[0], beat = bench ? ranked.filter(c => !c.benchmark && c.after_tax > bench.after_tax).length : 0;
  box.replaceChildren(el("div", { class: "hero-main" }, el("small", {}, "Leader"),
      el("div", { class: "hero-num" }, `${avatarText(lead)} ${usd(lead.after_tax)}`),
      el("p", {}, el("b", {}, lead.name), ` ${pctFine(lead.return_pct)} after tax`, lead.day_change != null ? [" · ", el("span", { class: lead.day_change >= 0 ? "up" : "down" }, `${pct(lead.day_change)} today`)] : null)),
    el("div", { class: "hero-side" }, el("small", {}, "Bots beating the S&P 500"), el("b", { class: "hero-mid" }, `${beat} of ${ranked.filter(c => !c.benchmark).length}`),
      bench ? el("p", { class: "muted small" }, `S&P 500: ${pctFine(bench.return_pct)} after tax`) : null));
}
export const avatarText = c => (persona(c) || {}).avatar || "";
// Insight cards: interesting facts about the bots and what they hold (not a generic price ticker).
export function renderMarket() { renderInsights(); }
export function renderInsights() {
  const box = document.getElementById("market"), s = state.season;
  const bots = s.competitors.filter(c => !c.pending);
  const live = bots.filter(c => c.started && !c.benchmark && (c.positions || []).length);
  const name = c => `${avatarText(c)} ${c.name.replace(" (buy & hold)", "")}`;
  const cards = [];
  // Every card is focusable (keyboard users can scroll the strip); the ones about one bot open it.
  const add = (ic, label, text, c) => cards.push(el(c ? "button" : "div", { class: "insight", ...(c ? { onclick: () => openQuick(c), "aria-label": `${label}: ${text}` } : { tabindex: "0" }) },
    el("small", {}, ic + " " + label), el("span", {}, text)));
  if (live.length) {
    const holders = {};
    for (const c of live) for (const p of c.positions) if (p.weight > 0.02 && p.sym !== "BIL") (holders[p.sym] = holders[p.sym] || []).push(c);
    const pop = Object.entries(holders).sort((a, b) => b[1].length - a[1].length)[0];
    if (pop && pop[1].length > 1) add("🤝", "Most popular holding", `${symName(pop[0])}, owned by ${pop[1].length} bots`);
    const big = live.flatMap(c => c.positions.filter(p => p.sym !== "BIL").map(p => [c, p])).sort((a, b) => b[1].weight - a[1].weight)[0];
    if (big) add("🎯", "Biggest single bet", `${name(big[0])}: ${Math.round(big[1].weight * 100)}% in ${symName(big[1].sym)}`, big[0]);
    const safe = live.map(c => [c, (c.cash || 0) / (c.equity || 1) + c.positions.filter(p => p.sym === "BIL").reduce((a, p) => a + p.weight, 0)]).sort((a, b) => b[1] - a[1])[0];
    if (safe && safe[1] > 0.3) add("🛟", "Playing it safest", `${name(safe[0])}: ${Math.round(Math.min(1, safe[1]) * 100)}% in cash and T-bills`, safe[0]);
    const today = bots.filter(c => c.day_change != null && !c.benchmark).sort((a, b) => b.day_change - a.day_change);
    if (today.length) add("🔥", "Best today", `${name(today[0])} ${pct(today[0].day_change)}`, today[0]);
    if (today.length > 1) add("🧊", "Worst today", `${name(today[today.length - 1])} ${pct(today[today.length - 1].day_change)}`, today[today.length - 1]);
    const mk = (state.summary.market || []).filter(m => holders[m.sym]).sort((a, b) => Math.abs(b.change) - Math.abs(a.change))[0];
    if (mk) add(mk.change >= 0 ? "📈" : "📉", "Market move that matters", `${mk.name} ${pct(mk.change)} last session, held by ${holders[mk.sym].map(c => c.name.replace(" (buy & hold)", "")).join(", ")}`);
    // Streaks (new, Dec 21): the longest current run of up or down days, 3 or more.
    const run = bots.filter(c => c.streak && c.streak.days >= 3 && !c.benchmark).sort((a, b) => b.streak.days - a.streak.days)[0];
    if (run) add(run.streak.dir === "up" ? "📈" : "🥶", run.streak.dir === "up" ? "Hot streak" : "Cold streak",
      `${name(run)} has ${run.streak.dir === "up" ? "gained" : "lost"} value ${run.streak.days} days in a row`, run);
    const near = bots.filter(c => c.goal && c.progress != null).sort((a, b) => b.progress - a.progress)[0];
    if (near) add("🏁", "Closest to its goal", `${name(near)}: ${Math.round(near.progress * 100)}% of the way to ${usdK(near.goal)}`, near);
  } else {
    const best = bots.filter(c => goalOdds(c)).sort((a, b) => goalOdds(b).p - goalOdds(a).p)[0];
    if (best) add("🎲", "Best odds to hit its goal", `${name(best)}: ${Math.round(goalOdds(best).p * 100)}% from history`, best);
    const wild = bots.filter(c => c.goal).sort((a, b) => b.goal - a.goal)[0];
    if (wild) add("🚀", "Wildest goal", `${name(wild)} wants to turn $100K into ${usdK(wild.goal)} in 3 months`, wild);
    const pk = state.summary.claude_pick, cl = bots.find(c => c.strategy === "claude");
    if (pk && cl) add("🧠", "Claude's latest call", pk.reasoning.split(". ")[0] + ".", cl);
    const sp = (state.summary.market || []).find(m => m.sym === "SPY");
    if (sp) add("📈", "The yardstick last session", `S&P 500 ${pct(sp.change)}, the number every bot has to beat`);
    const lg = state.summary.seasons.find(x => x.id === "family-league");
    if (lg) add("👨‍👩‍👧", "The League", `${lg.competitors.filter(c => !c.benchmark).length} players signed up so far`);
  }
  // Event calendar (backlog, Dec 21): the next Fed decision or inflation report within two weeks moves markets.
  const ev = (state.summary.events || [])[0];
  if (ev) {
    const d = new Date(ev.date + "T12:00:00"), days = Math.round((d - new Date(new Date().toDateString())) / 864e5);
    if (days >= 0 && days <= 14) cards.unshift(el("div", { class: "insight", tabindex: "0" }, el("small", {}, ev.kind === "fed" ? "🏛️ Coming up" : "🧾 Coming up"),
      el("span", {}, `${ev.label}, ${d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })}${days === 0 ? " (today)" : days === 1 ? " (tomorrow)" : ` (in ${days} days)`}. ${ev.kind === "fed" ? "Interest-rate news can swing every bot." : "Inflation news can move stocks and bonds."}`)));
  }
  box.setAttribute("aria-label", "Insights about the bots");
  box.replaceChildren(...cards.slice(0, 6));
}

export function groupMoves(list) {
  const out = [];
  for (const t of list) {
    const last = out[out.length - 1];
    if (last && last.bot === t.bot && last.time.slice(0, 16) === t.time.slice(0, 16) && last.reason === t.reason && ["entry", "rebalance", "exit"].includes(t.reason)) {
      last.syms.push(t.sym);
    } else out.push({ ...t, syms: [t.sym] });
  }
  return out;
}
export function whyGroup(g, c) {
  if (g.syms.length < 2) return why(g, c);
  const names = g.syms.map(symName).join(", "), r = REASONS[stratOf(c)] || REASONS.other;
  return g.reason === "entry" ? `Bought ${names}: ${r[2]}.` : g.reason === "exit" ? `Sold ${names}: ${r[3]}.` : `Rebalanced ${names} back to its target mix.`;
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
            el("span", { class: "small " + (v >= 0 ? "up" : "down") }, pct(v)))))));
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
  const list = season.status === "live" ? season.award_race || [] : [];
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
const MOVES_KEY = "arena-moves-bot", NY = "America/New_York", PER_BOT_DAY = 2;
const nyDay = t => new Date(t).toLocaleDateString("en-CA", { timeZone: NY });
const nyTime = t => new Date(t).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", timeZone: NY }) + " ET";
function dayLabel(day) {
  const today = nyDay(Date.now()), yest = nyDay(Date.now() - 864e5);
  return day === today ? "Today" : day === yest ? "Yesterday"
    : new Date(day + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
}
export function seasonMoves(season) {
  const sum = (state.summary.moves || {})[season.id] || [], out = [];
  for (const c of season.competitors.filter(x => x.started)) {
    const d = state.details[season.id + "/" + c.id], own = d && (d.trades || []).length ? d.trades : sum.filter(t => t.bot === c.id);
    for (const t of own) if (t && t.time) out.push({ ...t, bot: c.id, ms: Date.parse(t.time) });
  }
  return out.sort((a, b) => b.ms - a.ms);
}
const shortName = c => c.name.replace(" (buy & hold)", "");
const money = v => el("span", { class: v >= 0 ? "up" : "down" }, (v >= 0 ? "+" : "") + usd(v));
// One tick of one bot, several moves, in one plain line: bets won and lost with their dollars, then trades.
export function tickLine(list, c) {
  const won = list.filter(x => (x.reason || "").toLowerCase() === "settled: won"), lost = list.filter(x => (x.reason || "").toLowerCase() === "settled: lost");
  const placed = list.filter(x => (x.reason || "").toLowerCase() === "bold play"), rest = list.filter(x => !won.includes(x) && !lost.includes(x) && !placed.includes(x));
  const sum = xs => xs.reduce((a, x) => a + (x.gain || 0), 0), n = (k, w) => `${k} ${w}${k === 1 ? "" : "s"}`, parts = [];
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
  if (!all.length) return box.replaceChildren(el("p", { class: "muted" }, "No trades yet. The first ones happen at 9:45 AM ET on the first trading day."));
  const choose = id => { try { sessionStorage.setItem(MOVES_KEY, id); } catch { /* ignore */ } state.movesDays = 0; renderMoves(); };
  const count = id => all.filter(x => x.bot === id).length;
  const chips = el("div", { class: "moves-pick", role: "group", "aria-label": "Show moves by" },
    el("button", { class: "pill" + (pick ? "" : " on"), "aria-pressed": String(!pick), onclick: () => choose("") }, "All"),
    comps.filter(c => count(c.id)).map(c => el("button", { class: "pill" + (c.id === pick ? " on" : ""), "aria-pressed": String(c.id === pick), onclick: () => choose(c.id) }, avatar(c), shortName(c))));
  // Days, newest first; show a few, then "Show older days".
  const days = [];
  for (const x of list) { const d = nyDay(x.ms); if (!days.length || days[days.length - 1].day !== d) days.push({ day: d, moves: [] }); days[days.length - 1].moves.push(x); }
  const shown = days.slice(0, (pick ? 5 : 3) + (state.movesDays || 0));
  const ul = el("ul", { class: "feed" });
  for (const d of shown) {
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
  box.replaceChildren(...[chips,
    c ? el("p", { class: "small" }, el("button", { class: "linkbtn", onclick: () => feedOpen(c) }, `See ${shortName(c)}'s full profile →`)) : null,
    el("div", { class: "moves-list", tabindex: "0", "aria-label": "Latest moves list" }, ul, older)].filter(Boolean));
  const on = chips.querySelector(".on");
  if (pick && on) chips.scrollLeft = on.offsetLeft - chips.offsetLeft - 40;   // keep the picked bot's chip in view
}
function feedOpen(c) {
  if (["official", "rehearsal"].includes(state.season.mode)) { state.botPick = c.id; showTab("bots"); window.scrollTo({ top: 0, behavior: "smooth" }); } else openQuick(c);
}

// ---------------------------------------------------------------- quick view
export function openQuick(c) {
  const dlg = document.getElementById("quick"), p = persona(c) || {}, info = (state.summary.bots || {})[c.id] || {}, ch = info.charter || {};
  const top = (c.positions || []).slice(0, 3);
  dlg.replaceChildren(...[el("div", { class: "q-head" }, el("span", { class: "bot-av" }, p.avatar || ""),
      el("div", {}, el("h2", {}, c.name), el("p", { class: "muted" }, p.tagline || "")),
      el("button", { class: "q-close", "aria-label": "Close", onclick: () => dlg.close() }, "✕")),
    el("div", { class: "bot-stats" }, el("div", {}, el("small", {}, "Value after tax"), el("b", {}, usd(c.after_tax))),
      el("div", {}, el("small", {}, "Change"), el("b", { class: (c.return_pct || 0) >= 0 ? "up" : "down" }, pct(c.return_pct || 0))),
      el("div", {}, el("small", {}, "Goal"), el("b", {}, c.goal ? usdK(c.goal) : "Beat the S&P"))),
    el("h3", {}, ch.family || "Strategy"), el("p", {}, ch.core || p.bio || ""),
    (info.notes || {}).thoughts ? el("p", { class: "muted" }, info.notes.thoughts) : null,
    top.length ? el("p", {}, el("b", {}, "Top holdings: "), top.map(x => `${x.sym} ${Math.round(x.weight * 100)}%`).join(" · ")) : null,
    el("div", { class: "q-actions" }, el("button", { class: "btn-primary", onclick: () => { dlg.close(); state.botPick = c.id; showTab("bots"); window.scrollTo({ top: 0, behavior: "smooth" }); } }, "Full profile →"))].filter(Boolean));
  dlg.showModal();
}

// ---------------------------------------------------------------- rivals (other arenas, e.g. a friend's Gemini-built one)
export async function renderRivals() {
  const box = document.getElementById("rivals"), rivals = state.summary.rivals || [];
  // Compare the official season once it has started; until then, the practice run.
  const pickSeason = seasons => {
    const off = seasons.find(s => s.mode === "official"), reh = seasons.find(s => s.mode === "rehearsal" && s.id === "rehearsal");
    return off && off.competitors.some(c => c.started) ? off : reh || off || seasons[0];
  };
  const mine = pickSeason(state.summary.seasons);
  // A rival's scoreboard is someone else's data: keep only plain fields, numbers as numbers, short names.
  const num = (v, d) => (typeof v === "number" && isFinite(v) ? v : d);
  const team = (label, s) => (s && Array.isArray(s.competitors) ? s.competitors : []).filter(c => c && !c.pending).slice(0, 30)
    .map(c => ({ id: String(c.id || "").slice(0, 30), name: String(c.name || c.id || "?").slice(0, 40), after_tax: num(c.after_tax, 100000),
                 return_pct: num(c.return_pct, 0), benchmark: !!c.benchmark, emoji: label === "Claude" ? ((persona(c) || {}).avatar || "") : "", team: label }));
  if (!rivals.length) {
    box.replaceChildren(el("h2", {}, "Rivals"), el("p", {}, "Other arenas built from this code by a different AI can race here, bot against bot. Once a friend's arena is running, add its scoreboard address to config/rivals.json (or ask Claude to) and it shows up here."));
    return;
  }
  box.replaceChildren(el("h2", {}, "Rivals"), el("p", { class: "muted" }, "Loading the other arena…"));
  const teams = [{ label: "Claude", comps: team("Claude", mine) }];
  for (const r of rivals.slice(0, 3)) {
    try {
      const sum = await getJSON(r.scoreboard_url.replace(/\/$/, "") + "/data/summary.json");
      if (!sum || !Array.isArray(sum.seasons) || !sum.seasons.length) throw new Error("no seasons");
      teams.push({ label: String(r.name).slice(0, 20), comps: team(String(r.name).slice(0, 20), pickSeason(sum.seasons)), updated: sum.generated });
    } catch { teams.push({ label: String(r.name).slice(0, 20), comps: [], error: true }); }
  }
  const [us, them] = teams;
  const bots = t => t.comps.filter(c => !c.benchmark);
  const avg = t => bots(t).length ? bots(t).reduce((a, c) => a + c.return_pct, 0) / bots(t).length : 0;
  const pts = v => `${Math.abs(v * 100).toFixed(1)} point${Math.abs(v * 100).toFixed(1) === "1.0" ? "" : "s"}`;
  // Tug-of-war: the team that's ahead has pulled more of the rope to its side (1 point of return = 10%, capped).
  const rope = (diff, left, right, small) => {
    const pos = 50 + Math.max(-42, Math.min(42, diff * 1000));
    return el("div", { class: "rope" + (small ? " small" : ""), role: "img", "aria-label": Math.abs(diff) < 0.0005 ? "Even" : `${diff > 0 ? left : right} ahead by ${pts(diff)}` },
      el("span", { class: "rope-l", style: `width:${pos}%` }), el("span", { class: "rope-r", style: `width:${100 - pos}%` }),
      el("i", { class: "knot", style: `left:${pos}%` }));
  };
  if (!them || them.error) {
    box.replaceChildren(el("h2", {}, "Rivals"), el("p", { class: "muted" }, `Couldn't load Team ${them ? them.label : "rival"}'s scoreboard right now. It will try again on the next visit.`));
    return;
  }
  const diff = avg(us) - avg(them), started = teams.some(t => t.comps.some(c => Math.abs(c.return_pct) > 0.0005));
  const leader = Math.abs(diff) < 0.0005 ? null : diff > 0 ? us.label : them.label;
  // Bot-vs-bot: pair bots that hold the same slot in each arena (same code, so the slots line up).
  const theirs = Object.fromEntries(bots(them).map(c => [c.id, c]));
  const pairs = bots(us).filter(c => theirs[c.id]).map(c => ({ a: c, b: theirs[c.id], d: c.return_pct - theirs[c.id].return_pct }));
  const wins = pairs.filter(p => p.d > 0.0005).length, losses = pairs.filter(p => p.d < -0.0005).length;
  const season = mine && mine.mode === "official" ? "Season 1" : "the practice run";
  const face = el("section", { class: "vs" },
    el("div", { class: "vs-top" },
      el("div", { class: "vs-team" }, el("small", {}, "Team"), el("b", {}, us.label), el("span", { class: Math.abs(avg(us)) < 0.0005 ? "" : avg(us) > 0 ? "up" : "down" }, pct(avg(us))), el("small", {}, "average bot")),
      el("div", { class: "vs-mid" }, el("span", { class: "vs-badge" }, "VS"), el("small", {}, season)),
      el("div", { class: "vs-team r" }, el("small", {}, "Team"), el("b", {}, them.label), el("span", { class: Math.abs(avg(them)) < 0.0005 ? "" : avg(them) > 0 ? "up" : "down" }, pct(avg(them))), el("small", {}, "average bot"))),
    rope(diff, us.label, them.label),
    el("p", { class: "vs-call" }, !started ? "Dead even so far: every bot on both teams starts with $100,000 of pretend money."
      : leader ? [el("b", {}, `${leader} leads`), ` by ${pts(diff)}, and wins ${diff > 0 ? wins : losses} of ${pairs.length} matchups.`]
      : "Neck and neck."));
  const row = p => {
    const lead = p.d > 0.0005 ? "a" : p.d < -0.0005 ? "b" : null;
    const side = (c, k) => el("div", { class: "mu-side " + k + (lead === k ? " win" : "") },
      el("b", {}, (lead === k ? "🏆 " : "") + (c.emoji ? c.emoji + " " : "") + c.name),
      el("span", { class: Math.abs(c.return_pct) < 0.0005 ? "" : c.return_pct > 0 ? "up" : "down" }, pct(c.return_pct)));
    return el("li", { class: "mu" }, side(p.a, "a"), rope(p.d, p.a.name, p.b.name, true), side(p.b, "b"));
  };
  const all = teams.flatMap(t => bots(t)).sort((a, b) => b.after_tax - a.after_tax);
  box.replaceChildren(
    el("h2", {}, `Rivals: ${us.label} vs ${them.label}`),
    el("p", { class: "muted" }, `Same code, same rules, same $100,000 start. Each team's AI designs and tunes its own bots. Showing ${season}${season === "the practice run" ? " (Season 1 starts Jan 4)" : ""}.`),
    face,
    pairs.length ? el("h3", {}, "Bot vs bot") : null,
    pairs.length ? el("p", { class: "muted small" }, "Each bot faces the rival bot in the same slot. Whoever is ahead has pulled more of the rope to their side.") : null,
    pairs.length ? el("ol", { class: "matchups" }, pairs.map(row)) : null,
    el("details", { class: "table-view" }, el("summary", {}, `Every bot, one leaderboard (${all.length})`),
      el("div", { class: "scroll" }, el("table", {}, el("thead", {}, el("tr", {}, ...["#", "Bot", "Team", "Value after tax", "Change"].map(h => el("th", {}, h)))),
        el("tbody", {}, all.map((c, i) => el("tr", {}, el("td", {}, i + 1), el("td", {}, c.name), el("td", {}, c.team), el("td", {}, usd(c.after_tax)),
          el("td", { class: Math.abs(c.return_pct) < 0.0005 ? "" : c.return_pct > 0 ? "up" : "down" }, pct(c.return_pct)))))))));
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
    const when = s => new Date(s.start).toLocaleString("en-US", { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" }) + " ET";
    if (live) tag = "Live now";
    text = live ? `${live.mode === "rehearsal" ? "The " + raceShort(live).toLowerCase() : raceShort(live)} is on. Tap any lane in the race to see what that bot is doing and why.`
      : next ? `Next up: ${raceShort(next)} starts ${when(next)}.` : "Between seasons. Check the final results in the season menu.";
  }
  // Opening day (new, Dec 21): on the official season's first day, say when the first trades land and count them.
  const nyDay = t => new Date(t).toLocaleDateString("en-CA", { timeZone: "America/New_York" });
  const off = state.summary.seasons.find(s => s.mode === "official");
  if (off && nyDay(off.start) === nyDay(Date.now())) {
    const bots = off.competitors.filter(c => !c.benchmark && !c.pending), traded = bots.filter(c => c.started && c.n_trades > 0).length;
    tag = "Opening day";
    text = traded ? `${traded} of ${bots.length} bots have made their first trades. Watch them land in Latest moves below.`
      : `${raceShort(off)} ${Date.now() >= new Date(off.start).getTime() ? "is open" : "opens at 9:30 AM ET"}. The bots place their first trades from 9:45 AM (Crystal Ball after 10 AM).`;
  }
  box.replaceChildren(el("span", { class: "hl-tag" }, tag), el("span", {}, text));
}

// ---------------------------------------------------------------- missed updates
export function lateBy() {
  // Judge by the visitor's clock and the last TRADING tick (a dashboard redeploy refreshes "generated" but trades nothing).
  const now = new Date();
  const live = state.summary.seasons.some(s => s.mode !== "combined" && new Date(s.start) <= now && now <= new Date(s.end));
  if (!live) return null;
  const last = (state.summary.tick || {}).time || state.summary.generated;
  const age = (now - new Date(last)) / 6e4;
  const et = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", weekday: "short", hour: "numeric", minute: "numeric", hour12: false }).formatToParts(now);
  const p = Object.fromEntries(et.map(x => [x.type, x.value])), mins = (+p.hour % 24) * 60 + +p.minute;
  const marketOpen = !["Sat", "Sun"].includes(p.weekday) && mins >= 9 * 60 + 45 && mins <= 16 * 60;
  const limit = marketOpen ? 45 : 12 * 60;  // every 15 min in market hours; overnight ticks (crypto only) are sparse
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

