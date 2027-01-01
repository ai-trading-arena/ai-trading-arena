/* Cup points over time (owner, Jan 1: the Leaderboard's showpiece): one line per team across the race, from
   data/rivals_history.json (one row per New York day, cup points once scored). The last close runs on as a dashed
   "if it ended today" line to the finish flag; the leader's line is heavier with a soft glow. Numbers only, as text. */
import { cupFor, cupTeams, loadHistory, loadRivals } from "./cup.js";
import { el, fmtDate, fmtWDay, nyDayNum, shape, state, svg, table } from "./ui.js";

const SH = ["circle", "square", "triangle", "diamond"], f = v => (Number.isInteger(v) ? String(v) : v.toFixed(1));
const dn = d => Date.UTC(+d.slice(0, 4), d.slice(5, 7) - 1, +d.slice(8, 10)) / 864e5;
const ok = Number.isFinite, col = t => `var(--series-${t.i + 1})`;
const leadOf = (r, teams) => { const v = teams.map(t => [t.name, r.cup[t.name]]).filter(x => ok(x[1])).sort((a, b) => b[1] - a[1]);
  return v.length && (v.length === 1 || v[0][1] > v[1][1]) && v[0][1] > 0 ? v[0][0] : null; };
let last = [], rz;
addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => renderCupTrend(...last), 150); });

