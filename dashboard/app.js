/* AI Trading Arena dashboard. Vanilla JS, no dependencies.
   Data: data/summary.json (small, loads first), data/<season>/<id>.json and
   data/backtest.json (lazy). All data text is set via textContent. */
"use strict";

const SVGNS = "http://www.w3.org/2000/svg";
const state = { summary: null, season: null, basis: "after_tax", details: {}, backtest: null, highlight: "" };

// ---------------------------------------------------------------- helpers
function el(tag, attrs = {}, ...kids) {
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
function svg(tag, attrs = {}, ...kids) {
  const n = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  for (const c of kids.flat()) if (c) n.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return n;
}
const usd = (v, d = 0) => (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
const usdK = v => Math.abs(v) >= 1e6 ? usd(v / 1e6, 2) + "M" : Math.abs(v) >= 1e4 ? usd(v / 1e3, 0) + "K" : usd(v);
const pct = (v, d = 1) => Math.abs(v) < 0.5 * 10 ** -(d + 2) ? (0).toFixed(d) + "%" : (v > 0 ? "+" : "") + (v * 100).toFixed(d) + "%";
// Race lanes: one decimal near the start, rounded toward $100,000 from below, so $99,984 reads "$99.9K", not "$100K".
const laneK = (v, start = 100000) => {
  if (Math.abs(v) < 1e4 || Math.abs(v) >= 1e6) return usdK(v);
  const k = (v < start ? Math.floor(v / 100) : Math.round(v / 100)) / 10;
  return usd(k, k % 1 ? 1 : 0) + "K";
};
// A gap in dollars against the S&P 500, never "-$0".
const vsSP = d => Math.abs(d) < 0.5 ? "about even with the S&P 500" : `${d > 0 ? "+" : "-"}${usdK(Math.abs(d))} vs S&P`;
// Tiny changes get two decimals, so a near-tie doesn't read "0.0%" for everyone.
const pctFine = v => pct(v, Math.abs(v) < 0.01 ? 2 : 1);
// SVG charts are drawn at about their on-screen width, so 11px text stays 11px on a phone instead of shrinking.
// The Bots tab puts these charts in the wider of two columns above 800px (see .bot-grid), so size for that column.
const chartW = (max = 640) => {
  const vw = document.documentElement.clientWidth || 1000, main = Math.min(1100, vw) - 32;
  return Math.round(Math.min(max, Math.max(300, (vw > 800 ? (main - 12) * 1.6 / 2.6 : main) - 30)));
};
const narrow = () => (document.documentElement.clientWidth || 1000) <= 600;
const color = slot => `var(--series-${slot || 0})`;
// Identity never rests on color alone (some viewers are red-green color blind):
// every bot also has its own line pattern and marker shape, every line is named
// at its end, and any player can be put in focus (everyone else turns gray).
// Family players can outnumber the palette, so they are gray until focused;
// a focused family player is a thick ink line with star markers.
const MARKS = { 0: { shape: null, dash: "5 4" }, 1: { shape: "circle", dash: "" }, 2: { shape: "square", dash: "10 4" },
  3: { shape: "triangle", dash: "10 3 2 3" }, 4: { shape: "diamond", dash: "1.5 4" },
  5: { shape: "tri-down", dash: "14 3 2 3 2 3" }, 6: { shape: "plus", dash: "5 2" }, 7: { shape: "hex", dash: "2 2 8 2" } };  // whale, crystal ball, claude
const isFocus = c => !!state.highlight && c.id === state.highlight;
const isContext = c => state.highlight ? !isFocus(c) && !c.benchmark : c.color_slot == null;  // the S&P stays as the yardstick
const colorOf = c => isContext(c) ? "var(--series-ctx)" : c.color_slot == null ? "var(--series-hl)" : color(c.color_slot);
const markOf = c => isContext(c) ? { shape: null, dash: "" } : c.color_slot == null ? { shape: "star", dash: "" } : (MARKS[c.color_slot] || MARKS[0]);
function shape(kind, x, y, r, fill) {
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
function key(c) {
  const m = markOf(c), col = colorOf(c);
  return svg("svg", { class: "key", viewBox: "0 0 30 12", width: 30, height: 12, "aria-hidden": "true" },
    svg("line", { x1: 1, x2: 29, y1: 6, y2: 6, stroke: col, "stroke-width": 2, "stroke-dasharray": m.dash, "stroke-linecap": m.dash.startsWith("1.5") ? "round" : "butt" }),
    m.shape ? shape(m.shape, 15, 6, 4, col) : null);
}
const fmtDate = t => new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric" });
const fmtDT = t => new Date(t).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

async function getJSON(path) {
  const r = await fetch(path + (path.includes("?") ? "&" : "?") + "t=" + Date.now());
  if (!r.ok) throw new Error(path + " " + r.status);
  return r.json();
}


// ---------------------------------------------------------------- which race am I looking at?
// Plain names, dates on the button, one sentence of context. No menu: a finished practice run disappears once the
// real race starts, and with only one race left the switch hides itself.
const raceShort = s => s.mode === "rehearsal" ? (s.id.startsWith("family") ? "League practice" : "Practice run")
  : s.mode === "family" ? "The League" : s.mode === "combined" ? s.name : (s.name.split(":")[0] || s.name);
const nyDate = t => new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "America/New_York" });
const raceDates = s => `${nyDate(s.start)} to ${nyDate(s.end)}`;
// Status from the visitor's clock, not the (possibly hours-old) data.
const raceStatus = s => { const n = Date.now(); return n < new Date(s.start) ? "upcoming" : n > new Date(s.end) ? "finished" : "live"; };
function raceAbout(s) {
  const start = nyDate(s.start);
  if (s.mode === "rehearsal") return raceStatus(s) === "finished"
    ? "The practice run is over. These were warm-up results; the real race started fresh."
    : "A two-week warm-up on real prices, so problems get fixed before the real race. Scores are thrown away and everyone restarts at $100,000 on " + nyDate(new Date(s.end).getTime() + 6e4) + ".";
  if (raceStatus(s) === "upcoming") return `The real race. Everyone starts with $100,000 of pretend money on ${start} and races until ${nyDate(s.end)}.`;
  const who = s.mode === "family" ? "player" : "bot";
  if (raceStatus(s) === "live") return `The real race, ${raceDates(s)}. Every ${who} started with $100,000 of pretend money.`;
  return `Final results of the race that ran ${raceDates(s)}.`;
}
function visibleRaces(seasons) {
  const realStarted = seasons.some(s => s.mode !== "rehearsal" && raceStatus(s) !== "upcoming");
  return seasons.filter(s => !(s.mode === "rehearsal" && raceStatus(s) === "finished" && realStarted));
}
function raceSwitch(races, current, onPick) {
  const wrap = el("div", { class: "race-switch" });
  if (races.length > 1) wrap.append(el("div", { class: "seg", role: "group", "aria-label": "Which race" },
    races.map(s => el("button", { type: "button", "aria-pressed": String(s.id === current.id), onclick: () => onPick(s.id) },
      el("b", {}, raceShort(s)), el("span", { class: "rs-dates" }, raceDates(s))))));
  wrap.append(el("p", { class: "rs-about" }, races.length > 1 ? "" : [el("b", {}, raceShort(current)), ` (${raceDates(current)}). `], raceAbout(current)));
  return wrap;
}

// ---------------------------------------------------------------- boot
async function boot() {
  try {
    state.summary = await getJSON("data/summary.json");
  } catch (e) {
    document.getElementById("cards").replaceChildren(el("p", { class: "empty" }, "No data yet. The first trading tick will create it."));
    return;
  }
  // The League's seasons (and its practice run) live on The League tab, not here.
  const seasons = visibleRaces(state.summary.seasons.filter(s => s.mode !== "family" && !s.id.startsWith("family")));
  state.races = seasons;
  // Open on what's happening now, judged by the visitor's clock (the data may be hours old):
  // the race under way, else the next one to start, else the most recent results.
  const now = Date.now(), t = x => new Date(x).getTime();
  const pick = seasons.filter(s => t(s.start) <= now && now <= t(s.end)).sort((a, b) => (b.mode === "official") - (a.mode === "official"))[0]
    || seasons.filter(s => t(s.start) > now).sort((a, b) => t(a.start) - t(b.start))[0]
    || [...seasons].sort((a, b) => t(b.end) - t(a.end))[0];
  document.querySelectorAll("[data-basis]").forEach(b => b.onclick = () => {
    state.basis = b.dataset.basis;
    document.querySelectorAll("[data-basis]").forEach(x => x.setAttribute("aria-pressed", x === b));
    drawCurve();
  });
  document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => showTab(b.dataset.tab));
  document.getElementById("detail-close").onclick = () => (document.getElementById("detail").hidden = true);
  renderHealth();
  renderReport();
  renderHeadline();
  renderGlossary();
  tabHints();
  tabsA11y();
  renderIntro();
  if ((state.summary.rivals || []).length) { document.getElementById("rivals-wrap").hidden = false; renderRivals(); }
  document.addEventListener("click", e => { if (!e.target.closest(".term")) document.getElementById("gloss").hidden = true; });
  await selectSeason(pick.id);
  route();
  addEventListener("hashchange", route);
}

// Shareable links (new, Dec 21): #bots, #league, #predictions, #learn, #about, or a bot's id (#moonshot) open that
// view directly, so a link in the family chat lands in the right place.
const HASH_OF = { board: "", family: "league" }, TAB_OF = { league: "family", bots: "bots", predictions: "predictions", learn: "learn", about: "about" };
function setHash(name) {
  const h = name in HASH_OF ? HASH_OF[name] : name;
  if (("#" + h) === location.hash || (!h && !location.hash)) return;
  try { history.replaceState(null, "", h ? "#" + h : location.pathname + location.search); } catch (e) {}
}
function route() {
  const h = decodeURIComponent(location.hash.slice(1));
  if (!h) return;
  const bot = state.season && state.season.competitors.find(c => c.id === h && !c.benchmark);
  state.routing = true;
  if (bot) { state.botPick = bot.id; showTab("bots"); }
  else if (TAB_OF[h]) showTab(TAB_OF[h]);
  state.routing = false;
  if (bot) setHash(bot.id);
}
function showTab(name) {
  document.querySelectorAll(".tabs button").forEach(b => { b.setAttribute("aria-selected", b.dataset.tab === name); b.tabIndex = b.dataset.tab === name ? 0 : -1; });
  document.querySelectorAll(".tab").forEach(t => (t.hidden = t.id !== "tab-" + name));
  const btn = document.querySelector(`.tabs button[data-tab="${name}"]`);
  if (btn) btn.scrollIntoView({ block: "nearest", inline: "center", behavior: "smooth" });
  if (!state.routing) setHash(name === "bots" ? state.botPick || "bots" : name);
  if (name === "bots") { renderBots(); renderOdds(); }
  if (name === "predictions") renderPredictions();
  if (name === "learn") renderLearn();
  if (name === "family") renderFamily();
}

// Keyboard and screen readers: real tabs (arrow keys move between them) and labelled panels.
function tabsA11y() {
  const btns = [...document.querySelectorAll(".tabs button")];
  btns.forEach((b, i) => {
    b.id = "tabbtn-" + b.dataset.tab;
    b.setAttribute("aria-controls", "tab-" + b.dataset.tab);
    b.tabIndex = b.getAttribute("aria-selected") === "true" ? 0 : -1;
    const panel = document.getElementById("tab-" + b.dataset.tab);
    if (panel) { panel.setAttribute("role", "tabpanel"); panel.setAttribute("aria-labelledby", b.id); }
    b.addEventListener("keydown", e => {
      const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (k) { e.preventDefault(); const n = btns[(i + k + btns.length) % btns.length]; n.focus(); showTab(n.dataset.tab); }
      if (e.key === "Home" || e.key === "End") { e.preventDefault(); const n = e.key === "Home" ? btns[0] : btns[btns.length - 1]; n.focus(); showTab(n.dataset.tab); }
    });
  });
}

