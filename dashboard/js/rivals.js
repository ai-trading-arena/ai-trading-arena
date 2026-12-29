/* Rivals: other arenas built from this code by a different AI (config/rivals.json). One rival: the VS face-off and
   tug-of-war rope. Two or more: a podium. Their scoreboards are fetched on our side (arena/rivals.py) into
   data/rivals.json, which has passed the private-words guard; this page never calls another site. Even so, only
   plain fields are read: ids are short tokens, numbers must be finite, names are text (set via textContent). */
import { el, getJSON, pct, persona, state, svg, usd } from "./ui.js";

const EVEN = 0.0005, MEDALS = ["🥇", "🥈", "🥉"], RANKS = ["1st", "2nd", "3rd", "4th"];
const RULE = { average: "average bot", best: "best bot", total: "all bots' money" };
const num = (v, d) => (typeof v === "number" && isFinite(v) ? v : d);
const txt = (v, n) => String(v ?? "").replace(/[\u0000-\u001f]/g, "").trim().slice(0, n);
const okId = v => typeof v === "string" && /^[a-z0-9_-]{1,30}$/i.test(v);
const day = s => (typeof s === "string" && /^\d{4}-\d\d-\d\d/.test(s) ? s.slice(0, 10) : null);
const fmtDay = d => new Date(d + "T12:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" });
const cls = v => (Math.abs(v) < EVEN ? "" : v > 0 ? "up" : "down");
const pts = v => `${Math.abs(v * 100).toFixed(1)} point${Math.abs(v * 100).toFixed(1) === "1.0" ? "" : "s"}`;
const dot = t => el("i", { class: "team-dot", style: `background:var(--series-${t.i + 1})`, "aria-hidden": "true" });

// Compare the official season once it has started; until then, the practice run.
function pickSeason(seasons) {
  const ok = (Array.isArray(seasons) ? seasons : []).filter(s => s && typeof s === "object" && Array.isArray(s.competitors));
  const off = ok.find(s => s.mode === "official"), reh = ok.find(s => s.mode === "rehearsal" && s.id === "rehearsal");
  return off && off.competitors.some(c => c && c.started) ? off : reh || off || ok[0] || null;
}

// One team: ours from our season, a rival's from data/rivals.json. Bots with a bad id, no money or a return that
// isn't a sane number are dropped; a team left with no bots sits out.
function team(i, label, src, extra = {}) {
  const cash = num(src && src.starting_cash, 100000), seen = new Map();
  const list = (src && Array.isArray(i ? src.bots : src.competitors) ? (i ? src.bots : src.competitors) : []).slice(0, 30);
  const comps = cash > 0 ? list.filter(c => c && typeof c === "object" && !c.pending && okId(c.id)).map(c => {
    const at = num(i ? c.at : c.after_tax, null), r = num(i ? c.r : c.return_pct, at === null ? null : at / cash - 1);
    if (r === null || r < -1 || r > 100 || seen.has(c.id)) return null;
    seen.set(c.id, true);
    return { id: c.id, slot: okId(c.slot) ? c.slot : c.id, name: txt(c.name || c.id, 40), r, at: at === null || at < 0 ? cash * (1 + r) : at,
             base: num(c.base, 0) > 0 ? c.base : null, detail: !i && typeof c.detail === "string" && /^[\w-]+\/[\w-]+\.json$/.test(c.detail) ? c.detail : null,
             benchmark: c.benchmark === true, emoji: i ? "" : (persona(c) || {}).avatar || "", team: label, t: i };
  }).filter(Boolean) : [];
  return { i, label, comps, cash, start: day(src && src.start), ...extra, error: extra.error || (comps.some(c => !c.benchmark) ? null : "shape") };
}
const bots = t => t.comps.filter(c => !c.benchmark);
const best = t => bots(t).reduce((a, c) => (!a || c.r > a.r ? c : a), null);
function score(t, rule) {
  const b = bots(t);
  if (rule === "best") return best(t).r;
  if (rule === "total") return b.reduce((a, c) => a + t.cash * (1 + c.r), 0);
  return b.reduce((a, c) => a + c.r, 0) / b.length;
}