export async function renderCupTrend(box, s) {
  if (!box || (box.hidden = !s)) return;
  last = [box, s];
  const [data, past] = await Promise.all([loadRivals(), loadHistory()]);
  if (state.season !== s) return;
  const cup = cupFor(data, s), out = cup && Number.isFinite(cup.out_of) ? cup.out_of : 10;
  const rows = past.filter(r => r.season === s.id && /^\d{4}-\d\d-\d\d$/.test(r.d) && r.cup && typeof r.cup === "object");   // one per day, in order
  const teams = cupTeams(data, cup).filter(t => t.i !== null && rows.some(r => ok(r.cup[t.name])));
  const head = el("h2", {}, "Cup points over time");
  if (rows.length < 2 || !teams.length) {
    box.replaceChildren(head, el("p", { class: "muted" }, "The chart draws itself once the cup has been scored on two closes. Check back tomorrow."));
    return;
  }
  // Who led each close, how often the lead changed, and the days still to race.
  const leads = rows.map(r => leadOf(r, teams)), now = leads[leads.length - 1];
  let swaps = 0;
  leads.reduce((p, l) => { if (l && p && l !== p) swaps++; return l || p; }, null);
  const x0 = dn(rows[0].d), xl = dn(rows[rows.length - 1].d), x1 = Math.max(xl, nyDayNum(s.end)), togo = x1 - xl;
  const left = `${togo} day${togo === 1 ? "" : "s"}`, sub = [now ? `${now} has led ${leads.filter(l => l === now).length} of ${rows.length} closes.` : "All square at the top.",
    swaps ? `${swaps} lead change${swaps === 1 ? "" : "s"} so far.` : "No lead changes yet.",
    togo > 0 && s.status !== "finished" ? `${left} to the finish.` : "Final standings."].join(" ");
  // The container's width; on phones a shorter chart and number-only end labels.
  const W = Math.max(300, box.clientWidth - 28), thin = W < 560, H = thin ? 250 : 310;
  const m = { l: 26, r: thin ? 40 : 150, t: 26, b: 28 }, pw = W - m.l - m.r, ph = H - m.t - m.b;
  const X = d => m.l + ((d - x0) / (x1 - x0 || 1)) * pw, Y = v => m.t + (1 - v / out) * ph;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "ct-svg", role: "img",
    "aria-label": `Cup points by team over ${rows.length} closes, out of ${out}. Latest: ${teams.map(t => `${t.name} ${f(rows[rows.length - 1].cup[t.name] ?? 0)}`).join(", ")}. ${sub}` });
  const g = svg("g", { class: "grid" }), ax = svg("g", { class: "axis" }), step = ph / out >= 18 ? 1 : 2;
  for (let v = 0; v <= out; v++) {
    g.append(svg("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), ...(v % step ? { opacity: 0.5 } : {}) }));
    if ((!(v % step) && out - v >= step) || v === out) ax.append(svg("text", { x: m.l - 8, y: Y(v) + 4, "text-anchor": "end" }, String(v)));
  }
  // The stretch still to race: shaded, with the finish flag.
  if (togo > 0) root.append(svg("rect", { class: "ct-togo", x: X(xl), y: m.t, width: X(x1) - X(xl), height: ph }),
    svg("text", { class: "ct-note", x: (X(xl) + X(x1)) / 2, y: m.t - 8, "text-anchor": "middle" }, X(x1) - X(xl) > 70 ? left + " to go" : ""));
  root.append(g, ax, svg("line", { class: "ct-finish", x1: X(x1), x2: X(x1), y1: m.t - 4, y2: H - m.b }),
    svg("text", { class: "ct-note", x: X(x1), y: m.t - 8, "text-anchor": togo > 0 ? "middle" : "end" }, "🏁"));
  let px = -99;   // day labels at least 44px apart, clear of the finish date
  rows.forEach((r, k) => { const x = X(dn(r.d)), a = k ? 22 : 0;
    if (x - a - px >= 44 && X(x1) - x > 44) { ax.append(svg("text", { x, y: H - 8, "text-anchor": k ? "middle" : "start" }, fmtDate(r.d))); px = x + (k ? 22 : 44); } });
  ax.append(svg("text", { x: X(x1), y: H - 8, "text-anchor": "end" }, fmtDate(new Date(s.end))));
  // Lines: the leader's last so it sits on top, with the glow under it.
  const pts = t => rows.map(r => [dn(r.d), r.cup[t.name]]).filter(p => ok(p[1]));
  const d = p => p.map(([x, v], k) => `${k ? "L" : "M"}${X(x).toFixed(1)},${Y(v).toFixed(1)}`).join("");
  for (const t of [...teams].sort((a, b) => (a.name === now) - (b.name === now))) {
    const p = pts(t), lead = t.name === now, c = col(t), e = p[p.length - 1];
    if (lead) root.append(svg("linearGradient", { id: "ct-glow", x1: 0, x2: 0, y1: 0, y2: 1 }, svg("stop", { "stop-color": c, "stop-opacity": 0.28 }),
      svg("stop", { offset: 1, "stop-color": c, "stop-opacity": 0 })), svg("path", { d: d(p) + `L${X(e[0])},${Y(0)}L${X(p[0][0])},${Y(0)}Z`, fill: "url(#ct-glow)" }));
    root.append(svg("path", { d: d(p), fill: "none", stroke: c, "stroke-width": lead ? 3.5 : 2.25, "stroke-linejoin": "round", "stroke-linecap": "round" }),
      svg("line", { x1: X(e[0]), x2: X(x1), y1: Y(e[1]), y2: Y(e[1]), stroke: c, "stroke-width": 1.5, "stroke-dasharray": "3 4", opacity: 0.7 }),
      ...p.map(([x, v]) => shape(SH[t.i % 4], X(x), Y(v), lead ? 4.5 : 3.5, c)));
    if (lead) root.append(svg("circle", { class: "ct-halo", cx: X(e[0]), cy: Y(e[1]), r: 10, fill: c }));
  }
  // End labels at the finish line, nudged apart so none overlap.
  const ends = teams.map(t => ({ t, v: pts(t).pop()[1] })).map(o => ({ ...o, y: Y(o.v) })).sort((a, b) => a.y - b.y);
  ends.forEach((o, k) => { if (k) o.y = Math.max(o.y, ends[k - 1].y + (thin ? 17 : 19)); });
  const over = ends.length ? ends[ends.length - 1].y - (H - m.b + 4) : 0;
  if (over > 0) ends.forEach(o => (o.y -= over));
  for (const o of ends) root.append(shape(SH[o.t.i % 4], X(x1) + 10, o.y, 4.5, col(o.t)),
    svg("text", { x: X(x1) + 19, y: o.y + 5, class: "ct-end" + (o.t.name === now ? " lead" : "") }, f(o.v),
      thin ? null : svg("tspan", { class: "ct-name", dx: 6 }, o.t.name)));
  // Hover or tap a day: that close's points per team.
  const cross = svg("line", { y1: m.t, y2: H - m.b, class: "ct-cross", visibility: "hidden" }), hit = svg("rect", { x: m.l, y: 0, width: pw, height: H, fill: "transparent" });
  root.append(cross, hit);
  const tip = document.getElementById("tip");
  const move = ev => {
    const b = root.getBoundingClientRect(), px = ((ev.clientX - b.left) / b.width) * W;
    const r = rows.reduce((a, q) => (Math.abs(X(dn(q.d)) - px) < Math.abs(X(dn(a.d)) - px) ? q : a)), cx = X(dn(r.d));
    for (const [k, v] of [["x1", cx], ["x2", cx], ["visibility", "visible"]]) cross.setAttribute(k, v);
    const top = leadOf(r, teams);
    tip.replaceChildren(el("div", { class: "muted" }, fmtWDay(r.d) + " close"), ...teams.filter(t => ok(r.cup[t.name])).sort((a, b) => r.cup[b.name] - r.cup[a.name])
      .map(t => el("div", { class: "row" }, el("span", {}, el("i", { class: "team-dot", style: `background:${col(t)}` }), t.name, t.name === top ? " 👑" : ""), el("strong", {}, `${f(r.cup[t.name])} of ${out}`))));
    tip.hidden = false;
    tip.style.left = Math.max(8, Math.min(innerWidth - tip.offsetWidth - 8, ev.clientX + 14)) + "px";
    tip.style.top = Math.max(8, ev.clientY - tip.offsetHeight - 12) + "px";
  };
  hit.addEventListener("pointermove", move);
  hit.addEventListener("pointerdown", move);
  hit.addEventListener("pointerleave", () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); });
  const legend = el("div", { class: "legend ct-legend" }, ...teams.map(t => el("span", {},
    svg("svg", { viewBox: "0 0 24 12", width: 24, height: 12, "aria-hidden": "true" }, svg("line", { x1: 1, x2: 23, y1: 6, y2: 6, stroke: col(t), "stroke-width": 2.5 }), shape(SH[t.i % 4], 12, 6, 4, col(t))),
    t.name)), el("span", { class: "ct-key" }, "Dashed: if the race ended today"));
  box.replaceChildren(head, el("p", { class: "muted small ct-sub" }, sub), legend, el("div", { class: "ct-chart" }, root),
    el("details", { class: "table-view" }, el("summary", {}, "Table view"), table(["Close", ...teams.map(t => t.name)],
      [...rows].reverse().map(r => el("tr", {}, el("td", {}, fmtWDay(r.d)), ...teams.map(t => el("td", {}, ok(r.cup[t.name]) ? f(r.cup[t.name]) : "")))))));
}