// First visit: a three-step intro, dismissible, remembered on this device only.
function renderIntro() {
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

// Phone: fade the edges of the tab bar and show arrows when more tabs are off screen.
function tabHints() {
  const nav = document.querySelector(".tabs"), wrap = document.querySelector(".tabs-wrap");
  if (!nav || !wrap) return;
  const upd = () => {
    wrap.classList.toggle("can-left", nav.scrollLeft > 4);
    wrap.classList.toggle("can-right", nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 4);
  };
  nav.addEventListener("scroll", upd, { passive: true });
  window.addEventListener("resize", upd);
  wrap.querySelectorAll(".tab-arrow").forEach(a => a.onclick = () => nav.scrollBy({ left: (a.dataset.dir === "left" ? -1 : 1) * nav.clientWidth * 0.7, behavior: "smooth" }));
  upd();
}

async function selectSeason(id) {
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
  renderMoves();
  const comps = state.season.competitors.filter(c => c.started);
  await Promise.all(comps.map(async c => {
    const key = id + "/" + c.id;
    if (!state.details[key]) {
      try { state.details[key] = await getJSON(`data/${c.detail || id + "/" + c.id + ".json"}`); } catch { state.details[key] = { curve: [], trades: [] }; }
    }
  }));
  renderRace();   // now that curves are loaded, the replay slider can appear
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
function renderMeta() {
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

function renderCards() {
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

function sparkline(c) {
  const v = c.spark || [];
  if (v.length < 2) return null;
  const min = Math.min(...v), max = Math.max(...v), w = 200, h = 28, pad = 2;
  const pts = v.map((y, i) => `${(i / (v.length - 1)) * w},${h - pad - ((y - min) / (max - min || 1)) * (h - 2 * pad)}`).join(" ");
  return svg("svg", { class: "spark", viewBox: `0 0 ${w} ${h}`, preserveAspectRatio: "none", "aria-hidden": "true" },
    svg("polyline", { points: pts, fill: "none", stroke: colorOf(c), "stroke-width": 2, "vector-effect": "non-scaling-stroke", "stroke-dasharray": markOf(c).dash }));
}

// ---------------------------------------------------------------- main curve
function seriesFor(season) {
  return season.competitors.filter(c => c.started).map(c => {
    const d = state.details[season.id + "/" + c.id] || { curve: [] };
    const idx = state.basis === "equity" ? 1 : 2;
    return { id: c.id, name: c.name, c, dashed: c.benchmark, points: d.curve.map(p => [Date.parse(p[0]), p[idx]]) };
  }).filter(s => s.points.length);
}

function drawCurve() {
  const box = document.getElementById("curve");
  const series = seriesFor(state.season);
  renderHighlightPicker();
  const named = series.filter(s => !isContext(s.c)), ctx = series.length - named.length;
  document.getElementById("legend").replaceChildren(...named.map(s =>
    el("button", { class: "leg" + (isFocus(s.c) ? " on" : ""), "aria-pressed": isFocus(s.c), title: "Tap to focus on this line", onclick: () => setHighlight(isFocus(s.c) ? "" : s.c.id) }, key(s.c), s.name)),
    ...[ctx ? el("span", { class: "leg muted" }, el("span", { class: "swatch", style: "background:var(--series-ctx)" }), `${ctx} other${ctx > 1 ? "s" : ""} in gray (tap the chart, or pick one in Focus on)`) : null].filter(Boolean));
  if (!series.length || series.every(s => s.points.length < 2)) {
    box.classList.add("is-empty");
    box.replaceChildren(el("p", { class: "empty" }, state.season.status === "upcoming" ? "The chart fills in once trading starts." : "Waiting for more data points."));
    document.getElementById("curve-table").replaceChildren();
    return;
  }
  const goalLines = state.season.competitors.filter(c => c.goal && c.started && !isContext(c)).map(c => ({ v: c.goal, col: colorOf(c) }));
  box.classList.remove("is-empty");
  lineChart(box, series, { start: state.season.starting_cash, goals: goalLines });
  curveTable(series);
}

function renderHighlightPicker() {
  const sel = document.getElementById("highlight"), all = state.season.competitors.filter(c => c.started);
  document.getElementById("highlight-wrap").hidden = all.length < 2;
  if (state.highlight && !all.some(c => c.id === state.highlight)) state.highlight = "";
  sel.replaceChildren(el("option", { value: "" }, "Everyone"),
    ...[...all].sort((a, b) => a.name.localeCompare(b.name)).map(c => el("option", { value: c.id, selected: c.id === state.highlight }, c.name)));
  sel.onchange = () => setHighlight(sel.value);
}

function setHighlight(id) {
  state.highlight = id;
  state.userFocus = true;
  renderCards();
  drawCurve();
}

function niceTicks(min, max, n = 5) {
  const span = max - min || 1, step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => span / s <= n) || mag * 10;
  const out = [];
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) out.push(v);
  return out;
}

function lineChart(box, series, opts) {
  const W = box.clientWidth || 600, H = box.clientHeight || 300, m = { l: 56, r: 92, t: 10, b: 26 };
  const xs = series.flatMap(s => s.points.map(p => p[0])), ys = series.flatMap(s => s.points.map(p => p[1]));
  let ymin = Math.min(...ys, opts.start), ymax = Math.max(...ys, opts.start);
  const padY = (ymax - ymin) * 0.08 || ymax * 0.02; ymin -= padY; ymax += padY;
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const X = t => m.l + ((t - x0) / (x1 - x0 || 1)) * (W - m.l - m.r);
  const Y = v => m.t + (1 - (v - ymin) / (ymax - ymin)) * (H - m.t - m.b);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Portfolio value over time" });
  const grid = svg("g", { class: "grid" }), axis = svg("g", { class: "axis" });
  for (const v of niceTicks(ymin, ymax)) {
    grid.append(svg("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v) }));
    axis.append(svg("text", { x: m.l - 8, y: Y(v) + 4, "text-anchor": "end" }, usdK(v)));
  }
  const nx = Math.max(2, Math.floor((W - m.l - m.r) / 90));
  let lastLbl = "";
  for (let i = 0; i <= nx; i++) {
    const t = x0 + (i / nx) * (x1 - x0), lbl = fmtDate(t);
    if (lbl !== lastLbl) axis.append(svg("text", { x: X(t), y: H - 6, "text-anchor": "middle" }, lbl));   // no "Dec 22, Dec 22"
    lastLbl = lbl;
  }
  root.append(grid, axis);
  root.append(svg("line", { x1: m.l, x2: W - m.r, y1: Y(opts.start), y2: Y(opts.start), stroke: "var(--text-secondary)", "stroke-width": 1, "stroke-dasharray": "2 3", opacity: 0.7 }));
  for (const g of opts.goals || []) if (g.v <= ymax) root.append(svg("line", { x1: m.l, x2: W - m.r, y1: Y(g.v), y2: Y(g.v), stroke: g.col, "stroke-width": 1, "stroke-dasharray": "6 4", opacity: 0.6 }));
  // Context lines first, so the named and highlighted lines sit on top.
  for (const s of [...series].sort((a, b) => isContext(b.c) - isContext(a.c) || (a.c.id === state.highlight) - (b.c.id === state.highlight))) {
    const d = s.points.map((p, i) => (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join("");
    const mk = markOf(s.c), col = colorOf(s.c);
    root.append(svg("path", { d, fill: "none", stroke: col, "stroke-width": isFocus(s.c) ? 3 : isContext(s.c) ? 1.5 : 2, "stroke-linejoin": "round", "stroke-linecap": mk.dash.startsWith("1.5") ? "round" : "butt", "stroke-dasharray": mk.dash }));
    // Markers along the line (about 8 per line, always one at the end) so each bot reads by shape too.
    if (mk.shape) {
      const n = s.points.length, k = Math.max(1, Math.ceil(n / 8));
      for (let i = n - 1; i >= 0; i -= k) root.append(shape(mk.shape, X(s.points[i][0]), Y(s.points[i][1]), isFocus(s.c) ? 5 : 4, col));
    }
  }
  // Direct labels at line ends. When lines bunch up, the focused line, the S&P 500 and the leaders get a label;
  // a label that would overlap one already placed is left out (the tooltip and the legend still name every line).
  const lastV = s => s.points[s.points.length - 1][1];
  const ends = series.filter(s => !isContext(s.c)).map(s => ({ s, y: Y(lastV(s)) }))
    .sort((a, b) => isFocus(b.s.c) - isFocus(a.s.c) || b.s.c.benchmark - a.s.c.benchmark || lastV(b.s) - lastV(a.s));
  const placed = [], bottom = H - m.b;
  for (const e of ends) if (e.y <= bottom && placed.every(p => Math.abs(p.y - e.y) >= 13)) placed.push(e);
  const hidden = ends.length - placed.length;
  for (const e of placed) root.append(svg("text", { x: W - m.r + 6, y: e.y + 4, "font-size": 11, fill: "var(--text-primary)" }, e.s.name.replace(" (buy & hold)", "")));
  if (hidden) {
    const free = [bottom, m.t + 8].find(y => placed.every(p => Math.abs(p.y - y) >= 13));
    if (free != null) root.append(svg("text", { x: W - m.r + 6, y: free + 4, "font-size": 11, fill: "var(--text-secondary)" }, `+${hidden} more: tap`));
  }
  // Crosshair + tooltip.
  const cross = svg("line", { y1: m.t, y2: H - m.b, stroke: "var(--text-secondary)", "stroke-width": 1, visibility: "hidden" });
  const dots = series.map(s => svg("circle", { r: 4, fill: colorOf(s.c), stroke: "var(--surface-1)", "stroke-width": 2, visibility: "hidden" }));
  const hit = svg("rect", { x: m.l, y: 0, width: W - m.l - m.r, height: H, fill: "transparent" });
  root.append(cross, ...dots, hit);
  const tip = document.getElementById("tip");
  const move = ev => {
    const r = root.getBoundingClientRect();
    const px = ((ev.clientX - r.left) / r.width) * W;
    const t = x0 + ((px - m.l) / (W - m.l - m.r)) * (x1 - x0);
    const rows = [];
    series.forEach((s, i) => {
      let best = s.points[0];
      for (const p of s.points) if (Math.abs(p[0] - t) < Math.abs(best[0] - t)) best = p;
      dots[i].setAttribute("cx", X(best[0])); dots[i].setAttribute("cy", Y(best[1])); dots[i].setAttribute("visibility", "visible");
      rows.push([s, best]);
    });
    cross.setAttribute("x1", X(rows[0][1][0])); cross.setAttribute("x2", X(rows[0][1][0])); cross.setAttribute("visibility", "visible");
    rows.sort((a, b) => b[1][1] - a[1][1]);
    tip.replaceChildren(el("div", { class: "muted" }, fmtDT(rows[0][1][0])), ...rows.map(([s, p]) =>
      el("div", { class: "row" }, el("span", {}, key(s.c), s.name), el("strong", {}, usd(p[1])))));
    tip.hidden = false;
    const tx = Math.min(window.innerWidth - tip.offsetWidth - 8, ev.clientX + 14);
    tip.style.left = tx + "px"; tip.style.top = Math.max(8, ev.clientY - tip.offsetHeight - 12) + "px";
  };
  const leave = () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); dots.forEach(d => d.setAttribute("visibility", "hidden")); };
  hit.addEventListener("pointermove", move);
  hit.addEventListener("pointerdown", move);
  hit.addEventListener("pointerleave", leave);
  box.replaceChildren(root);
}

function curveTable(series) {
  const days = new Map();
  for (const s of series) for (const p of s.points) {
    const d = new Date(p[0]).toISOString().slice(0, 10);
    if (!days.has(d)) days.set(d, {});
    days.get(d)[s.id] = p[1];
  }
  const rows = [...days.entries()].slice(-30).reverse();
  document.getElementById("curve-table").replaceChildren(el("div", { class: "scroll" }, el("table", {},
    el("thead", {}, el("tr", {}, el("th", {}, "Date"), ...series.map(s => el("th", {}, s.name)))),
    el("tbody", {}, rows.map(([d, v]) => el("tr", {}, el("td", {}, d), ...series.map(s => el("td", {}, v[s.id] != null ? usd(v[s.id]) : ""))))))));
}

// ---------------------------------------------------------------- detail
function openDetail(c) {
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
      el("tbody", {}, c.positions.map(p => el("tr", {}, el("td", {}, p.sym), el("td", {}, p.qty), el("td", {}, usd(p.price, 2)), el("td", {}, usd(p.value)),
        el("td", {}, (p.weight * 100).toFixed(1) + "%"), el("td", { class: p.unrealized >= 0 ? "up" : "down" }, usd(p.unrealized)))))))
      : el("p", { class: "muted" }, "All cash."));
    const d = state.details[state.season.id + "/" + c.id];
    const trades = (d && d.trades) || [];
    if (trades.length) body.push(el("h3", {}, "Why did it do that?"),
      el("ul", { class: "why" }, trades.slice(0, 5).map(x => el("li", {}, el("b", {}, fmtDT(x.time) + ": "), why(x, c)))));
    body.push(el("h3", {}, "Recent trades"), trades.length ? el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["When", "Side", "Symbol", "Qty", "Price", "Fees", "Gain", "Why"].map(h => el("th", {}, h)))),
      el("tbody", {}, trades.slice(0, 50).map(x => el("tr", {}, el("td", {}, fmtDT(x.time)), el("td", {}, x.side), el("td", {}, x.sym), el("td", {}, x.qty),
        el("td", {}, usd(x.price, 2)), el("td", {}, usd(x.fees, 2)), el("td", { class: (x.gain || 0) >= 0 ? "up" : "down" }, x.gain != null ? usd(x.gain) : ""), el("td", {}, why(x, c)))))))
      : el("p", { class: "muted" }, "No trades yet."));
  }
  document.getElementById("detail-body").replaceChildren(...body);
  panel.hidden = false;
  panel.scrollIntoView({ behavior: "smooth", block: "start" });
}
// Phones: a wide table turns into one small card per row, each value labeled with its column name (see .stack in
// style.css). The labels are copied from the table's own header, as text.
function stack(table) {
  const hs = [...table.querySelectorAll("thead th")].map(h => h.textContent.trim());
  for (const tr of table.querySelectorAll("tbody tr")) [...tr.children].forEach((td, i) => { if (hs[i] && !td.hasAttribute("colspan")) td.setAttribute("data-label", hs[i]); });
  table.classList.add("stack");
  return table;
}
const kv = (k, v) => el("div", {}, el("small", {}, k), el("b", {}, v));