// Fair start: if the teams started on different days, count returns from the latest start, from each earlier team's
// value at the close before it (a rival's comes with rivals.json; ours is read from our own bots' curves). If that
// data isn't there, say the dates differ instead.
let fairDay = null;
async function fairStart(teams) {
  fairDay = null;
  const ok = teams.filter(t => !t.error);
  if (ok.length < 2 || ok.some(t => !t.start)) return null;
  const common = ok.reduce((a, t) => (t.start > a ? t.start : a), "");
  if (ok.every(t => t.start === common)) return null;
  const differ = `The teams started on different days (${ok.map(t => `${t.label} ${fmtDay(t.start)}`).join(", ")}), so their returns cover different stretches.`;
  if (common > new Date().toISOString().slice(0, 10)) return differ;
  const fixes = [];
  try {
    for (const t of ok.filter(t => t.start < common)) {
      const b = bots(t);
      if (t.i) {
        if (t.baseDay !== common || b.some(c => !c.base)) return differ;
        b.forEach(c => fixes.push([c, c.at / c.base - 1]));
        continue;
      }
      if (b.length > 15 || b.some(c => !c.detail)) return differ;
      const curves = await Promise.all(b.map(c => getJSON("data/" + c.detail)));
      b.forEach((c, k) => {
        const pts_ = (curves[k] && Array.isArray(curves[k].curve) ? curves[k].curve : []).filter(p => Array.isArray(p) && day(p[0]) && num(p[2], 0) > 0);
        const before = pts_.filter(p => day(p[0]) < common).pop();
        if (!before) throw new Error("no value before the common start");
        fixes.push([c, c.at / before[2] - 1]);
      });
    }
  } catch { return differ; }
  fixes.forEach(([c, r]) => (c.r = r));
  fairDay = common;
  return `Fair start: the teams started on different days, so every return here counts from ${fmtDay(common)}, when all of them had started.`;
}

