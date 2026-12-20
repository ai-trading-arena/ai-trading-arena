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
const pct = (v, d = 1) => (v > 0 ? "+" : "") + (v * 100).toFixed(d) + "%";
const color = slot => `var(--series-${slot || 0})`;
// Identity never rests on color alone (some viewers are red-green color blind):
// every bot also has its own line pattern and marker shape, every line is named
// at its end, and any player can be put in focus (everyone else turns gray).
// Family players can outnumber the palette, so they are gray until focused;
// a focused family player is a thick ink line with star markers.
const MARKS = { 0: { shape: null, dash: "5 4" }, 1: { shape: "circle", dash: "" }, 2: { shape: "square", dash: "10 4" },
  3: { shape: "triangle", dash: "10 3 2 3" }, 4: { shape: "diamond", dash: "1.5 4" },
  5: { shape: "tri-down", dash: "14 3 2 3 2 3" }, 6: { shape: "plus", dash: "5 2" } };  // whale, crystal ball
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

// ---------------------------------------------------------------- boot
async function boot() {
  try {
    state.summary = await getJSON("data/summary.json");
  } catch (e) {
    document.getElementById("cards").replaceChildren(el("p", { class: "empty" }, "No data yet. The first trading tick will create it."));
    return;
  }
  const seasons = state.summary.seasons;
  const pick = seasons.find(s => s.status === "live" && s.mode === "official") || seasons.find(s => s.status === "live")
    || seasons.find(s => s.status === "upcoming" && s.mode === "official") || seasons[seasons.length - 1];
  const sel = document.getElementById("season");
  sel.replaceChildren(...seasons.map(s => el("option", { value: s.id, selected: s.id === pick.id }, `${s.name} (${s.status})`)));
  sel.onchange = () => selectSeason(sel.value);
  document.querySelectorAll("[data-basis]").forEach(b => b.onclick = () => {
    state.basis = b.dataset.basis;
    document.querySelectorAll("[data-basis]").forEach(x => x.setAttribute("aria-pressed", x === b));
    drawCurve();
  });
  document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => showTab(b.dataset.tab));
  document.getElementById("detail-close").onclick = () => (document.getElementById("detail").hidden = true);
  renderHealth();
  renderReport();
  await selectSeason(pick.id);
}

