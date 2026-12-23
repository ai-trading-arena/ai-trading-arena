/* Charts: sparklines, the main value chart, the race track, odds histograms, drawdown, head-to-head,
   a bot's value chart and its holdings donut. */
import { SEG, avatar, chartW, color, colorOf, el, fmtDT, fmtDate, getJSON, isBuy, isContext, isFocus, key, laneK, markOf, nyDate, pct, shape, state, svg, usd, usdK, why } from "./ui.js";
import { openQuick, renderCards } from "./leaderboard.js";
export function sparkline(c) {
  const v = c.spark || [];
  if (v.length < 2) return null;
  const min = Math.min(...v), max = Math.max(...v), w = 200, h = 28, pad = 2;
  const pts = v.map((y, i) => `${(i / (v.length - 1)) * w},${h - pad - ((y - min) / (max - min || 1)) * (h - 2 * pad)}`).join(" ");
  return svg("svg", { class: "spark", viewBox: `0 0 ${w} ${h}`, preserveAspectRatio: "none", "aria-hidden": "true" },
    svg("polyline", { points: pts, fill: "none", stroke: colorOf(c), "stroke-width": 2, "vector-effect": "non-scaling-stroke", "stroke-dasharray": markOf(c).dash }));
}

// ---------------------------------------------------------------- main curve
export function seriesFor(season) {
  return season.competitors.filter(c => c.started).map(c => {
    const d = state.details[season.id + "/" + c.id] || { curve: [] };
    const idx = state.basis === "equity" ? 1 : 2;
    return { id: c.id, name: c.name, c, dashed: c.benchmark, points: d.curve.map(p => [Date.parse(p[0]), p[idx]]) };
  }).filter(s => s.points.length);
}

export function drawCurve() {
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

export function renderHighlightPicker() {
  const sel = document.getElementById("highlight"), all = state.season.competitors.filter(c => c.started);
  document.getElementById("highlight-wrap").hidden = all.length < 2;
  if (state.highlight && !all.some(c => c.id === state.highlight)) state.highlight = "";
  sel.replaceChildren(el("option", { value: "" }, "Everyone"),
    ...[...all].sort((a, b) => a.name.localeCompare(b.name)).map(c => el("option", { value: c.id, selected: c.id === state.highlight }, c.name)));
  sel.onchange = () => setHighlight(sel.value);
}

export function setHighlight(id) {
  state.highlight = id;
  state.userFocus = true;
  renderCards();
  drawCurve();
}

export function niceTicks(min, max, n = 5) {
  const span = max - min || 1, step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => span / s <= n) || mag * 10;
  const out = [];
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) out.push(v);
  return out;
}