export async function renderRivals() {
  const box = document.getElementById("rivals"), rivals = (state.summary.rivals || []).slice(0, 3);
  const mine = pickSeason(state.summary.seasons);
  if (!rivals.length) {
    box.replaceChildren(el("h2", {}, "Rivals"), el("p", {}, "Other arenas built from this code by a different AI can race here, bot against bot. Once a friend's arena is running, add its scoreboard address to config/rivals.json (or ask Claude to) and it shows up here."));
    return;
  }
  box.replaceChildren(el("h2", {}, "Rivals"), el("p", { class: "muted" }, "Loading the rivals…"));
  let data = {};
  try { data = (await getJSON("data/rivals.json")) || {}; } catch { /* not fetched yet: every rival shows as unreachable */ }
  const got = Array.isArray(data.teams) ? data.teams.filter(t => t && typeof t === "object") : [];
  // The cup (Dec 28) is scored on our side (arena/cup.py, in data/rivals.json); the rope still shows average returns.
  const rule = data.rule === "cup" ? "average" : RULE[data.rule] ? data.rule : RULE[state.summary.rivals_rule] ? state.summary.rivals_rule : "average";
  const us = txt(state.summary.team_name, 30) || "Claude";
  const teams = [team(0, us, mine), ...rivals.map((r, k) => {
    const label = txt(r.name, 20) || `Rival ${k + 1}`, t = got.find(x => txt(x.name, 20) === label);
    return t && !t.error ? team(k + 1, label, t, { baseDay: day(t.base_day), official: t.official === true }) : { i: k + 1, label, comps: [], error: t && t.error === "shape" ? "shape" : "down" };
  })];
  const live = teams.filter(t => !t.error), down = teams.filter(t => t.error);
  const pending = (state.summary.rivals_pending || []).map(n => txt(n, 20)).filter(Boolean)
    .map(n => el("p", { class: "muted small rival-note" }, `${n} has signed up but hasn't shared its scoreboard yet. It joins here as soon as it does.`));
  const notes = [...pending, ...down.map(t => el("p", { class: "muted small rival-note" }, t.error === "down"
    ? `Couldn't reach ${t.label}'s scoreboard at the last update. It will try again on the next one.`
    : `${t.label}'s scoreboard isn't in a shape this page can read yet, so it sits this one out.`))];
  if (live.length < 2) {
    box.replaceChildren(el("h2", {}, "Rivals"), ...notes);
    return;
  }
  // Like with like: a team that can only show the other kind of run (its Season 1 against our practice run, or the
  // reverse) is named plainly, and returns are not lined up by date across different runs.
  const ourOff = !!mine && mine.mode === "official", odd = live.filter(t => t.i && t.official !== ourOff);
  const runs = odd.length ? `Not the same run: ${us} shows ${ourOff ? "Season 1" : "its practice run"}, while ${odd.map(t => t.label).join(" and ")} ${odd.length > 1 ? "show" : "shows"} ${ourOff ? "a practice run" : "Season 1"}.` : null;
  const fair = runs || await fairStart(live);
  if (runs) fairDay = null;
  const label = rule === "total" && fairDay ? `all bots' money, counted from ${fmtDay(fairDay)}` : RULE[rule];
  const season = ourOff ? "Season 1" : "the practice run";
  const started = live.some(t => t.comps.some(c => Math.abs(c.r) > EVEN));
  const even = rule === "total" ? 50 : EVEN, gap = d => (rule === "total" ? usd(Math.abs(d)) : pts(d));
  const show = v => (rule === "total" ? usd(v) : pct(v));
  // Bot vs bot: bots that hold the same slot in each arena (same code, so the slots line up unless "slots" says otherwise).
  const slots = new Map();
  for (const t of live) for (const c of bots(t)) { const g = slots.get(c.slot) || []; if (!g.some(x => x.t === t.i)) slots.set(c.slot, [...g, c]); }
  const groups = [...slots.values()].filter(g => g.length > 1), solo = [...slots.values()].filter(g => g.length === 1).map(g => g[0]);
  const all = live.flatMap(bots).sort((a, b) => b.r - a.r);   // by the return shown (after a fair start, not by balance)
  const two = live.length === 2;
  const report = two ? await battleReport(mine, live[1].label, rule) : null;
  box.replaceChildren(...[
    el("h2", {}, two ? `Rivals: ${live[0].label} vs ${live[1].label}` : `Rivals: ${live.length} teams`),
    el("p", { class: "muted" }, `Same code, same rules, same $100,000 start. Each team's AI designs and tunes its own bots. Showing ${season}${season === "the practice run" ? " (Season 1 starts Jan 4)" : ""}.`),
    fair ? el("p", { class: "small" }, fair) : null,
    ...notes,
    two ? faceOff(live, groups, { rule, label, season, started, even, gap, show }) : podium(live, { rule, label, season, started, even, gap, show }),
    data.rule === "cup" ? cupTable(data.cup) : null,
    report,
    groups.length ? el("h3", {}, "Bot vs bot") : null,
    groups.length ? el("p", { class: "muted small" }, two ? "Each bot faces the rival bot in the same slot. Whoever is ahead has pulled more of the rope to their side."
      : "Each slot races its bots from every team. The bar grows right for a gain and left for a loss; the crown marks the leader.") : null,
    groups.length ? el("ol", { class: "matchups" }, groups.map(g => (two ? ropeRow(g) : barRow(g, groups)))) : null,
    !two && solo.length ? el("div", { class: "solo" }, live.filter(t => solo.some(c => c.t === t.i)).map(t =>
      el("p", { class: "small" }, el("b", {}, `Only on ${t.label}: `), solo.filter(c => c.t === t.i).map(c => `${c.name} ${pct(c.r)}`).join(", ")))) : null,
    table(all, live)].filter(Boolean));
}