// ---------------------------------------------------------------- odds
async function renderOdds() {
  if (!state.backtest) {
    try { state.backtest = await getJSON("data/backtest.json"); } catch { document.getElementById("odds-intro").textContent = "No backtest yet."; return; }
  }
  const bt = state.backtest, comps = state.summary.seasons.find(s => s.mode === "official").competitors;
  document.getElementById("odds-intro").textContent =
    `Each strategy was run on every 3-month stretch (${bt.window_days} trading days) from 2014 to ${bt.data_end}, starting with $100,000, with real costs and taxes. Updated ${fmtDT(bt.generated)}.`;
  const pf = c => bt.portfolios[c.id];
  const fmtP = v => v === null || v === undefined ? "n/a" : (v * 100).toFixed(1) + "%";
  // Nine columns: on a phone it scrolls sideways (with an edge shadow) and the bot's name stays pinned on the left.
  document.getElementById("odds-table").replaceChildren(el("div", { class: "scroll" }, (el("table", { class: "pin1" },
    el("thead", {}, el("tr", {}, ...["Competitor", "Hit goal", "Made money", "Lost half", "Median", "Bad case (10%)", "Good case (90%)", "Long run / yr", "Worst drop"].map(h => el("th", {}, h)))),
    el("tbody", {}, comps.filter(pf).map(c => {
      const w = pf(c).windows_all, f = pf(c).full_run;
      return el("tr", {}, el("td", {}, key(c), c.name),
        el("td", {}, fmtP(w.hit_goal)), el("td", {}, fmtP(w.profit)), el("td", {}, fmtP(w.lose_half)), el("td", {}, usd(w.median)),
        el("td", {}, usd(w.p10)), el("td", {}, usd(w.p90)), el("td", {}, pct(f.cagr)), el("td", {}, pct(f.max_dd, 0)));
    }), comps.filter(c => !pf(c) && !c.benchmark).map(c => el("tr", { class: "pending-row" }, el("td", {}, key(c), c.name),
      el("td", { colspan: 8, class: "muted" }, c.pending ? "Backtest in progress: being built and tested now. Results here by Jan 2."
        : c.strategy === "claude" ? "Can't be backtested: Claude makes a fresh judgment call each night with that day's news, and the past can't be replayed without knowing what happened next."
        : "Backtest waiting for its history download. Results appear after the next nightly run."))))))));
  document.getElementById("odds-hists").replaceChildren(...comps.filter(pf).map(c => histogram(c, pf(c))));
}

function histogram(c, p) {
  const vals = p.outcomes, goal = p.goal, W = 260, H = 120, m = { l: 4, r: 4, t: 6, b: 18 };
  const lo = Math.min(...vals, 50000), hi = Math.max(...vals, goal ? Math.min(goal, Math.max(...vals) * 1.5) : 0, 130000);
  const nb = 24, bw = (hi - lo) / nb, bins = new Array(nb).fill(0);
  for (const v of vals) bins[Math.min(nb - 1, Math.max(0, Math.floor((v - lo) / bw)))]++;
  const maxB = Math.max(...bins), X = v => m.l + ((v - lo) / (hi - lo)) * (W - m.l - m.r), bh = v => (v / maxB) * (H - m.t - m.b);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${c.name}: how every past 3-month stretch ended` });
  bins.forEach((b, i) => {
    if (!b) return;
    const x = X(lo + i * bw) + 1, w = Math.max(1, X(lo + (i + 1) * bw) - X(lo + i * bw) - 2);
    const r = svg("rect", { x, y: H - m.b - bh(b), width: w, height: bh(b), rx: 2, fill: color(c.color_slot) });
    r.append(svg("title", {}, `${usdK(lo + i * bw)} to ${usdK(lo + (i + 1) * bw)}: ${b} stretches`));
    root.append(r);
  });
  root.append(svg("line", { x1: X(100000), x2: X(100000), y1: m.t, y2: H - m.b, stroke: "var(--text-secondary)", "stroke-dasharray": "2 3" }));
  if (goal && goal <= hi) root.append(svg("line", { x1: X(goal), x2: X(goal), y1: m.t, y2: H - m.b, stroke: "var(--text-primary)", "stroke-dasharray": "5 3" }));
  const ax = svg("g", { class: "axis" });
  ax.append(svg("text", { x: m.l, y: H - 4 }, usdK(lo)), svg("text", { x: W - m.r, y: H - 4, "text-anchor": "end" }, usdK(hi)),
    X(100000) - m.l > 36 && W - m.r - X(100000) > 36 ? svg("text", { x: X(100000), y: H - 4, "text-anchor": "middle" }, "$100K") : null);
  root.append(ax);
  const w = p.windows_all;
  return el("div", { class: "m" }, el("h3", {}, key(c), c.name),
    root, el("div", { class: "muted", style: "font-size:12px" }, goal ? `Reached ${usdK(goal)} in ${(w.hit_goal * 100).toFixed(1)}% of 3-month stretches` : `Made money in ${(w.profit * 100).toFixed(0)}% of 3-month stretches`));
}

// ---------------------------------------------------------------- report + health
function renderReport() {
  const r = state.summary.report, box = document.getElementById("report");
  if (!r) { box.replaceChildren(el("p", { class: "muted" }, "Claude's first daily report appears after the first trading day.")); return; }
  box.replaceChildren(el("p", { class: "muted" }, "Report for " + r.date), ...markdown(r.markdown));
}

function markdown(src) {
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

function renderHealth() {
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

// ---------------------------------------------------------------- personalities
const persona = c => (state.summary.personalities || {})[c.id];
const avatar = c => persona(c) ? el("span", { class: "av", "aria-hidden": "true" }, persona(c).avatar) : null;
function diaryLine(c) {
  const d = state.summary.diary, line = d && d.lines[c.id];
  return line ? el("p", { class: "diary" }, el("span", { class: "muted" }, `Diary, ${fmtDate(d.date + "T12:00:00")}: `), `"${line}"`) : null;
}

// ---------------------------------------------------------------- race track
// Every bot races to its own finish line (its goal). The left quarter of each lane is
// the danger zone, $0 to $100,000; the start line is at the quarter mark. A gray tick
// in each lane shows where that bot would be if it had just bought the S&P 500.
const RACE_START = 25;
function lanePos(v, start, goal) {
  if (v <= start) return Math.max(0, (v / start) * RACE_START);
  return RACE_START + (100 - RACE_START) * Math.min(1, (v - start) / ((goal || start * 1.5) - start));
}
// Both take the season being drawn: the League tab draws its own season, not the bots' one in state.season.
function replayDays(s = state.season) {
  const days = new Set();
  for (const c of s.competitors.filter(c => c.started)) {
    const d = state.details[s.id + "/" + c.id];
    for (const p of (d && d.curve) || []) days.add(p[0].slice(0, 10));
  }
  return [...days].sort();
}
function valueOn(c, day, s = state.season) {
  if (!day) return c.after_tax;
  const d = state.details[s.id + "/" + c.id], pts = (d && d.curve) || [];
  let v = c.started ? s.starting_cash : c.after_tax;
  for (const p of pts) { if (p[0].slice(0, 10) <= day) v = p[2]; else break; }
  return v;
}
function renderRace(s = state.season, box = document.getElementById("race")) {
  const anyStarted = s.competitors.some(c => c.started);
  const days = anyStarted ? replayDays(s) : [];
  if (state.replay && state.replay.season !== s.id) state.replay = null;
  const lanesBox = el("div", { class: "lanes" });
  const drawLanes = day => {
    const start = s.starting_cash, bench = s.competitors.find(c => c.benchmark && c.started);
    const spRet = bench ? valueOn(bench, day, s) / start - 1 : null;
    const lanes = [...s.competitors].sort((a, b) => !!a.pending - !!b.pending || valueOn(b, day, s) - valueOn(a, day, s));
    lanesBox.replaceChildren(...lanes.map(c => {
      const v = valueOn(c, day, s), pos = lanePos(v, start, c.goal), m = markOf(c);
      const marker = svg("svg", { class: "racer", viewBox: "-8 -8 16 16", width: 18, height: 18, style: `left:${pos}%` }, shape(m.shape || "circle", 0, 0, 6, colorOf(c)));
      const ghost = spRet !== null && !c.benchmark ? el("span", { class: "ghost", title: "Where the S&P 500 would have it", style: `left:${lanePos(start * (1 + spRet), start, c.goal)}%` }) : null;
      return el("button", { class: "lane" + (c.pending ? " pending" : ""), onclick: () => openQuick(c), "aria-label": `${c.name}: ${usd(v)} after tax` },
        el("span", { class: "lane-name" }, key(c), avatar(c), c.name.replace(" (buy & hold)", "")),
        el("span", { class: "track" }, el("span", { class: "danger" }), el("span", { class: "startline" }), el("span", { class: "flag" }, c.goal ? "🏁 " + usdK(c.goal) : c.benchmark ? "yardstick" : "no goal"), ghost, marker),
        el("span", { class: "lane-val" }, c.pending ? "Jan 4" : laneK(v, start)));
    }));
  };
  let controls = null;
  if (days.length > 1) {
    const label = el("span", { class: "muted replay-day" });
    const slider = el("input", { type: "range", min: 0, max: days.length - 1, value: days.length - 1, "aria-label": "Replay the season day by day" });
    const show = i => { const day = days[i]; label.textContent = i == days.length - 1 ? "Today" : fmtDate(day + "T12:00:00"); drawLanes(i == days.length - 1 ? null : day); };
    let timer = null;
    const play = el("button", { class: "replay-btn", type: "button", onclick: () => {
      if (timer) { clearInterval(timer); timer = null; play.textContent = "▶ Replay"; return; }
      let i = +slider.value >= days.length - 1 ? 0 : +slider.value;
      play.textContent = "❚❚ Pause";
      timer = setInterval(() => { slider.value = i; show(i); if (++i >= days.length) { clearInterval(timer); timer = null; play.textContent = "▶ Replay"; } }, Math.max(60, 4000 / days.length));
    } }, "▶ Replay");
    slider.addEventListener("input", () => show(+slider.value));
    controls = el("div", { class: "replay" }, play, slider, label);
    label.textContent = "Today";
  }
  box.replaceChildren(
    el("div", { class: "race-head" }, el("h2", {}, "The race"),
      el("p", { class: "muted" }, anyStarted ? "Each lane ends at that bot's goal. Left of the start line means it's losing money. The gray tick is where the S&P 500 would have it."
        : "Everyone is on the starting line. Each lane ends at that bot's own goal.")),
    ...[controls, lanesBox].filter(Boolean));
  drawLanes(null);
}

// ---------------------------------------------------------------- hero, market strip, moves, odds
const goalOdds = c => ((state.summary.odds || {}).bots || {})[c.id];
function oddsBar(c) {
  const o = goalOdds(c);
  // Crystal Ball's odds aren't backtested, so plain words, no bar (a bar would read as progress).
  if (c.strategy === "crystal") return el("p", { class: "odds small muted" }, "Its odds can't be tested on past prices. Even if every bet were fair, its best chance would be about 1 in 5.");
  if (!o) return null;
  const p = o.p;
  return el("div", { class: "odds", title: `Based on ${o.n || "past"} historical stretches of ${state.summary.odds.days_left} trading days` },
    el("div", { class: "obar" }, el("span", { style: `width:${Math.max(1, p * 100)}%` })),
    el("span", { class: "small" }, el("b", {}, p < 0.005 ? "<1%" : Math.round(p * 100) + "%"), " chance to reach its goal from here"));
}
function renderHero() {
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
const avatarText = c => (persona(c) || {}).avatar || "";
// Insight cards: interesting facts about the bots and what they hold (not a generic price ticker).
function renderMarket() { renderInsights(); }
function renderInsights() {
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

function groupMoves(list) {
  const out = [];
  for (const t of list) {
    const last = out[out.length - 1];
    if (last && last.bot === t.bot && last.time.slice(0, 16) === t.time.slice(0, 16) && last.reason === t.reason && ["entry", "rebalance", "exit"].includes(t.reason)) {
      last.syms.push(t.sym);
    } else out.push({ ...t, syms: [t.sym] });
  }
  return out;
}
function whyGroup(g, c) {
  if (g.syms.length < 2) return why(g, c);
  const names = g.syms.map(symName).join(", "), r = REASONS[stratOf(c)] || REASONS.other;
  return g.reason === "entry" ? `Bought ${names}: ${r[2]}.` : g.reason === "exit" ? `Sold ${names}: ${r[3]}.` : `Rebalanced ${names} back to its target mix.`;
}
// Bot of the week (new, Dec 21): who won each finished week, newest first, with everyone's week as small bars.
function renderWeeks() {
  const box = document.getElementById("weeks"), panel = weeksPanel(state.season, "🏆 Bot of the week");
  box.hidden = !panel;
  if (panel) box.replaceChildren(...panel.childNodes);
}
function weeksPanel(season, title) {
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
function renderMoves() {
  const rows = groupMoves((state.summary.moves || {})[state.season.id] || []).slice(0, 15);
  const byId = Object.fromEntries(state.season.competitors.map(c => [c.id, c]));
  document.getElementById("moves").replaceChildren(rows.length ? el("ul", { class: "feed" }, rows.map(x => { const c = byId[x.bot] || { id: x.bot, name: x.bot };
    return el("li", {}, el("span", { class: "feed-who" }, avatar(c), c.name), el("span", { class: "muted small" }, fmtDT(x.time)), el("div", {}, whyGroup(x, c))); }))
    : el("p", { class: "muted" }, "No trades yet. The first ones happen at 9:45 AM ET on the first trading day."));
}

// ---------------------------------------------------------------- predictions board
async function renderPredictions() {
  const box = document.getElementById("predictions");
  const s = ["official", "rehearsal"].includes(state.season.mode) ? state.season : state.summary.seasons.find(x => x.mode === "official");
  const c = s.competitors.find(x => x.strategy === "crystal");
  const lesson = el("div", { class: "panel prose" }, el("h3", {}, "How to read a prediction market"),
    el("p", {}, "Each question has a Yes and a No. A contract pays $1 if its side happens and $0 if not, so its price is the crowd's guess at the odds: 62¢ means the crowd thinks 62%. Crystal Ball buys the cheaper side of near coin flips, staking just enough that a win moves it toward $500,000."),
    el("p", { class: "muted small" }, "Every topic is open, but Crystal Ball never bets on violence, crime or death."));
  if (!c) { box.replaceChildren(lesson); return; }
  const key_ = s.id + "/" + c.id;
  if (c.started && !state.details[key_]) { try { state.details[key_] = await getJSON(`data/${c.detail || key_ + ".json"}`); } catch { state.details[key_] = { trades: [] }; } }
  const pos = (c.positions || []);
  const card = q => { const p = Math.round((q.price || 0) * 100), close = q.close_time ? new Date(q.close_time) : null;
    const hrs = close ? Math.max(0, (close - new Date()) / 36e5) : null;
    return el("div", { class: "pcard" }, el("p", { class: "pq" }, q.question || q.sym),
      el("div", { class: "pbar" }, el("span", { class: "yes", style: `width:${q.side === "yes" ? p : 100 - p}%` }, "Yes " + (q.side === "yes" ? p : 100 - p) + "%"), el("span", { class: "no" }, "No " + (q.side === "yes" ? 100 - p : p) + "%")),
      el("div", { class: "pmeta small" }, el("span", {}, `Crystal Ball holds ${q.side === "yes" ? "Yes" : "No"}: ${q.qty.toLocaleString()} contracts`), el("span", {}, `Worth ${usd(q.value)} · pays ${usd(q.qty)} if right`),
        hrs != null ? el("span", { class: "muted" }, hrs < 24 ? `closes in ${Math.round(hrs)} h` : `closes in ${Math.round(hrs / 24)} days`) : null)); };
  const allTrades = (state.details[key_] || {}).trades || [];
  const allSettled = allTrades.filter(t => t.side === "settle"), settled = allSettled.slice(0, 12);
  // Track record (new, Dec 21): the price paid is the crowd's odds, so compare them with how often it really won.
  const paid = {};
  for (const t of allTrades) if (t.side === "buy") (paid[t.sym] = paid[t.sym] || []).push(t.price);
  const odds = allSettled.map(t => paid[t.sym] ? paid[t.sym].reduce((a, b) => a + b, 0) / paid[t.sym].length : null).filter(x => x != null);
  const wins = allSettled.filter(t => t.price > 0).length, net = allSettled.reduce((a, t) => a + (t.gain || 0), 0);
  const record = allSettled.length ? el("div", { class: "panel" }, el("h3", {}, "Track record"),
    el("div", { class: "bot-stats" }, el("div", {}, el("small", {}, "Bets settled"), el("b", {}, allSettled.length)),
      el("div", {}, el("small", {}, "Won"), el("b", {}, `${Math.round(wins / allSettled.length * 100)}%`)),
      el("div", {}, el("small", {}, "Net from settled bets"), el("b", { class: net >= 0 ? "up" : "down" }, usd(net)))),
    odds.length ? el("p", {}, `The crowd's average price on these bets was ${Math.round(odds.reduce((a, b) => a + b, 0) / odds.length * 100)}¢, so it expected Crystal Ball to win about that often. It actually won ${Math.round(wins / allSettled.length * 100)}% of ${allSettled.length}. `,
      allSettled.length < 20 ? "Too few bets to tell luck from skill yet." : wins / allSettled.length > odds.reduce((a, b) => a + b, 0) / odds.length + 0.05 ? "Better than the crowd expected, so far." : "About what the crowd expected: prediction markets are hard to beat.") : null) : null;
  box.replaceChildren(...[
    el("div", { class: "panel" }, el("h2", {}, "🔮 Crystal Ball's predictions"), el("div", { class: "bot-stats" },
      el("div", {}, el("small", {}, "Value after tax"), el("b", {}, usd(c.after_tax))), el("div", {}, el("small", {}, "Open bets"), el("b", {}, pos.length)),
      el("div", {}, el("small", {}, "Won / lost"), el("b", {}, `${wins} / ${allSettled.length - wins}`))), oddsBar(c)),
    pos.length ? el("div", { class: "pgrid" }, pos.map(card)) : el("div", { class: "panel" }, el("p", { class: "muted" }, c.started ? "No open bets right now." : "First bets after 10 AM ET on the first trading day.")),
    record,
    settled.length ? el("div", { class: "panel" }, el("h3", {}, "Recently settled"), el("ul", { class: "why" }, settled.map(t => el("li", {}, el("b", {}, t.price > 0 ? "✅ Won: " : "❌ Lost: "), t.sym, " ", el("span", { class: t.gain >= 0 ? "up" : "down" }, usd(t.gain)))))) : null,
    lesson].filter(Boolean));
}