function showTab(name) {
  document.querySelectorAll(".tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach(t => (t.hidden = t.id !== "tab-" + name));
  if (name === "odds") renderOdds();
}

async function selectSeason(id) {
  state.season = state.summary.seasons.find(s => s.id === id);
  document.getElementById("detail").hidden = true;
  renderMeta();
  renderCards();
  const comps = state.season.competitors.filter(c => c.started);
  await Promise.all(comps.map(async c => {
    const key = id + "/" + c.id;
    if (!state.details[key]) {
      try { state.details[key] = await getJSON(`data/${c.detail || id + "/" + c.id + ".json"}`); } catch { state.details[key] = { curve: [], trades: [] }; }
    }
  }));
  drawCurve();
}

// ---------------------------------------------------------------- season + cards
function renderMeta() {
  const s = state.season;
  const start = new Date(s.start), end = new Date(s.end), now = new Date();
  const total = Math.round((end - start) / 864e5), done = Math.max(0, Math.min(total, Math.round((now - start) / 864e5)));
  const bits = [
    el("span", {}, el("strong", {}, ({ rehearsal: "Practice run", family: "Family League", combined: "Bots and family together" })[s.mode] || "Official season"), " · ", fmtDate(start), " to ", fmtDate(end)),
    el("span", {}, s.status === "upcoming" ? (d => d <= 1 ? "Starts tomorrow" : `Starts in ${d} days`)(Math.ceil((start - now) / 864e5)) : s.status === "live" ? `Day ${done} of ${total}` : "Finished"),
    el("span", {}, "Starting cash ", usd(s.starting_cash)),
  ];
  document.getElementById("season-meta").replaceChildren(...bits);
  const banner = document.getElementById("banner");
  banner.hidden = s.mode !== "rehearsal";
  banner.textContent = "Practice run: the bots are trading at live prices to shake out bugs. Everything resets to $100,000 at the opening bell on Jan 4.";
}

function renderCards() {
  const comps = [...state.season.competitors].filter(c => !c.pending).sort((a, b) => b.after_tax - a.after_tax);
  const bench = comps.find(c => c.benchmark);
  // Bots still in research get their own cards at the end, unranked.
  const pendingCards = state.season.competitors.filter(c => c.pending).map(c =>
    el("div", { class: "card pending" },
      el("div", { class: "name" }, key(c), c.name),
      el("div", { class: "chips" }, el("span", { class: "chip" }, "In testing")),
      el("div", { class: "value muted" }, "$100,000 start"),
      c.goal ? el("div", { class: "goal" }, `Goal ${usdK(c.goal)}`) : null,
      el("p", { class: "muted pend" }, c.pending.replace(/^In testing: (.)/, (m, a) => a.toUpperCase()))));
  const cards = comps.map((c, i) => {
    const vsBench = bench && !c.benchmark && bench.started ? c.after_tax - bench.after_tax : null;
    const chips = [];
    if (c.locked_in) chips.push("🔒 Goal locked in");
    if (c.margin_calls) chips.push(`⚠️ ${c.margin_calls} margin call${c.margin_calls > 1 ? "s" : ""}`);
    if (c.benchmark) chips.push("Benchmark");
    const goalBlock = c.goal ? el("div", { class: "goal" },
      `Goal ${usdK(c.goal)} · ${Math.round((c.progress || 0) * 100)}% of the way`,
      el("div", { class: "bar", role: "progressbar", "aria-valuenow": Math.round((c.progress || 0) * 100), "aria-valuemin": 0, "aria-valuemax": 100 },
        el("span", { style: `width:${Math.min(100, (c.progress || 0) * 100)}%;background:${c.color_slot == null ? "var(--series-hl)" : color(c.color_slot)}` })))
      : el("div", { class: "goal" }, c.benchmark ? "Buys the S&P 500 and holds. The bar to beat." : c.owner === "family" ? "Family portfolio recipe" : "");
    return el("button", { class: "card" + (c.id === state.highlight ? " hl" : ""), onclick: () => { setHighlight(c.id === state.highlight ? "" : c.id); openDetail(c); } },
      c.started ? el("span", { class: "rank" }, "#" + (i + 1)) : null,
      el("div", { class: "name" }, key(c), c.name),
      el("div", { class: "value" }, usd(c.after_tax)),
      el("div", { class: "chg " + (!c.return_pct ? "flat" : c.return_pct > 0 ? "up" : "down") }, `${pct(c.return_pct || 0)} after tax`,
        vsBench !== null ? el("span", { class: "muted" }, ` · ${vsBench >= 0 ? "+" : ""}${usdK(vsBench)} vs S&P`) : null),
      goalBlock,
      sparkline(c),
      chips.length ? el("div", { class: "chips" }, chips.map(t => el("span", { class: "chip" }, t))) : null);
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
    ...[ctx ? el("span", { class: "leg muted" }, el("span", { class: "swatch", style: "background:var(--series-ctx)" }), `${ctx} other${ctx > 1 ? "s" : ""} in gray (hover, or pick in Focus)`) : null].filter(Boolean));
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
  for (let i = 0; i <= nx; i++) {
    const t = x0 + (i / nx) * (x1 - x0);
    axis.append(svg("text", { x: X(t), y: H - 6, "text-anchor": "middle" }, fmtDate(t)));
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
  // Direct labels at line ends, nudged apart to avoid collisions.
  const ends = series.filter(s => !isContext(s.c)).map(s => ({ s, y: Y(s.points[s.points.length - 1][1]) })).sort((a, b) => a.y - b.y);
  for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 14) ends[i].y = ends[i - 1].y + 14;
  for (const e of ends) root.append(svg("text", { x: W - m.r + 6, y: e.y + 4, "font-size": 11, fill: "var(--text-primary)" }, e.s.name.replace(" (buy & hold)", "")));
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
  if (!c.started) {
    body.push(el("p", { class: "muted" }, "Not trading yet."));
  } else {
    const t = c.tax || {};
    body.push(el("div", { class: "kv" },
      kv("Value after tax", usd(c.after_tax)), kv("Value before tax", usd(c.equity)), kv("Tax owed if sold now", usd(t.total || 0)),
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
    body.push(el("h3", {}, "Recent trades"), trades.length ? el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["When", "Side", "Symbol", "Qty", "Price", "Fees", "Gain", "Why"].map(h => el("th", {}, h)))),
      el("tbody", {}, trades.slice(0, 50).map(x => el("tr", {}, el("td", {}, fmtDT(x.time)), el("td", {}, x.side), el("td", {}, x.sym), el("td", {}, x.qty),
        el("td", {}, usd(x.price, 2)), el("td", {}, usd(x.fees, 2)), el("td", { class: (x.gain || 0) >= 0 ? "up" : "down" }, x.gain != null ? usd(x.gain) : ""), el("td", {}, x.reason))))))
      : el("p", { class: "muted" }, "No trades yet."));
  }
  document.getElementById("detail-body").replaceChildren(...body);
  panel.hidden = false;
  panel.scrollIntoView({ behavior: "smooth", block: "start" });
}
const kv = (k, v) => el("div", {}, el("small", {}, k), el("b", {}, v));