// The 10-point cup (Season 1 rules with the rival arenas, Dec 28): each cup's winner and points, the totals, and any
// notes (a Real-Money Cup not awarded, a team short of bots for the bonuses). Text from rivals is set as text only.
function cupTable(c) {
  if (!c || !Array.isArray(c.cups)) return null;
  const pts = c.points && typeof c.points === "object" ? c.points : {};
  const fmt = v => (Number.isInteger(v) ? String(v) : num(v, 0).toFixed(1));
  const teams = Object.keys(pts).map(k => txt(k, 20)).sort((a, b) => num(pts[b], 0) - num(pts[a], 0));
  const who = cp => (cp.winners || []).length ? cp.winners.map(w => txt(w.team, 20) + (w.bot ? ` (${txt(w.bot, 40)})` : "")).join(" and ") : "Not awarded yet";
  return el("div", { class: "cup" }, el("h3", {}, "🏆 The 10-point cup"),
    el("p", { class: "muted small" }, "Season 1 rules agreed with the rival arenas: 2 points for the best Moonshot bot, 3 for the best real-money bot (return divided by its worst drop, and it must beat the S&P 500), 3 for the best Active Alpha bot, 2 bonus points for depth, and 1 for the best prediction-market bot when at least two teams enter one."),
    el("table", { class: "cup-table" }, el("thead", {}, el("tr", {}, el("th", {}, "Cup"), el("th", {}, "Leading"), el("th", {}, "Points"))),
      el("tbody", {}, c.cups.map(cp => el("tr", {}, el("td", {}, txt(cp.title, 60)), el("td", {}, who(cp)), el("td", {}, fmt(num(cp.points, 0))))))),
    el("p", { class: "cup-total" }, teams.flatMap((t, i) => [i ? " · " : "", el("b", {}, t), ` ${fmt(num(pts[t], 0))}`]), ` (out of ${num(c.out_of, 10)})`),
    (c.notes || []).length ? el("ul", { class: "muted small" }, c.notes.slice(0, 6).map(n => el("li", {}, txt(n, 200)))) : null);
}

// Battle report (backlog R1, Dec 28): Claude's note on the rivalry, written each evening, plus the record from
// data/rivals_history.json (one row per day: each team's average and best bot): days won, the current streak, the
// biggest lead each side has held, lead changes, and the daily gap as a small line (above the middle: Claude ahead).
async function battleReport(mine, rival, rule) {
  const us = txt(state.summary.team_name, 30) || "Claude";
  let rows = [];
  try { rows = await getJSON("data/rivals_history.json"); } catch { /* no history yet */ }
  const k = rule === "best" ? "best" : "avg";
  const g = (Array.isArray(rows) ? rows : []).filter(r => r && r.season === (mine && mine.id) && r.us && r.them && r.them[rival] && day(r.d))
    .map(r => ({ d: day(r.d), v: num(r.us[k], 0) - num(r.them[rival][k], 0) }));
  const note = state.summary.rivals_daily, today = new Date().toISOString().slice(0, 10);
  const fresh = note && note.text && note.date && (new Date(today) - new Date(note.date)) / 864e5 <= 2;
  if (!g.length && !fresh) return null;
  const sign = v => (v > EVEN ? 1 : v < -EVEN ? -1 : 0);
  const won = g.filter(x => sign(x.v) > 0).length, lost = g.filter(x => sign(x.v) < 0).length;
  let streak = 0;
  for (let i = g.length - 1; i >= 0 && sign(g[i].v) !== 0 && sign(g[i].v) === sign(g[g.length - 1].v); i--) streak++;
  const changes = g.slice(1).filter((x, i) => sign(x.v) && sign(g[i].v) && sign(x.v) !== sign(g[i].v)).length;
  const best = Math.max(0, ...g.map(x => x.v)), worst = Math.min(0, ...g.map(x => x.v));
  const facts = g.length ? [
    `Days ahead at the close: ${us} ${won}, ${rival} ${lost}.`,
    streak > 1 ? `${sign(g[g.length - 1].v) > 0 ? us : rival} has led ${streak} days running.` : "",
    best > EVEN ? `${us}'s biggest lead: ${pts(best)}.` : "", worst < -EVEN ? `${rival}'s biggest lead: ${pts(-worst)}.` : "",
    `Lead changes: ${changes}.`].filter(Boolean).join(" ") : "";
  let chart = null;
  if (g.length > 1) {
    const W = 240, H = 44, m = Math.max(EVEN * 4, ...g.map(x => Math.abs(x.v))), X = i => 2 + i * (W - 4) / (g.length - 1), Y = v => H / 2 - (v / m) * (H / 2 - 3);
    chart = svg("svg", { class: "battle-line", viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img",
      "aria-label": `The daily gap: ${g.length} days, above the middle when ${us} was ahead` },
      svg("line", { x1: 0, x2: W, y1: H / 2, y2: H / 2, class: "battle-zero" }),
      svg("polyline", { points: g.map((x, i) => `${X(i).toFixed(1)},${Y(x.v).toFixed(1)}`).join(" "), class: "battle-gap" }));
  }
  return el("div", { class: "battle" }, el("h3", {}, "Battle report"),
    fresh ? el("p", { class: "battle-note" }, txt(note.text, 700)) : null,
    facts ? el("p", { class: "small" }, facts) : null, chart,
    chart ? el("p", { class: "muted small" }, `The line is the gap at each day's close: above the middle, ${us} was ahead.`) : null);
}