// ---------------------------------------------------------------- try your own recipe (owner-approved, Dec 21)
// A quick, in-browser guide: how a mix of funds did in every 13-week stretch since 2014, from weekly closes, before
// taxes and trading costs, next to simply owning the S&P 500, the Nasdaq-100 or gold. Nothing is saved or sent.
const TRY = { rows: [["DIS", 50], ["RBLX", 30], ["ESPO", 20]], mode: "hold", result: null, prices: null };
function tryStats(ends) {
  const a = [...ends].sort((x, y) => x - y), q = f => a[Math.min(a.length - 1, Math.floor(f * (a.length - 1)))];
  return { n: a.length, profit: a.filter(v => v > 100000).length / a.length, median: q(0.5), p10: q(0.1), p90: q(0.9), worst: a[0], best: a[a.length - 1] };
}
function trySimulate(weights, mode, P) {
  const syms = Object.keys(weights), n = P.dates.length, L = 13, out = { recipe: [], "S&P 500": [], "Nasdaq-100": [], Gold: [] };
  let first = null;
  for (let s0 = 0; s0 + L < n; s0++) {
    const ok = sym => { const sr = P.series[sym]; if (!sr) return false; for (let k = s0; k <= s0 + L; k++) if (sr[k] == null) return false; return true; };
    if (!syms.every(ok) || !["SPY", "QQQ", "GLD"].every(ok)) continue;
    if (first == null) first = P.dates[s0];
    let v = 1;
    if (mode === "hold") v = syms.reduce((t, x) => t + weights[x] * P.series[x][s0 + L] / P.series[x][s0], 0);
    else {
      const every = mode === "weekly" ? 1 : 4;
      for (let k = s0; k < s0 + L; k += every) {
        const end = Math.min(k + every, s0 + L);
        v *= syms.reduce((t, x) => t + weights[x] * P.series[x][end] / P.series[x][k], 0);
      }
    }
    out.recipe.push(v * 100000);
    for (const [label, x] of [["S&P 500", "SPY"], ["Nasdaq-100", "QQQ"], ["Gold", "GLD"]]) out[label].push(100000 * P.series[x][s0 + L] / P.series[x][s0]);
  }
  if (!out.recipe.length) return null;
  const st = Object.fromEntries(Object.entries(out).map(([k, v]) => [k, tryStats(v)]));
  return { since: first, stats: st };
}
function tryVerdict(st) {
  const me = st.recipe.median, others = Object.entries(st).filter(([k]) => k !== "recipe");
  const beat = others.filter(([, v]) => me > v.median).map(([k]) => k), lost = others.filter(([, v]) => me <= v.median).map(([k]) => k);
  const best = others.sort((a, b) => b[1].median - a[1].median)[0];
  let line = !lost.length ? "In a typical 3 months your mix beat all three simple choices."
    : !beat.length ? `In a typical 3 months, simply owning ${best[0]} did better (${usd(best[1].median)} vs ${usd(me)}). Your mix's good case was ${usd(st.recipe.p90)}, though.`
    : `In a typical 3 months your mix beat ${beat.join(" and ")} but not ${lost.join(" and ")}.`;
  const bad = st.recipe.p10, spx = st["S&P 500"].p10;
  if (bad < spx - 1000) line += ` The price: in a bad quarter (1 in 10) it fell to ${usd(bad)}, vs ${usd(spx)} for the S&P 500.`;
  else if (bad > spx + 1000) line += ` And its bad quarters were gentler than the S&P 500's (${usd(bad)} vs ${usd(spx)}).`;
  return line;
}
function tryRecipePanel() {
  const syms = Object.keys(state.summary.classes || state.summary.symbols || {}).filter(x => x !== "BIL" && (state.summary.symbols || {})[x])
    .sort((a, b) => ((state.summary.symbols[a] || [a])[0]).localeCompare((state.summary.symbols[b] || [b])[0]));
  const box = el("section", { class: "panel tryit", id: "try" });
  const draw = () => {
    const total = TRY.rows.reduce((t, r) => t + (+r[1] || 0), 0);
    const rows = TRY.rows.map(([sym, w], i) => el("div", { class: "try-row" },
      el("label", { class: "sr-only", for: `try-sym-${i}` }, `Fund ${i + 1}`),
      el("select", { id: `try-sym-${i}`, onchange: e => { TRY.rows[i][0] = e.target.value; } },
        syms.map(x => el("option", { value: x, selected: x === sym }, `${(state.summary.symbols[x] || [x])[0]} (${x})`))),
      el("label", { class: "sr-only", for: `try-w-${i}` }, `Percent for fund ${i + 1}`),
      el("input", { id: `try-w-${i}`, type: "number", min: "0", max: "100", step: "5", inputmode: "numeric", value: String(w),
        oninput: e => { TRY.rows[i][1] = e.target.value; const t = TRY.rows.reduce((a, r) => a + (+r[1] || 0), 0); box.querySelector(".try-total").textContent = `Total: ${t}%` + (t === 100 ? "" : " (it will be scaled to 100%)"); } }),
      el("span", { "aria-hidden": "true" }, "%"),
      TRY.rows.length > 1 ? el("button", { type: "button", class: "try-x", "aria-label": `Remove fund ${i + 1}`, title: "Remove", onclick: () => { TRY.rows.splice(i, 1); draw(); } }, "✕") : null));
    const res = TRY.result;
    const fmtRow = (label, v, cls) => el("tr", { class: cls || "" }, el("td", {}, label), el("td", {}, Math.round(v.profit * 100) + "%"),
      el("td", {}, usd(v.median)), el("td", {}, usd(v.p10)), el("td", {}, usd(v.p90)));
    box.replaceChildren(
      el("h3", {}, "Try your own recipe"),
      el("p", { class: "muted" }, "Pick funds and percentages and see how the mix did in every 3-month stretch since 2014, next to simply owning the S&P 500, the Nasdaq-100 or gold. A quick guide before taxes and trading costs. To join, tell the person who runs The League your idea."),
      el("div", { class: "try-rows" }, rows),
      el("p", { class: "muted small try-total" }, `Total: ${total}%` + (total === 100 ? "" : " (it will be scaled to 100%)")),
      el("div", { class: "try-actions" },
        TRY.rows.length < 8 ? el("button", { type: "button", class: "btn-ghost", onclick: () => { TRY.rows.push(["SPY", 10]); draw(); } }, "Add a fund") : null,
        el("label", { for: "try-mode" }, "Rebalance ",
          el("select", { id: "try-mode", onchange: e => { TRY.mode = e.target.value; } },
            [["hold", "never (buy and hold)"], ["monthly", "every month"], ["weekly", "every week"]].map(([v, t]) => el("option", { value: v, selected: v === TRY.mode }, t)))),
        el("button", { type: "button", class: "btn", onclick: run }, "Try it")),
      el("div", { class: "try-out", "aria-live": "polite" },
        res && res.error ? el("p", {}, res.error) : null,
        res && res.stats ? [
          el("p", { class: "try-verdict" }, tryVerdict(res.stats)),
          el("div", { class: "scroll" }, stack(el("table", {}, el("thead", {}, el("tr", {}, ...["", "Made money", "Typical", "Bad case (1 in 10)", "Good case (1 in 10)"].map(h => el("th", {}, h)))),
            el("tbody", {}, fmtRow("Your mix", res.stats.recipe, "me"), fmtRow("S&P 500", res.stats["S&P 500"]), fmtRow("Nasdaq-100", res.stats["Nasdaq-100"]), fmtRow("Gold", res.stats.Gold))))),
          el("p", { class: "muted small" }, `${res.stats.recipe.n} three-month stretches from ${new Date(res.since + "T12:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })} on (the first date every fund in your mix had a price), before taxes and trading costs. Worst ${usd(res.stats.recipe.worst)}, best ${usd(res.stats.recipe.best)}. Starting money: $100,000.`),
          // The bots' own 3-month backtests (new, Dec 21), for a "could my idea beat the AI?" comparison. Their own
          // table: they are measured differently (after taxes and costs, every stretch since 2014).
          ...(state.backtest ? (bots => bots.length ? [el("h4", {}, "For comparison: the bots"),
            el("p", { class: "muted small" }, "Every 3-month stretch since 2014, after their taxes and trading costs, so not quite the same test as your mix."),
            el("div", { class: "scroll" }, stack(el("table", { class: "try-bots" }, el("thead", {}, el("tr", {}, ...["Bot", "Made money", "Typical", "Bad case (1 in 10)", "Good case (1 in 10)"].map(h => el("th", {}, h)))),
              el("tbody", {}, bots.map(([id, b]) => fmtRow(b.name, b.windows_all, "bot"))))))] : [])(
            Object.entries(state.backtest.portfolios || {}).filter(([id, b]) => b.windows_all && b.windows_all.n >= 30 && id !== "sp500")
              .sort((a, b) => b[1].windows_all.median - a[1].windows_all.median)) : [])] : null));
  };
  async function run() {
    if (!state.backtest) { try { state.backtest = await getJSON("data/backtest.json"); } catch { /* the bots' rows are optional */ } }
    const w = {};
    for (const [sym, pctv] of TRY.rows) w[sym] = (w[sym] || 0) + Math.max(0, +pctv || 0);
    const tot = Object.values(w).reduce((a, b) => a + b, 0);
    if (!tot) { TRY.result = { error: "Give at least one fund a percentage above 0." }; return draw(); }
    for (const k in w) if (!w[k]) delete w[k]; else w[k] /= tot;
    try {
      if (!TRY.prices) { box.querySelector(".try-out").textContent = "Loading price history…"; TRY.prices = await getJSON("data/recipe_prices.json"); }
      const r = trySimulate(w, TRY.mode, TRY.prices);
      TRY.result = r || { error: "There isn't enough price history for that mix yet." };
    } catch { TRY.result = { error: "Couldn't load the price history. Try again in a minute." }; }
    draw();
  }
  draw();
  return box;
}