// ---------------------------------------------------------------- odds
async function renderOdds() {
  if (!state.backtest) {
    try { state.backtest = await getJSON("data/backtest.json"); } catch { document.getElementById("odds-intro").textContent = "No backtest yet."; return; }
  }
  const bt = state.backtest, comps = state.summary.seasons.find(s => s.mode === "official").competitors;
  document.getElementById("odds-intro").textContent =
    `Each strategy was run on every ${bt.window_days}-trading-day window from 2014 to ${bt.data_end}, starting with $100,000, with real costs and taxes. Updated ${fmtDT(bt.generated)}.`;
  const pf = c => bt.portfolios[c.id];
  const fmtP = v => v === null || v === undefined ? "n/a" : (v * 100).toFixed(1) + "%";
  document.getElementById("odds-table").replaceChildren(el("div", { class: "scroll" }, el("table", {},
    el("thead", {}, el("tr", {}, ...["Competitor", "Hit goal", "Made money", "Lost half", "Median", "Bad case (10%)", "Good case (90%)", "Long run / yr", "Worst drop"].map(h => el("th", {}, h)))),
    el("tbody", {}, comps.filter(pf).map(c => {
      const w = pf(c).windows_all, f = pf(c).full_run;
      return el("tr", {}, el("td", {}, key(c), c.name),
        el("td", {}, fmtP(w.hit_goal)), el("td", {}, fmtP(w.profit)), el("td", {}, fmtP(w.lose_half)), el("td", {}, usd(w.median)),
        el("td", {}, usd(w.p10)), el("td", {}, usd(w.p90)), el("td", {}, pct(f.cagr)), el("td", {}, pct(f.max_dd, 0)));
    })))));
  document.getElementById("odds-hists").replaceChildren(...comps.filter(pf).map(c => histogram(c, pf(c))));
}

function histogram(c, p) {
  const vals = p.outcomes, goal = p.goal, W = 260, H = 120, m = { l: 4, r: 4, t: 6, b: 18 };
  const lo = Math.min(...vals, 50000), hi = Math.max(...vals, goal ? Math.min(goal, Math.max(...vals) * 1.5) : 0, 130000);
  const nb = 24, bw = (hi - lo) / nb, bins = new Array(nb).fill(0);
  for (const v of vals) bins[Math.min(nb - 1, Math.max(0, Math.floor((v - lo) / bw)))]++;
  const maxB = Math.max(...bins), X = v => m.l + ((v - lo) / (hi - lo)) * (W - m.l - m.r), bh = v => (v / maxB) * (H - m.t - m.b);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${c.name}: distribution of 90-day outcomes` });
  bins.forEach((b, i) => {
    if (!b) return;
    const x = X(lo + i * bw) + 1, w = Math.max(1, X(lo + (i + 1) * bw) - X(lo + i * bw) - 2);
    const r = svg("rect", { x, y: H - m.b - bh(b), width: w, height: bh(b), rx: 2, fill: color(c.color_slot) });
    r.append(svg("title", {}, `${usdK(lo + i * bw)} to ${usdK(lo + (i + 1) * bw)}: ${b} windows`));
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
    root, el("div", { class: "muted", style: "font-size:12px" }, goal ? `Reached ${usdK(goal)} in ${(w.hit_goal * 100).toFixed(1)}% of windows` : `Made money in ${(w.profit * 100).toFixed(0)}% of windows`));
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
  const bits = [`Updated ${fmtDT(state.summary.generated)}`];
  if (t.quote_source) bits.push(`prices from ${t.quote_source === "alpaca" ? "Alpaca (real-time)" : t.quote_source === "yahoo" ? "Yahoo" : t.quote_source}`);
  if (t.session) bits.push(`market ${t.session}`);
  // "No active season" is normal between seasons, so it is not shown as a warning.
  const warn = (t.warnings || []).filter(w => w !== "no active season");
  if (warn.length) bits.push("⚠️ " + warn.join("; "));
  bits.push("Simulated money only. No real trades.");
  document.getElementById("health").textContent = bits.join(" · ");
}

window.addEventListener("resize", () => { clearTimeout(window._rz); window._rz = setTimeout(drawCurve, 150); });
boot();