// Tug-of-war: the team that's ahead has pulled more of the rope to its side (1 point of return = 10%, capped).
function rope(diff, label, small) {
  const pos = 50 + Math.max(-42, Math.min(42, diff * 1000));
  return el("div", { class: "rope" + (small ? " small" : ""), role: "img", "aria-label": label },
    el("span", { class: "rope-l", style: `width:${pos}%` }), el("span", { class: "rope-r", style: `width:${100 - pos}%` }),
    el("i", { class: "knot", style: `left:${pos}%` }));
}
function faceOff([us, them], groups, o) {
  const a = score(us, o.rule), b = score(them, o.rule), diff = a - b;
  const leader = Math.abs(diff) < o.even ? null : diff > 0 ? us.label : them.label;
  const norm = o.rule === "total" ? diff / (us.cash * Math.max(bots(us).length, bots(them).length)) : diff;
  const wins = groups.filter(g => (g[0].r - g[1].r) * Math.sign(diff) > EVEN).length;
  const side = (t, v, r) => el("div", { class: "vs-team" + r }, el("small", {}, "Team"), el("b", {}, t.label),
    el("span", { class: o.rule === "total" ? "" : cls(v) }, o.show(v)), el("small", {}, o.label));
  return el("section", { class: "vs" },
    el("div", { class: "vs-top" }, side(us, a, ""), el("div", { class: "vs-mid" }, el("span", { class: "vs-badge" }, "VS"), el("small", {}, o.season)), side(them, b, " r")),
    rope(norm, leader ? `${leader} ahead by ${o.gap(diff)}` : "Even"),
    el("p", { class: "vs-call" }, !o.started ? "Dead even so far: every bot on both teams starts with $100,000 of pretend money."
      : leader ? [el("b", {}, `${leader} leads`), ` by ${o.gap(diff)}${groups.length ? `, and wins ${wins} of ${groups.length} matchups` : ""}.`] : "Neck and neck."));
}
function podium(live, o) {
  const ranked = live.map(t => ({ t, s: score(t, o.rule), b: best(t) })).sort((x, y) => y.s - x.s);
  const [p1, p2] = ranked, lead = p1.s - p2.s;
  const order = ranked.length > 2 ? [1, 0, 2, 3].filter(k => ranked[k]) : [0, 1];
  return el("section", { class: "vs" },
    el("ol", { class: "pod", "aria-label": "Team standings" }, ranked.map(({ t, s, b }, k) => {
      return el("li", { class: `pod-step p${k + 1}`, style: `order:${order.indexOf(k)}` },
        el("b", { class: "pod-team" }, dot(t), t.label),
        el("span", { class: "pod-score " + (o.rule === "total" ? "" : cls(s)) }, o.show(s)),
        el("small", {}, `Best: ${b.emoji ? b.emoji + " " : ""}${b.name} ${pct(b.r)}`),
        el("span", { class: "pod-block" }, el("span", { "aria-hidden": "true" }, MEDALS[k] || ""), RANKS[k]));
    })),
    el("p", { class: "vs-call" }, !o.started ? "Dead even so far: every bot on every team starts with $100,000 of pretend money."
      : Math.abs(lead) < o.even ? `Neck and neck at the top: ${p1.t.label} and ${p2.t.label} are ${o.rule === "total" ? "within $50" : "less than 0.1 point apart"}.`
      : [el("b", {}, `${p1.t.label} leads`), ` by ${o.gap(lead)} over ${p2.t.label} (${o.label}).`]));
}
function ropeRow([a, b]) {
  const d = a.r - b.r, lead = d > EVEN ? "a" : d < -EVEN ? "b" : null;
  const side = (c, k) => el("div", { class: "mu-side " + k + (lead === k ? " win" : "") },
    el("b", {}, (lead === k ? "🏆 " : "") + (c.emoji ? c.emoji + " " : "") + c.name), el("span", { class: cls(c.r) }, pct(c.r)));
  return el("li", { class: "mu" }, side(a, "a"), rope(d, Math.abs(d) < EVEN ? "Even" : `${d > 0 ? a.name : b.name} ahead by ${pts(d)}`, true), side(b, "b"));
}
function barRow(g, groups) {
  const max = Math.max(0.001, ...groups.flat().map(c => Math.abs(c.r)));
  const s = [...g].sort((x, y) => y.r - x.r), crown = s[0].r - s[1].r > EVEN ? s[0] : null;
  return el("li", { class: "mu3" }, el("b", {}, g[0].emoji ? g[0].emoji + " " : "", g[0].name), el("ul", {}, g.map(c => {
    const w = Math.abs(c.r) / max * 50;
    return el("li", { class: crown === c ? "win" : "" }, el("span", { class: "mb-team" }, crown === c ? "👑 " : "", c.team),
      el("span", { class: "mb", role: "img", "aria-label": `${c.team}: ${pct(c.r)}` },
        el("i", { style: `left:${c.r < 0 ? 50 - w : 50}%;width:${w}%;background:var(--series-${c.t + 1})` })),
      el("span", { class: "mb-v " + cls(c.r) }, pct(c.r)));
  })));
}
// Every bot, one leaderboard, with a team filter.
function table(all, live) {
  const tbody = el("tbody", {}), pick = el("div", { class: "moves-pick", role: "group", "aria-label": "Show bots from" });
  const fill = f => {
    tbody.replaceChildren(...all.filter(c => !f || c.team === f).map((c, i) => el("tr", {}, el("td", {}, i + 1), el("td", {}, c.name),
      el("td", {}, el("span", { class: "team-tag" }, dot(live.find(t => t.i === c.t)), c.team)), el("td", {}, usd(c.at)), el("td", { class: cls(c.r) }, pct(c.r)))));
    pick.replaceChildren(...["", ...live.map(t => t.label)].map(l => el("button", { class: "pill" + (l === f ? " on" : ""), "aria-pressed": String(l === f), onclick: () => fill(l) },
      l ? dot(live.find(t => t.label === l)) : null, l || "All")));
  };
  fill("");
  return el("details", { class: "table-view" }, el("summary", {}, `Every bot, one leaderboard (${all.length})`), pick,
    el("div", { class: "scroll" }, el("table", {}, el("thead", {}, el("tr", {}, ...["#", "Bot", "Team", "Value after tax", "Change"].map(h => el("th", {}, h)))), tbody)));
}