// ---------------------------------------------------------------- family league (public, nicknames only)
// "Entries close" reminder (backlog, Dec 21): shown on The League tab until the official League's deadline passes.
function entriesBanner() {
  const lg = state.summary.seasons.find(s => s.entries_close && s.mode === "family");
  if (!lg) return null;
  const close = new Date(lg.entries_close + "T23:59:59-05:00"), now = Date.now();
  if (now > close.getTime() || now > new Date(lg.start).getTime()) return null;
  const days = Math.ceil((close.getTime() - now) / 864e5);
  const when = close.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric", timeZone: "America/New_York" });
  return el("section", { class: "panel entries", role: "note" },
    el("b", {}, days <= 1 ? "Last day to join The League!" : `${days} days left to join The League.`),
    el("span", {}, ` Entries close ${when}. Describe a portfolio in your own words (or try one below) and tell the person who runs The League, to start with everyone on ${nyDate(lg.start)}.`));
}
async function renderFamily() {
  const box = document.getElementById("family");
  const fams = visibleRaces(state.summary.seasons.filter(s => s.mode === "family" || (s.mode === "rehearsal" && s.id.startsWith("family"))));
  const nowF = Date.now(), tF = x => new Date(x).getTime();
  const live = fams.find(s => s.id === state.familySeason) || fams.find(s => tF(s.start) <= nowF && nowF <= tF(s.end))
    || fams.filter(s => tF(s.start) > nowF).sort((a, b) => tF(a.start) - tF(b.start))[0] || fams[0];
  if (!live) { box.replaceChildren(el("p", { class: "muted" }, "The League appears here once it has players.")); return; }
  const players = live.competitors.filter(c => !c.benchmark);
  const bench = live.competitors.find(c => c.benchmark);
  const off = state.summary.seasons.find(s => s.mode === "official");
  const bestBot = off ? off.competitors.filter(c => c.started && !c.benchmark).sort((a, b) => b.after_tax - a.after_tax)[0] : null;
  for (const c of live.competitors.filter(c => c.started)) {   // the S&P 500 too, for the race replay's gray tick
    const k = live.id + "/" + c.id;
    if (!state.details[k]) { try { state.details[k] = await getJSON(`data/${c.detail || k + ".json"}`); } catch { state.details[k] = { curve: [], trades: [] }; } }
  }
  // Rank only players who have traded; anyone still waiting for their first trade goes last, unnumbered.
  const ranked = [...players.filter(c => c.started).sort((a, b) => b.after_tax - a.after_tax), ...players.filter(c => !c.started)];
  const lead = ranked.find(c => c.started);
  const raceBox = el("section", { class: "panel race" });
  const pick = el("div", { class: "fam-pick" }, raceSwitch(fams, live, id => { state.familySeason = id; renderFamily(); }));
  box.replaceChildren(pick, ...[entriesBanner()].filter(Boolean),
    el("section", { class: "hero" }, el("div", { class: "hero-main" }, el("small", {}, live.mode === "rehearsal" ? "League practice" : "The League"),
        el("div", { class: "hero-num" }, lead ? usd(lead.after_tax) : `${players.length} player${players.length === 1 ? "" : "s"}`),
        el("p", {}, lead ? [el("b", {}, lead.name), ` leads at ${pct(lead.return_pct)} after tax`] : "Everyone starts with $100,000 of pretend money on Jan 4.")),
      el("div", { class: "hero-side" }, el("small", {}, "The bars to beat"),
        el("p", {}, `📈 S&P 500: ${bench && bench.started ? pct(bench.return_pct) : "starts Jan 4"}`),
        el("p", {}, `🤖 Best AI bot: ${bestBot ? `${bestBot.name} ${pct(bestBot.return_pct)}` : "starts Jan 4"}`))),
    raceBox,
    ...[weeksPanel(live, "🏆 Player of the week")].filter(Boolean),
    el("div", { class: "fam-grid" }, ranked.map((c, i) => el("article", { class: "fam-card" },
      el("div", { class: "fam-top" }, el("span", { class: "rank" }, c.started ? `#${i + 1}` : ""), el("h3", {}, c.name)),
      el("div", { class: "value" }, usd(c.after_tax)),
      c.started ? el("div", { class: "chg " + (Math.abs(c.return_pct || 0) < 0.00005 ? "flat" : c.return_pct > 0 ? "up" : "down") }, `${pctFine(c.return_pct || 0)} `, term("after tax"),
        bench && bench.started ? el("span", { class: "muted" }, ` · ${Math.abs(c.after_tax - bench.after_tax) < 0.5 ? "about even with" : c.after_tax > bench.after_tax ? "beating" : "behind"} the S&P 500`) : null)
        : el("div", { class: "chg flat" }, live.status === "upcoming" ? "Starts with everyone on opening day" : "Joins at the next update (within 15 minutes on a market day)"),
      c.recipe ? el("p", { class: "small" }, c.recipe.replace(/\b[A-Z][A-Z0-9-]{1,7}\b/g, w => symInfo(w) ? symInfo(w)[0] : w)) : null,
      el("details", { class: "ideas" }, el("summary", {}, "💡 Ideas for the next rebalance"),
        c.ideas && (c.ideas.ideas || []).length ? [el("ul", {}, c.ideas.ideas.map(x => el("li", {}, x))),
          el("p", { class: "muted small" }, `Claude's ideas, ${fmtDate(c.ideas.updated + "T12:00:00")}. Suggestions only: nothing changes unless you send a change.`)]
          : el("p", { class: "muted small" }, "Claude writes 2 or 3 ideas in the last week of each month, before the change window on the 1st. Suggestions only: your portfolio changes only if you send a change.")),
      (c.positions || []).length ? el("p", { class: "muted small" }, "Owns now: " + c.positions.slice(0, 6).map(p => `${(symInfo(p.sym) || [p.sym])[0]} ${Math.round(p.weight * 100)}%`).join(" · ")) : null,
      sparkline(c)))),
    tryRecipePanel(),
    el("section", { class: "panel prose" }, el("h3", {}, "How The League works"),
      el("p", {}, "Each player describes a portfolio in their own words; Claude turns it into a real one and reads it back for approval. Same $100,000 of pretend money, same prices, costs and taxes as the bots. Players can change their portfolio once a month; it switches on the first trading day of the next month."),
      el("p", { class: "muted small" }, "Nicknames only. No real names, ever. Pretend money, not investment advice.")));
  // On this tab each player gets their own color and shape (stable by player id), like the bots do.
  const ids = players.map(c => c.id).sort();
  const colored = { ...live, competitors: live.competitors.map(c => c.benchmark ? c : { ...c, color_slot: (ids.indexOf(c.id) % 7) + 1 }) };
  renderRace(colored, raceBox);
}