export function lineChart(box, series, opts) {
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

export function curveTable(series) {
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

export function histogram(c, p) {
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

// ---------------------------------------------------------------- race track
// Every lane uses the same dollar scale and ends at that bot's own goal, so a $110K goal is a short lane and a
// $1M goal a long one (owner, Dec 22: lanes were all one length, which made small goals look as far away as big ones).
// The left quarter of the longest lane is the danger zone, $0 to the starting cash, the same width in every lane.
// Past the start the scale is a square root, squeezed toward the big goals so a $110K lane is still long enough to
// see a move. A gray tick in each lane shows where that bot would be if it had just bought the S&P 500.
export const RACE_START = 25;
export function lanePos(v, start, top) {        // % of the longest lane; top = the biggest goal in the race
  if (v <= start) return Math.max(0, (v / start) * RACE_START);
  return RACE_START + (100 - RACE_START) * Math.sqrt(Math.min(1, (v - start) / Math.max(1, top - start)));
}
// Both take the season being drawn: the League tab draws its own season, not the bots' one in state.season.
export function replayDays(s = state.season) {
  const days = new Set();
  for (const c of s.competitors.filter(c => c.started)) {
    const d = state.details[s.id + "/" + c.id];
    for (const p of (d && d.curve) || []) days.add(p[0].slice(0, 10));
  }
  return [...days].sort();
}
export function valueOn(c, day, s = state.season) {
  if (!day) return c.after_tax;
  const d = state.details[s.id + "/" + c.id], pts = (d && d.curve) || [];
  let v = c.started ? s.starting_cash : c.after_tax;
  for (const p of pts) { if (p[0].slice(0, 10) <= day) v = p[2]; else break; }
  return v;
}
export function renderRace(s = state.season, box = document.getElementById("race")) {
  const anyStarted = s.competitors.some(c => c.started);
  const days = anyStarted ? replayDays(s) : [];
  if (state.replay && state.replay.season !== s.id) state.replay = null;
  const lanesBox = el("div", { class: "lanes" });
  const drawLanes = day => {
    const start = s.starting_cash, bench = s.competitors.find(c => c.benchmark && c.started);
    const spRet = bench ? valueOn(bench, day, s) / start - 1 : null;
    const lanes = [...s.competitors].sort((a, b) => !!a.pending - !!b.pending || valueOn(b, day, s) - valueOn(a, day, s));
    const vals = lanes.map(c => valueOn(c, day, s));
    const top = Math.max(start * 1.5, ...lanes.map(c => c.goal || 0), ...vals);
    // A bot with no goal gets a lane as long as the race so far (the leader, or $150K), never a made-up finish line.
    const open = Math.max(lanePos(start * 1.5, start, top), ...vals.map(v => lanePos(v, start, top) + 4));
    lanesBox.replaceChildren(...lanes.map(c => {
      const v = valueOn(c, day, s), m = markOf(c);
      const len = Math.min(100, c.goal ? lanePos(c.goal, start, top) : open), at = P => `${Math.min(100, (P / len) * 100)}%`;
      const marker = svg("svg", { class: "racer", viewBox: "-8 -8 16 16", width: 18, height: 18, style: `left:${at(lanePos(v, start, top))}` }, shape(m.shape || "circle", 0, 0, 6, colorOf(c)));
      const ghost = spRet !== null && !c.benchmark ? el("span", { class: "ghost", title: "Where the S&P 500 would have it", style: `left:${at(lanePos(start * (1 + spRet), start, top))}` }) : null;
      return el("button", { class: "lane" + (c.pending ? " pending" : ""), onclick: () => openQuick(c), "aria-label": `${c.name}: ${usd(v)} after tax` },
        el("span", { class: "lane-name" }, key(c), avatar(c), el("span", { class: "lane-who" }, c.name.replace(" (buy & hold)", ""),
          el("span", { class: "lane-goal" }, c.goal ? "goal " + usdK(c.goal) : c.benchmark ? "the yardstick" : "no goal"))),
        el("span", { class: "track" + (c.goal ? "" : " nogoal"), style: `width:${len}%` }, el("span", { class: "danger", style: `width:${at(RACE_START)}` }), el("span", { class: "startline", style: `left:${at(RACE_START)}` }), c.goal ? el("span", { class: "flag", "aria-hidden": "true" }, "🏁") : null, ghost, marker),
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
      el("p", { class: "muted" }, anyStarted ? "Each lane ends at that bot's goal, on one shared scale: a short lane is a small goal. Left of the start line means it's losing money. The gray tick is where the S&P 500 would have it."
        : "Everyone is on the starting line. Each lane ends at that bot's own goal: a short lane is a small goal.")),
    ...[controls, lanesBox].filter(Boolean));
  drawLanes(null);
}

// Worst drop: how far the bot fell below its own best value so far (what traders call drawdown), as a sentence
// and a small chart that hangs below zero.
export function drawdownBox(curve, start) {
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
export function compareBox(season, c, bots) {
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
export function compareChart(series, start) {
  const W = chartW(), H = 200, m = { l: 48, r: 10, t: 10, b: 20 };
  const pts = series.map(([c, cv]) => [c, (cv || []).map(p => [Date.parse(p[0]), p[2] / start - 1])]).filter(([, p]) => p.length > 1);
  if (pts.length < 2) return el("p", { class: "muted small" }, "Not enough history to compare yet.");
  const xs = pts.flatMap(([, p]) => p.map(q => q[0])), ys = pts.flatMap(([, p]) => p.map(q => q[1])).concat([0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs); let lo = Math.min(...ys), hi = Math.max(...ys);
  const pad = Math.max((hi - lo) * 0.1, (0.02 - (hi - lo)) / 2); lo -= pad; hi += pad;   // at least 2% tall, so axis labels differ
  const X = t => m.l + (t - x0) / (x1 - x0 || 1) * (W - m.l - m.r), Y = v => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
  const cols = pts.map(([c], i) => c.benchmark ? "var(--series-0)" : ["var(--series-1)", "var(--series-3)"][i]), dash = ["", "6 4"];   // the S&P 500 stays gray
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "vchart", role: "img", "aria-label": pts.map(([c, p]) => `${c.name} ${pct(p[p.length - 1][1])}`).join(" vs ") });
  for (const v of niceTicks(lo, hi, 4)) root.append(svg("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: "var(--grid)" }), svg("text", { x: m.l - 6, y: Y(v) + 4, "text-anchor": "end", class: "axis-t" }, pct(v)));
  root.append(svg("line", { x1: m.l, x2: W - m.r, y1: Y(0), y2: Y(0), stroke: "var(--text-secondary)", "stroke-dasharray": "3 3" }));
  pts.forEach(([c, p], i) => root.append(svg("path", { d: p.map((q, k) => (k ? "L" : "M") + X(q[0]).toFixed(1) + " " + Y(q[1]).toFixed(1)).join(""), fill: "none", stroke: cols[i], "stroke-width": 2.5, "stroke-dasharray": dash[i] })));
  const last = pts.map(([, p]) => p[p.length - 1][1]), even = Math.abs(last[0] - last[1]) < 0.0005;   // same when rounded to 0.1%
  const lead = pts[last[0] >= last[1] ? 0 : 1][0];
  return el("div", {}, root, el("p", { class: "small" }, pts.map(([c, p], i) => el("span", { class: "cmp-key" }, el("i", { style: `border-top:3px ${i ? "dashed" : "solid"} ${cols[i]}` }), `${c.name} ${pct(p[p.length - 1][1])}`))),
    el("p", { class: "small" }, el("b", {}, even ? "About even so far." : `${lead.name} is ahead.`)));
}
export function valueChart(curve, trades, start, goal, c) {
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
    root.append(svg("path", { d: buy ? `M${x} ${y - 5}l5 8h-10z` : `M${x} ${y + 5}l5 -8h-10z`, fill: buy ? "var(--up)" : "var(--down)" }, svg("title", {}, `${fmtDT(tt)}: ${(w => typeof w === "string" ? w : w.textContent)(why(t, c))}`)));
  }
  return root;
}
// What a bot owns, by kind of holding. Each slice is labeled with its name and share (not color alone).
export const KINDS = [["stock", "Single companies"], ["etf", "Funds"], ["lev_etf", "2x and 3x funds"], ["option", "Options"],
  ["crypto", "Crypto"], ["event", "Prediction bets"], ["cash", "T-bills"]];
export function kindOf(sym) {
  if (/ /.test(sym)) return "option";
  if (/:(yes|no)$/.test(sym)) return "event";
  if (sym === "BIL") return "cash";
  return (state.summary.classes || {})[sym] || (sym.endsWith("-USD") ? "crypto" : "stock");
}
export function allocationDonut(pos) {
  const tot = {};
  // Crystal Ball's open bets carry their question (their symbol is the question text, which has spaces like an option's).
  const kd = p => p.question != null ? "event" : kindOf(p.sym);
  for (const p of pos) tot[kd(p)] = (tot[kd(p)] || 0) + Math.max(0, p.weight || 0);
  // Same color for the same kind on every bot.
  const parts = KINDS.map(([k, label], i) => ({ k, label, w: tot[k] || 0, color: SEG[i % SEG.length] })).filter(p => p.w > 0.005);
  if (!parts.length) return null;
  // Money not in any holding is cash: show it as its own slice, so the ring adds up to the whole account
  // (without it, 59% in bets and 41% in cash drew one "59%" slice filling the whole circle).
  const held = parts.reduce((a, b) => a + b.w, 0);
  if (held < 0.98) parts.push({ k: "idle", label: "Uninvested cash", w: 1 - held, color: "var(--series-ctx)" });
  // One kind only: a full ring says nothing a sentence can't.
  if (parts.length === 1) return el("p", { class: "muted" }, `Everything is in ${parts[0].k === "cash" ? "T-bills" : parts[0].label.toLowerCase()} right now.`);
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