// ---------------------------------------------------------------- learn hub
const LESSONS = [
  ["📈", "The yardstick", "S&P 500", "Most professional investors fail to beat simply owning the whole market. Every bot here is measured against it.", "sp500"],
  ["🧮", "After-tax is what counts", "after tax", "Quick gains are taxed like a paycheck. A 10% win can shrink to about 6% after tax, so the arena scores what you'd keep.", "cautious"],
  ["⚡", "Leverage cuts both ways", "leverage", "Borrowing doubles your gains and your losses. Watch Moonshot and Aggressive: big swings, frequent crashes.", "moonshot"],
  ["🎢", "3x funds leak in choppy markets", "leveraged ETF", "A fund that moves 3x a day doesn't give 3x over a month. Up 10%, down 10% loses money, and 3x makes it worse.", "aggressive"],
  ["🪂", "Safety nets", "safety net", "A stop-loss sells after a set drop. It prevents disasters but can sell right before a bounce.", "steady"],
  ["🐋", "Do insiders know more?", "insider buying", "Company bosses must report their own trades. When several buy at once, is it a signal? Whale Watcher tests it.", "whale"],
  ["🔮", "Prices are probabilities", "prediction market", "In a prediction market a 30¢ contract means a 30% chance. Betting big on coin flips usually ends in a bust.", "crystal"],
  ["🎯", "Options: small cost, big multiplier", "option", "An option can multiply in value or expire worthless. Moonshot will need them to have any shot at $1 million.", "moonshot"],
  ["🧠", "Judgment vs rules", "backtest", "Rule bots can be tested on the past. Claude's Pick can't: judgment changes with the news. Which wins?", "claude"],
];
// Daily quiz (new feature, Dec 21): three questions a day, built from the live race and the bots' rules, the same for
// every visitor that day. Score and streak stay in this browser only.
function quizQuestions() {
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
  if (byId.crystal) qs.push({ q: "What does Crystal Ball bet on?", ...pick("Yes-or-no questions about future events", ["Gold and silver", "Bitcoin", "What company insiders buy"]),
    why: "Prediction markets: each contract pays $1 if the answer is yes. It never bets on violence, crime or death." });
  if (byId.whale) qs.push({ q: "Whale Watcher copies the trades of whom?", ...pick("Company insiders buying their own stock", ["Famous celebrities", "Other bots", "Random picks"]),
    why: "Executives must report when they buy their own company's shares; big buys can be a confident signal." });
  const fd = state.summary.fed_days;
  if (fd) qs.push({ q: "On days the Fed announces interest rates, the S&P 500 usually moves...", ...pick("More than on other days", ["Less than on other days", "Exactly the same", "Not at all: markets close"]),
    why: `Since ${fd.since}: ${(fd.avg_fed * 100).toFixed(2)}% on Fed days vs ${(fd.avg_other * 100).toFixed(2)}% on other days, on average.` });
  qs.push({ q: "Why does the arena score money after tax?", ...pick("Because tax is part of what you really keep", ["To make the numbers bigger", "Bots don't pay tax", "It's the law for games"]),
    why: "Quick gains are taxed like a paycheck, so a 10% win can shrink to about 6%." });
  qs.push({ q: "What does a trailing stop do?", ...pick("Sells after a set drop from the highest price", ["Buys more when prices fall", "Stops trading at night", "Pays the bot's taxes"]),
    why: "It locks in some gains and limits losses, but a quick dip can shake you out right before a rebound." });
  qs.push({ q: "Borrowing money to invest more (leverage) does what?", ...pick("Makes both gains and losses bigger", ["Only makes gains bigger", "Removes all risk", "Lowers taxes"]),
    why: "With 2x leverage, a 10% drop costs you about 20%." });
  return { day, list: shuffle(qs).slice(0, 3) };
}
function quizPanel() {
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
function renderLearn() {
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
  document.getElementById("learn").replaceChildren(quizPanel(), ...[fedCard, cpiCard].filter(Boolean), ...LESSONS.map(([ic, t, word, body, bot]) => el("article", { class: "lesson" },
    el("div", { class: "lesson-ic" }, ic), el("h3", {}, t), el("p", {}, body),
    el("p", { class: "small" }, term(word, "Definition"), byId[bot] ? el("span", {}, " · ", el("button", { class: "linkbtn", onclick: () => openQuick(byId[bot]) }, `Watch ${byId[bot].name} →`)) : null))));
}

// ---------------------------------------------------------------- quick view
function openQuick(c) {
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

// ---------------------------------------------------------------- bot profiles
const SETTING_NAMES = {
  top_n: ["Holdings at once", v => v], vol_target: ["Risk level (volatility target)", v => Math.round(v * 100) + "% a year"],
  max_gross: ["Most it can invest (with borrowing)", v => v.toFixed(1) + "x its money"], trailing_stop: ["Safety net", v => v >= 1 ? "none" : `sell after a ${Math.round(v * 100)}% drop from the high`],
  rebalance_band: ["Rebalances when a holding drifts", v => v >= 1 ? "never" : "more than " + Math.round(v * 100) + "%"], trend_sma: ["Trend line", v => v + "-day average"],
  lock_in: ["Banks its goal when reached", v => v ? "yes" : "no"], lookback_days: ["Looks back for insider buying", v => v + " days"],
  min_insiders: ["Insiders needed", v => v + " or more"], min_usd: ["Insider buying needed", v => usdK(v)], max_weight: ["Biggest single holding", v => Math.round(v * 100) + "%"],
  stale_days: ["Falls back to S&P 500 after", v => v + " days without a fresh pick"],
};
const fmtSetting = (k, v) => SETTING_NAMES[k] ? [SETTING_NAMES[k][0], String(SETTING_NAMES[k][1](v))] : null;
const symInfo = s => (state.summary.symbols || {})[s];
const SEG = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)", "var(--series-5)", "var(--series-6)", "var(--series-7)", "var(--series-8)"];

async function renderBots() {
  const s = ["official", "rehearsal"].includes(state.season.mode) ? state.season : state.summary.seasons.find(x => x.mode === "official");
  const bots = s.competitors;
  state.botPick = state.botPick && bots.some(c => c.id === state.botPick) ? state.botPick : bots[0].id;
  document.getElementById("bot-pick").replaceChildren(...bots.map(c => el("button", { class: "pill" + (c.id === state.botPick ? " on" : ""), role: "tab",
    "aria-selected": c.id === state.botPick, onclick: () => { state.botPick = c.id; setHash(c.id); renderBots(); } }, avatar(c), c.name.replace(" (buy & hold)", ""))));
  const c = bots.find(x => x.id === state.botPick), info = (state.summary.bots || {})[c.id] || {}, ch = info.charter || {}, notes = info.notes || {};
  const key_ = s.id + "/" + c.id;
  if (c.started && !state.details[key_]) {
    try { state.details[key_] = await getJSON(`data/${c.detail || key_ + ".json"}`); } catch { state.details[key_] = { curve: [], trades: [], holdings: [] }; }
  }
  const d = state.details[key_] || { trades: [], holdings: [] };
  const p = persona(c) || {};
  const ranked = bots.filter(x => x.started).sort((a, b) => b.after_tax - a.after_tax);
  const rank = ranked.findIndex(x => x.id === c.id);
  const hero = el("div", { class: "bot-hero" },
    el("div", { class: "bot-av" }, p.avatar || ""),
    el("div", {}, el("h2", {}, c.name), el("p", { class: "muted" }, p.tagline || ""),
      el("div", { class: "chips" }, ch.family ? el("span", { class: "chip" }, ch.family) : null, c.goal ? el("span", { class: "chip" }, "Goal " + usdK(c.goal)) : el("span", { class: "chip" }, "Goal: beat the S&P 500"),
        el("button", { type: "button", class: "chip linkbtn", onclick: async e => { const b = e.currentTarget, url = location.origin + location.pathname + "#" + c.id;
          try { await navigator.clipboard.writeText(url); b.textContent = "Link copied"; } catch { b.textContent = url; } setTimeout(() => { b.textContent = "Copy link"; }, 2500); } }, "Copy link"))),
    el("div", { class: "bot-stats" },
      el("div", {}, el("small", {}, "Value after tax"), el("b", {}, usd(c.after_tax))),
      el("div", {}, el("small", {}, "Change"), el("b", { class: (c.return_pct || 0) >= 0 ? "up" : "down" }, pct(c.return_pct || 0))),
      el("div", {}, el("small", {}, "Rank"), el("b", {}, rank >= 0 ? `#${rank + 1} of ${ranked.length}` : "Not started"))),
    el("div", { class: "hero-odds" }, oddsBar(c)));
  // Stress test (new, Dec 21): an estimate from each holding's one-year beta, options repriced.
  const st_ = c.stress, sp = st_ ? Math.abs(st_.pct) : 0;
  const stressBox = st_ ? el("section", { class: "panel stress" }, el("h3", {}, "🧪 What if the S&P 500 fell 10% tomorrow?"),
    el("p", {}, sp < 0.01 ? `${c.name} would barely move: it's sitting mostly in cash or T-bills.`
      : [`${c.name} would ${st_.pct < 0 ? "lose" : "gain"} about `, el("b", { class: st_.pct < 0 ? "down" : "up" }, `${Math.round(sp * 100)}% (${usd(Math.abs(st_.dollars))})`),
        sp > 0.15 ? ", more than the market itself, because of borrowed money, 3x funds or options." : sp < 0.07 ? ", less than the market, because some of its money is in safer things." : ", about as much as the market."]),
    el("p", { class: "muted small" }, "An estimate from how each holding moved with the S&P 500 over the last year. Real crashes can be worse.")) : null;
  const strategy = el("section", { class: "panel" }, el("h3", {}, "The strategy"), el("p", {}, ch.core || p.bio || ""),
    ch.may_use ? el("p", { class: "muted" }, "Allowed to use: ", ch.may_use.join(", ")) : null,
    Object.keys(info.settings || {}).some(k => SETTING_NAMES[k]) ? el("details", { class: "more" }, el("summary", {}, "Current settings"),
      el("dl", { class: "settings" }, Object.entries(info.settings || {}).map(([k, v]) => fmtSetting(k, v)).filter(Boolean).map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v))))) : null);
  const thinking = el("section", { class: "panel two-col" },
    el("div", {}, el("h3", {}, "How it's doing"), el("p", {}, notes.thoughts || "No notes yet."), notes.updated ? el("p", { class: "muted small" }, "Claude's read, " + fmtDate(notes.updated + "T12:00:00")) : null, diaryLine(c)),
    el("div", {}, el("h3", {}, "Testing next"), el("p", {}, notes.testing_next || "Nothing planned.")));
  const chartBox = el("section", { class: "panel" }, el("h3", {}, "Value over time"),
    (d.curve || []).length > 1 ? valueChart(d.curve, d.trades || [], s.starting_cash, c.goal, c) : el("p", { class: "muted" }, "The chart starts with its first trading day."),
    el("p", { class: "muted small" }, "▲ buys and ▼ sells. Dashed line: starting $100,000."),
    (d.curve || []).length > 1 ? drawdownBox(d.curve, s.starting_cash) : null,
    (d.curve || []).length > 1 ? compareBox(s, c, bots) : null);
  const pk = state.summary.claude_pick;
  const pickBox = c.strategy === "claude" && pk ? el("section", { class: "panel pick" }, el("h3", {}, `Claude's latest call (${pk.as_of})`), el("p", {}, pk.reasoning)) : null;
  // holdings now
  const isEvent = c.strategy === "crystal";
  const pos = c.positions || [];
  const nowBox = el("section", { class: "panel" }, el("h3", {}, isEvent ? "Open predictions" : "What it owns now"),
    !c.started ? el("p", { class: "muted" }, c.pending ? c.pending : "Starts trading at the opening bell. Here's what it is set up to buy:") : null,
    !c.started && c.strategy === "claude" && pk ? holdTable(Object.entries(pk.targets).map(([s, w]) => ({ sym: s, weight: w }))) : null,
    c.started && !pos.length ? el("p", { class: "muted" }, "All cash right now.") : null,
    c.started && pos.length ? allocationDonut(pos) : null,
    c.started && pos.length ? (isEvent ? predTable(pos) : holdTable(pos)) : null,
    isEvent ? el("p", { class: "muted small" }, "Each contract pays $1 if its side happens and $0 if not, so the price is the crowd's guess at the odds. ", term("prediction market", "Learn more")) : null);
  // holdings over time
  const hist = (d.holdings || []).filter(h => Object.keys(h.w).length);
  const step = Math.max(1, Math.ceil(hist.length / 16));
  const sample = hist.filter((_, i) => i % step === 0 || i === hist.length - 1);
  const order = [];
  for (const h of sample) for (const [s, w] of Object.entries(h.w).sort((a, b) => b[1] - a[1])) if (!order.includes(s)) order.push(s);
  const colorFor = s => order.indexOf(s) < SEG.length - 1 ? SEG[order.indexOf(s)] : "var(--series-ctx)";
  const overTime = el("section", { class: "panel" }, el("h3", {}, "Holdings over time"),
    sample.length ? el("div", { class: "htime" }, sample.map(h => el("div", { class: "hrow" }, el("span", { class: "muted small" }, fmtDate(h.d + "T12:00:00")),
      el("div", { class: "hbarstack", role: "img", "aria-label": Object.entries(h.w).map(([s, w]) => `${s} ${Math.round(w * 100)}%`).join(", ") },
        Object.entries(h.w).sort((a, b) => order.indexOf(a[0]) - order.indexOf(b[0])).map(([s, w]) =>
          el("span", { title: `${s} ${Math.round(w * 100)}%`, style: `width:${Math.min(100, w * 100)}%;background:${colorFor(s)}` }))))),
      el("div", { class: "legend" }, order.slice(0, SEG.length - 1).map(s => el("span", {}, el("span", { class: "swatch", style: `background:${colorFor(s)}` }), s))))
      : el("p", { class: "muted" }, "Fills in day by day once it starts trading."));
  // options
  const opts = pos.filter(x => / /.test(x.sym));
  const optBox = c.id === "moonshot" ? el("section", { class: "panel" }, el("h3", {}, "Options, explained"),
    opts.length ? opts.map(optionCard) : el("p", {}, "No options yet. Moonshot's options engine is being built in the research phase (Dec 24 to 25): it will buy call options on the strongest stocks, which can multiply in value or expire worthless."),
    el("p", { class: "muted small" }, term("option", "What is an option?"))) : null;
  // changes
  const nCh = (info.changes || []).length;
  const changes = el("section", { class: "panel" }, el("details", { class: "more" }, el("summary", {}, `What changed and why (${nCh ? nCh + " change" + (nCh > 1 ? "s" : "") : "none yet"})`),
    nCh ? el("ol", { class: "changes" }, info.changes.map(x => el("li", {}, el("b", {}, fmtDate(x.date + "T12:00:00") + ": "), x.what, el("div", { class: "muted small" }, "Why: " + x.why))))
      : el("p", { class: "muted" }, "No changes yet.")));
  // recent moves
  const moves = (d.trades || []).slice(0, 8);
  const movesBox = el("section", { class: "panel" }, el("h3", {}, "Recent moves, explained"),
    moves.length ? el("ul", { class: "why" }, moves.map(x => el("li", {}, el("b", {}, fmtDT(x.time) + ": "), why(x, c)))) : el("p", { class: "muted" }, "No trades yet."));
  const learn = el("section", { class: "panel learnbox" }, el("h3", {}, "Learn from this bot"),
    el("p", {}, ...(LEARN_BY_BOT[c.id] || ["Tap any dotted word to learn what it means."]).flatMap(x => typeof x === "string" ? [x] : [term(x[0], x[1])])));
  document.getElementById("bot-profile").replaceChildren(hero, el("div", { class: "bot-grid" },
    // What it owns and its latest moves come first (that's what visitors come for); the settings and the change log are folded.
    el("div", {}, ...[pickBox, nowBox, movesBox, chartBox, optBox, strategy, thinking, overTime].filter(Boolean)), el("div", {}, ...[stressBox].filter(Boolean), learn, changes)));
}
// One option, in plain words plus a payoff picture: what it is worth at expiry for each possible price of the
// stock or fund it is based on, with today's price, the strike and the break-even marked.
function optionCard(x) {
  const m = /^(\S+) (\d{4}-\d{2}-\d{2}) ([CP]) ([\d.]+)$/.exec(x.sym);
  if (!m) return holdTable([x]);
  const [, u, expS, kind, kS] = m, K = +kS, S = x.under || 0, qty = x.qty, cost = x.cost || x.value - (x.unrealized || 0);
  const isCall = kind === "C", nm = (symInfo(u) || [u])[0];
  const exp = new Date(expS + "T16:00:00-05:00"), expTxt = nyDate(exp);
  const be = isCall ? K + cost / qty : K - cost / qty;
  const payoff = P => Math.max(0, isCall ? P - K : K - P) * qty;
  const pctTo = v => S ? `${Math.abs((v / S - 1) * 100).toFixed(0)}%` : "?";
  const contracts = Math.round(qty / 100);
  const words = el("p", {},
    `Moonshot owns ${contracts.toLocaleString()} ${isCall ? "call" : "put"} option contracts on ${nm} (${u}). Each one is the right to ${isCall ? "buy" : "sell"} 100 shares at $${K} until ${expTxt}. `,
    S ? `${u} is at ${usd(S, 2)} now, so it has to ${isCall ? "rise" : "fall"} ${pctTo(K)} by ${expTxt} just to be worth anything at the end, and ${pctTo(be)} for Moonshot to get its money back. ` : "",
    `It paid ${usd(cost)} and the options are worth ${usd(x.value)} today. If ${u} ends ${isCall ? "at or below" : "at or above"} $${K}, they expire worth $0.`);
  const lo = Math.min(S || K, K) * 0.7, hi = Math.max(K, be, S || K) * 1.25, W = chartW(560), H = 200, pl = 56, pr = 12, pt = 12, pb = 30;
  const maxY = Math.max(payoff(hi), cost) * 1.05;
  const X = P => pl + (P - lo) / (hi - lo) * (W - pl - pr), Y = v => pt + (1 - v / maxY) * (H - pt - pb);
  const pts = [lo, K, hi].map(P => `${X(P).toFixed(1)},${Y(payoff(P)).toFixed(1)}`).join(" ");
  const vline = (P, label, cls) => P >= lo && P <= hi ? [svg("line", { x1: X(P), x2: X(P), y1: pt, y2: H - pb, class: "pay-mark " + cls }),
    svg("text", { x: X(P) + 4, y: pt + 12 + (cls === "be" ? 14 : cls === "today" ? 28 : 0), class: "pay-label" }, label)] : [];
  const chart = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "payoff", role: "img",
      "aria-label": `Value at expiry: $0 up to ${u} at $${K}, then rising. Break-even ${usd(be, 2)}. Today ${usd(S, 2)}.` },
    svg("line", { x1: pl, x2: W - pr, y1: Y(cost), y2: Y(cost), class: "pay-cost" }),
    svg("text", { x: W - pr, y: Y(cost) - 4, "text-anchor": "end", class: "pay-label" }, `paid ${usdK(cost)}`),
    svg("polyline", { points: pts, class: "pay-line" }),
    ...vline(K, `strike $${K}`, "k"), ...vline(be, `break-even ${usd(be, 0)}`, "be"), ...vline(S, `today ${usd(S, 0)}`, "today"),
    svg("text", { x: pl - 6, y: Y(0), "text-anchor": "end", class: "pay-axis" }, "$0"),
    svg("text", { x: pl - 6, y: Y(maxY / 1.05) + 4, "text-anchor": "end", class: "pay-axis" }, usdK(maxY / 1.05)),
    svg("text", { x: X(lo), y: H - 8, class: "pay-axis" }, usd(lo, 0)),
    svg("text", { x: W - pr, y: H - 8, "text-anchor": "end", class: "pay-axis" }, `${usd(hi, 0)} = price of ${u} on ${expTxt}`));
  return el("div", { class: "optcard" }, words, chart,
    el("p", { class: "muted small" }, "The line shows what the options would be worth on the last day for each possible price. Below the strike they are worth nothing; above it, every extra dollar counts ", contracts.toLocaleString(), " × 100 times. ",
      x.priced === "market" ? "Its value comes from the real market's bid and ask for this contract." : "Its value is estimated with a pricing model (no live quote right now)."));
}

const LEARN_BY_BOT = {
  moonshot: ["Moonshot shows what ", ["leverage"], " and ", ["option", "options"], " do: they make big goals possible and big losses likely. Watch how often it ends up near zero."],
  aggressive: ["Aggressive trades ", ["leveraged ETF", "leveraged ETFs"], ". A 3x fund doesn't give 3x over months: in a choppy market it slowly leaks value."],
  steady: ["Steady follows trends. Its ", ["safety net"], " sells losers early, so it rarely crashes but can get whipsawed in sideways markets."],
  cautious: ["Cautious spreads its bets and banks its goal in ", ["T-bills"], ". It shows how lowering ", ["volatility"], " trades upside for a smoother ride."],
  whale: ["Whale Watcher copies ", ["insider buying"], ". The test: do company bosses know something the market doesn't?"],
  crystal: ["Crystal Ball shows how a ", ["prediction market"], " works: a 40 cent price means the crowd thinks 40%. Betting big on coin flips usually ends in a bust."],
  claude: ["Claude's Pick is pure judgment, no fixed rules. Compare its reasoning with what actually happened the next week."],
  sp500: ["The ", ["S&P 500"], " is the ", ["benchmark"], ": most professional investors fail to beat it over time."],
};
// Worst drop: how far the bot fell below its own best value so far (what traders call drawdown), as a sentence
// and a small chart that hangs below zero.
function drawdownBox(curve, start) {
  let peak = start, peakT = curve[0][0], worst = 0, worstT = null, worstPeak = start;
  const dd = curve.map(p => {
    const v = p[2];
    if (v > peak) { peak = v; peakT = p[0]; }
    const x = peak > 0 ? v / peak - 1 : 0;
    if (x < worst) { worst = x; worstT = p[0]; worstPeak = peak; }
    return [Date.parse(p[0]), x];
  });
  const now = dd[dd.length - 1][1];
  const words = worst > -0.0005 ? "No drop yet: it has only gone up from its best so far."
    : `Worst drop so far: ${(-worst * 100).toFixed(1)}% below its best of ${usd(worstPeak)} (${nyDate(worstT)}). ` +
      (now > -0.0005 ? "It's back at its best now." : `Now ${(-now * 100).toFixed(1)}% below its best.`);
  const W = chartW(), H = 70, l = 52, r = 10, lo = Math.min(worst * 1.15, -0.01);
  const xs = dd.map(p => p[0]), x0 = xs[0], x1 = xs[xs.length - 1];
  const X = t => l + (t - x0) / (x1 - x0 || 1) * (W - l - r), Y = v => 4 + (v / lo) * (H - 12);
  const line = dd.map((p, i) => (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join("");
  const chart = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "ddchart", role: "img", "aria-label": words },
    svg("path", { d: line + `L${X(x1).toFixed(1)} 4L${X(x0).toFixed(1)} 4Z`, class: "dd-area" }),
    svg("path", { d: line, class: "dd-line" }),
    svg("line", { x1: l, x2: W - r, y1: 4, y2: 4, class: "dd-zero" }),
    svg("text", { x: l - 6, y: 8, "text-anchor": "end", class: "pay-axis" }, "best"),
    svg("text", { x: l - 6, y: H - 4, "text-anchor": "end", class: "pay-axis" }, `${(lo * 100).toFixed(0)}%`));
  return el("div", { class: "ddbox" }, el("h4", {}, "Worst drop"), el("p", { class: "small" }, words), chart);
}

// Head-to-head (new, Dec 21): this bot against any other on one chart, as % change from the start.
function compareBox(season, c, bots) {
  const others = bots.filter(x => x.id !== c.id && x.started);
  if (!others.length) return null;
  const out = el("div", { class: "cmp-out" });
  const sel = el("select", { id: "cmp-pick", onchange: async e => {
      const o = others.find(x => x.id === e.target.value);
      if (!o) { out.replaceChildren(); return; }
      const key = season.id + "/" + o.id;
      if (!state.details[key]) { try { state.details[key] = await getJSON(`data/${o.detail || key + ".json"}`); } catch { state.details[key] = { curve: [] }; } }
      out.replaceChildren(compareChart([[c, state.details[season.id + "/" + c.id].curve], [o, state.details[key].curve]], season.starting_cash));
    } }, el("option", { value: "" }, "Pick a bot"), others.map(o => el("option", { value: o.id }, o.name.replace(" (buy & hold)", ""))));
  return el("div", { class: "cmp" }, el("label", { for: "cmp-pick", class: "small" }, "Compare with "), sel, out);
}
function compareChart(series, start) {
  const W = chartW(), H = 200, m = { l: 48, r: 10, t: 10, b: 20 };
  const pts = series.map(([c, cv]) => [c, (cv || []).map(p => [Date.parse(p[0]), p[2] / start - 1])]).filter(([, p]) => p.length > 1);
  if (pts.length < 2) return el("p", { class: "muted small" }, "Not enough history to compare yet.");
  const xs = pts.flatMap(([, p]) => p.map(q => q[0])), ys = pts.flatMap(([, p]) => p.map(q => q[1])).concat([0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs); let lo = Math.min(...ys), hi = Math.max(...ys); const pad = (hi - lo) * 0.1 || 0.005; lo -= pad; hi += pad;
  const X = t => m.l + (t - x0) / (x1 - x0 || 1) * (W - m.l - m.r), Y = v => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
  const cols = ["var(--series-1)", "var(--series-3)"], dash = ["", "6 4"];
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "vchart", role: "img", "aria-label": pts.map(([c, p]) => `${c.name} ${pct(p[p.length - 1][1])}`).join(" vs ") });
  for (const v of niceTicks(lo, hi, 4)) root.append(svg("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: "var(--grid)" }), svg("text", { x: m.l - 6, y: Y(v) + 4, "text-anchor": "end", class: "axis-t" }, pct(v)));
  root.append(svg("line", { x1: m.l, x2: W - m.r, y1: Y(0), y2: Y(0), stroke: "var(--text-secondary)", "stroke-dasharray": "3 3" }));
  pts.forEach(([c, p], i) => root.append(svg("path", { d: p.map((q, k) => (k ? "L" : "M") + X(q[0]).toFixed(1) + " " + Y(q[1]).toFixed(1)).join(""), fill: "none", stroke: cols[i], "stroke-width": 2.5, "stroke-dasharray": dash[i] })));
  const lead = [...pts].sort((a, b) => b[1][b[1].length - 1][1] - a[1][a[1].length - 1][1])[0][0];
  return el("div", {}, root, el("p", { class: "small" }, pts.map(([c, p], i) => el("span", { class: "cmp-key" }, el("i", { style: `border-top:3px ${i ? "dashed" : "solid"} ${cols[i]}` }), `${c.name} ${pct(p[p.length - 1][1])}`))),
    el("p", { class: "small" }, el("b", {}, `${lead.name} is ahead.`)));
}
// Ledger rows say "BUY"/"SELL" (stocks, options) or "buy"/"settle" (prediction bets), always with a positive qty.
const isBuy = t => String(t.side || "").toLowerCase() === "buy";
function valueChart(curve, trades, start, goal, c) {
  const W = chartW(), H = 220, m = { l: 64, r: 10, t: 10, b: 22 };
  const pts = curve.map(p => [Date.parse(p[0]), p[2]]);
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  let lo = Math.min(...ys, start), hi = Math.max(...ys, start);
  const pad = (hi - lo) * 0.1 || hi * 0.02; lo -= pad; hi += pad;
  const x0 = xs[0], x1 = xs[xs.length - 1];
  const X = t => m.l + (t - x0) / (x1 - x0 || 1) * (W - m.l - m.r), Y = v => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
  const line = pts.map((p, i) => (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join("");
  const area = line + `L${X(x1).toFixed(1)} ${H - m.b}L${X(x0).toFixed(1)} ${H - m.b}Z`;
  const up = ys[ys.length - 1] >= start, col = up ? "var(--up)" : "var(--down)";
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "vchart", role: "img", "aria-label": `Value from ${usd(ys[0])} to ${usd(ys[ys.length - 1])}` });
  const tickFmt = hi - lo < 20000 ? usd : usdK;   // a small range needs exact dollars, or every label reads "$100K"
  for (const v of niceTicks(lo, hi, 4)) root.append(svg("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: "var(--grid)" }), svg("text", { x: m.l - 6, y: Y(v) + 4, "text-anchor": "end", class: "axis-t" }, tickFmt(v)));
  root.append(svg("path", { d: area, fill: col, opacity: 0.12 }), svg("line", { x1: m.l, x2: W - m.r, y1: Y(start), y2: Y(start), stroke: "var(--text-secondary)", "stroke-dasharray": "3 3" }),
    svg("path", { d: line, fill: "none", stroke: col, "stroke-width": 2 }));
  // Fed decision and inflation report days (new, Dec 21): a dotted line and a small label, so big moves can be matched to news.
  for (const e of state.summary.event_marks || []) {
    const te = Date.parse(e.date + "T14:00:00-05:00"); if (!(te >= x0 && te <= x1)) continue;
    root.append(svg("line", { x1: X(te), x2: X(te), y1: m.t, y2: H - m.b, stroke: "var(--text-secondary)", "stroke-dasharray": "1 3", opacity: 0.8 }, svg("title", {}, `${e.label}, ${fmtDate(e.date + "T12:00:00")}`)),
      svg("text", { x: X(te) + 3, y: m.t + 10, class: "axis-t" }, e.kind === "fed" ? "Fed" : "CPI"));
  }
  for (const t of trades.slice(0, 120)) {
    const tt = Date.parse(t.time); if (!(tt >= x0 && tt <= x1)) continue;
    const near = pts.reduce((a, p) => Math.abs(p[0] - tt) < Math.abs(a[0] - tt) ? p : a, pts[0]);
    const buy = isBuy(t), x = X(tt), y = Y(near[1]) + (buy ? 12 : -12);
    root.append(svg("path", { d: buy ? `M${x} ${y - 5}l5 8h-10z` : `M${x} ${y + 5}l5 -8h-10z`, fill: buy ? "var(--up)" : "var(--down)" }, svg("title", {}, `${fmtDT(tt)}: ${why(t, c)}`)));
  }
  return root;
}
// What a bot owns, by kind of holding. Each slice is labeled with its name and share (not color alone).
const KINDS = [["stock", "Single companies"], ["etf", "Funds"], ["lev_etf", "2x and 3x funds"], ["option", "Options"],
  ["crypto", "Crypto"], ["event", "Prediction bets"], ["cash", "T-bills (cash)"]];
function kindOf(sym) {
  if (/ /.test(sym)) return "option";
  if (/:(yes|no)$/.test(sym)) return "event";
  if (sym === "BIL") return "cash";
  return (state.summary.classes || {})[sym] || (sym.endsWith("-USD") ? "crypto" : "stock");
}
function allocationDonut(pos) {
  const tot = {};
  for (const p of pos) tot[kindOf(p.sym)] = (tot[kindOf(p.sym)] || 0) + Math.max(0, p.weight || 0);
  // Same color for the same kind on every bot.
  const parts = KINDS.map(([k, label], i) => ({ k, label, w: tot[k] || 0, color: SEG[i % SEG.length] })).filter(p => p.w > 0.005);
  if (!parts.length) return null;
  const sum = parts.reduce((a, b) => a + b.w, 0), R = 52, r = 32, cx = 60, cy = 60;
  let ang = -Math.PI / 2;
  const arcs = parts.map(p => {
    const a0 = ang, a1 = ang + (p.w / sum) * Math.PI * 2 * 0.9999; ang = a1;
    const big = a1 - a0 > Math.PI ? 1 : 0, P = (rad, a) => `${(cx + rad * Math.cos(a)).toFixed(2)} ${(cy + rad * Math.sin(a)).toFixed(2)}`;
    return svg("path", { d: `M ${P(R, a0)} A ${R} ${R} 0 ${big} 1 ${P(R, a1)} L ${P(r, a1)} A ${r} ${r} 0 ${big} 0 ${P(r, a0)} Z`, fill: p.color, stroke: "var(--surface-1)", "stroke-width": 2 });
  });
  const lev = sum > 1.02 ? `Adds up to ${Math.round(sum * 100)}%: ${Math.round(sum * 100) - 100}% is borrowed money (margin), on top of its own.` : null;
  return el("div", { class: "donut-wrap" },
    svg("svg", { viewBox: "0 0 120 120", class: "donut", role: "img", "aria-label": parts.map(p => `${p.label} ${Math.round(p.w * 100)}%`).join(", ") }, ...arcs),
    el("ul", { class: "donut-legend" }, parts.map(p => el("li", {}, el("span", { class: "swatch", style: `background:${p.color}` }), el("b", {}, `${Math.round(p.w * 100)}%`), " ", p.label)),
      lev ? el("li", { class: "muted small" }, lev) : null));
}

function holdTable(rows) {
  return el("div", { class: "scroll" }, stack(el("table", { class: "holds" }, el("thead", {}, el("tr", {}, ...["Holding", "What it is", "Share", "Value", "Gain"].map(h => el("th", {}, h)))),
    el("tbody", {}, rows.map(r => { const si = symInfo(r.sym); return el("tr", {},
      el("td", {}, el("b", {}, r.sym), si ? el("div", { class: "muted small" }, si[0]) : optName(r.sym) ? el("div", { class: "muted small" }, optName(r.sym)) : null),
      el("td", { class: "small" }, si ? si[1] : / /.test(r.sym) ? "An option contract." : "A company stock."),
      el("td", {}, el("div", { class: "wbar" }, el("span", { style: `width:${Math.min(100, (r.weight || 0) * 100)}%` })), Math.round((r.weight || 0) * 100) + "%"),
      el("td", {}, r.value != null ? usd(r.value) : ""), el("td", { class: (r.unrealized || 0) >= 0 ? "up" : "down" }, r.unrealized != null ? usd(r.unrealized) : "")); })))));
}
function predTable(rows) {
  return el("div", { class: "scroll" }, stack(el("table", { class: "holds" }, el("thead", {}, el("tr", {}, ...["Question and side", "Crowd odds now", "Contracts", "Worth now", "Pays if right"].map(h => el("th", {}, h)))),
    el("tbody", {}, rows.map(r => el("tr", {}, el("td", {}, r.sym), el("td", {}, Math.round((r.price || 0) * 100) + "%"), el("td", {}, r.qty),
      el("td", {}, usd(r.value)), el("td", {}, usd(r.qty))))))));
}

// ---------------------------------------------------------------- rivals (other arenas, e.g. a friend's Gemini-built one)
async function renderRivals() {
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

// ---------------------------------------------------------------- plain-English reasons
const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
// Option symbols look like "NVDA 2026-01-16 C 150": show them as "NVDA call option, $150 strike, expires Jan 16".
const optName = s => {
  const m = /^(\S+) (\d{4})-(\d{2})-(\d{2}) ([CP]) ([\d.]+)$/.exec(s);
  if (!m) return null;
  return `${m[1]} ${m[5] === "C" ? "call" : "put"} option, $${m[6]} strike, expires ${MONTHS[+m[3] - 1]} ${+m[4]}`;
};
const symName = s => { const o = optName(s); if (o) return o; const i = (state.summary.symbols || {})[s]; return i ? `${i[0]} (${s})` : s; };
// Each strategy's own reason, in plain words: [bought (one), sold (one), bought (several), sold (several)].
// The ledger only records "entry", "exit" or "rebalance", so the why comes from what the bot is built to do.
const REASONS = {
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
const stratOf = c => !c ? "other" : c.owner === "family" ? "family" : c.strategy;
function why(x, c) {
  const r = (x.reason || "").toLowerCase(), buy = isBuy(x);
  const stop = r.match(/trailing stop (\d+)%/);
  if (stop) return `Safety net: ${x.sym} fell ${stop[1]}% from its high, so it sold.`;
  const pstop = r.match(/stop (\d+)% below purchase/);
  if (pstop) return `Safety net: ${x.sym} fell ${pstop[1]}% below what it paid, so it sold.`;
  const park = r.match(/parked in (\S+) after a stop/);
  if (park) return `Parked the money in ${park[1]} until the next rebalance.`;
  if (r === "bold play") return `Bet ${usd(x.qty * x.price)} at ${Math.round(x.price * 100)}¢ a contract on "${x.sym}". A win pays $1 per contract and moves it toward its goal.`;
  if (r === "settled: won") return `Won "${x.sym}": paid $1 per contract.`;
  if (r === "settled: lost") return `Lost "${x.sym}": those contracts paid nothing.`;
  const nm = symName(x.sym);
  const rs = REASONS[stratOf(c)] || REASONS.other, tw = c && (c.last_targets || {})[x.sym];
  const target = tw > 0.005 ? ` Target: ${Math.round(tw * 100)}% of the account.` : "";
  if (r === "entry") return `Bought ${nm}: ${rs[0]}.${target}`;
  if (r === "exit") return `Sold ${nm}: ${rs[1]}.`;
  if (r === "rebalance") return (buy ? `Added ${nm}: it had shrunk below its share of the mix.` : `Trimmed ${nm}: it had grown past its share of the mix.`) + target;
  if (r === "margin call") return `Forced sale of ${x.sym}: it borrowed too much and the account dropped (a margin call).`;
  if (r === "account wiped out") return "Account wiped out: everything was sold.";
  if (r.startsWith("expired worthless")) return `${x.sym} expired worth nothing.`;
  if (r.startsWith("expired")) return `${x.sym} expired and was settled for its value.`;
  return x.reason || "";
}

// ---------------------------------------------------------------- headline strip
function renderHeadline() {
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

// ---------------------------------------------------------------- learn it in 10 seconds
const GLOSSARY = {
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
  "prediction market": "A market on a yes-or-no question, like 'Will it snow in Chicago on Friday?'. A contract pays $1 if the answer is yes, so its price is the crowd's guess at the odds.",
};
function term(word, label = word, cls = "") {
  return el("button", { class: "term " + cls, type: "button", "aria-label": `What does ${word} mean?`, onclick: e => {
    e.stopPropagation();
    const g = document.getElementById("gloss"), r = e.currentTarget.getBoundingClientRect();
    g.replaceChildren(el("strong", {}, word.charAt(0).toUpperCase() + word.slice(1)), el("p", {}, GLOSSARY[word]));
    g.hidden = false;
    g.style.left = Math.max(8, Math.min(window.innerWidth - g.offsetWidth - 8, r.left)) + "px";
    g.style.top = (r.bottom + window.scrollY + 6) + "px";
  } }, label);
}
function renderGlossary() {
  const box = document.getElementById("glossary");
  if (box) box.replaceChildren(...Object.entries(GLOSSARY).map(([k, v]) => el("div", { class: "gl" }, el("dt", {}, k.charAt(0).toUpperCase() + k.slice(1)), el("dd", {}, v))));
}

// ---------------------------------------------------------------- missed updates
function lateBy() {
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
function renderRecap() {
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

window.addEventListener("resize", () => { clearTimeout(window._rz); window._rz = setTimeout(drawCurve, 150); });
boot();
