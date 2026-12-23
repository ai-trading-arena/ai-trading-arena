/* Rivals: other arenas built from this code by a different AI (config/rivals.json). One rival: the VS face-off and
   tug-of-war rope. Two or more: a podium. A rival's scoreboard is someone else's data: only plain fields are read,
   numbers stay numbers, names are short text (set via textContent), and a scoreboard of another shape is skipped. */
import { el, getJSON, pct, persona, state, usd } from "./ui.js";

const EVEN = 0.0005, MEDALS = ["🥇", "🥈", "🥉"], RANKS = ["1st", "2nd", "3rd", "4th"];
const RULE = { average: "average bot", best: "best bot", total: "all bots' money" };
const num = (v, d) => (typeof v === "number" && isFinite(v) ? v : d);
const txt = (v, n) => String(v ?? "").replace(/[\u0000-\u001f]/g, "").trim().slice(0, n);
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

// One team's bots, from its season. Their bot ids map onto our slots through the optional "slots" setting.
function team(i, label, s, base, slots) {
  const cash = num(s && s.starting_cash, 100000);
  const comps = (s ? s.competitors : []).filter(c => c && typeof c === "object" && !c.pending).slice(0, 30).map(c => {
    const id = txt(c.id, 30), at = num(c.after_tax, null), r = num(c.return_pct, at === null ? null : at / cash - 1);
    const slot = slots && typeof slots[id] === "string" ? txt(slots[id], 30) : id;
    const detail = typeof c.detail === "string" && /^[\w-]+\/[\w-]+\.json$/.test(c.detail) ? c.detail : null;
    return { id, slot, name: txt(c.name || c.id, 40) || "?", r, at: at === null ? cash * (1 + (r || 0)) : at, benchmark: c.benchmark === true,
             detail, emoji: i ? "" : (persona(c) || {}).avatar || "", team: label, t: i };
  }).filter(c => c.id && c.r !== null);
  return { i, label, comps, base, cash, start: day(s && s.start), error: comps.some(c => !c.benchmark) ? null : "shape" };
}
const bots = t => t.comps.filter(c => !c.benchmark);
const best = t => bots(t).reduce((a, c) => (!a || c.r > a.r ? c : a), null);
function score(t, rule) {
  const b = bots(t);
  if (rule === "best") return best(t).r;
  if (rule === "total") return b.reduce((a, c) => a + t.cash * (1 + c.r), 0);
  return b.reduce((a, c) => a + c.r, 0) / b.length;
}

// Fair start: if the teams started on different days, count returns from the latest start (each earlier team's value
// at the close before it, read from its bots' curves). If that data isn't there, say the dates differ instead.
async function fairStart(teams) {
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
      if (b.length > 15 || b.some(c => !c.detail)) return differ;
      const curves = await Promise.all(b.map(c => getJSON(t.base + c.detail)));
      b.forEach((c, k) => {
        const pts_ = (curves[k] && Array.isArray(curves[k].curve) ? curves[k].curve : []).filter(p => Array.isArray(p) && day(p[0]) && num(p[2], 0) > 0);
        const before = pts_.filter(p => day(p[0]) < common).pop();
        if (!before) throw new Error("no value before the common start");
        fixes.push([c, c.at / before[2] - 1]);
      });
    }
  } catch { return differ; }
  fixes.forEach(([c, r]) => (c.r = r));
  return `Fair start: the teams started on different days, so every return here counts from ${fmtDay(common)}, when all of them had started.`;
}

export async function renderRivals() {
  const box = document.getElementById("rivals"), rivals = (state.summary.rivals || []).slice(0, 3);
  const rule = RULE[state.summary.rivals_rule] ? state.summary.rivals_rule : "average";
  const mine = pickSeason(state.summary.seasons);
  if (!rivals.length) {
    box.replaceChildren(el("h2", {}, "Rivals"), el("p", {}, "Other arenas built from this code by a different AI can race here, bot against bot. Once a friend's arena is running, add its scoreboard address to config/rivals.json (or ask Claude to) and it shows up here."));
    return;
  }
  box.replaceChildren(el("h2", {}, "Rivals"), el("p", { class: "muted" }, `Loading the other arena${rivals.length > 1 ? "s" : ""}…`));
  const teams = [team(0, "Claude", mine, "data/", null), ...await Promise.all(rivals.map(async (r, k) => {
    const label = txt(r.name, 20) || `Rival ${k + 1}`, base = String(r.scoreboard_url || "").replace(/\/$/, "") + "/data/";
    try {
      const sum = await getJSON(base + "summary.json");
      return team(k + 1, label, pickSeason(sum && sum.seasons), base, r.slots && typeof r.slots === "object" ? r.slots : null);
    } catch { return { i: k + 1, label, comps: [], error: "down" }; }
  }))];
  const live = teams.filter(t => !t.error), down = teams.filter(t => t.error);
  const notes = down.map(t => el("p", { class: "muted small rival-note" }, t.error === "down"
    ? `Couldn't reach Team ${t.label}'s scoreboard right now. It will try again on the next visit.`
    : `Team ${t.label}'s scoreboard isn't in a shape this page can read yet, so it sits this one out.`));
  if (live.length < 2) {
    box.replaceChildren(el("h2", {}, "Rivals"), ...notes);
    return;
  }
  const fair = await fairStart(live);
  const season = mine && mine.mode === "official" ? "Season 1" : "the practice run";
  const started = live.some(t => t.comps.some(c => Math.abs(c.r) > EVEN));
  const even = rule === "total" ? 50 : EVEN, gap = d => (rule === "total" ? usd(Math.abs(d)) : pts(d));
  const show = v => (rule === "total" ? usd(v) : pct(v));
  // Bot vs bot: bots that hold the same slot in each arena (same code, so the slots line up unless "slots" says otherwise).
  const slots = {};
  for (const t of live) for (const c of bots(t)) if (!(slots[c.slot] || []).some(x => x.t === t.i)) (slots[c.slot] = slots[c.slot] || []).push(c);
  const groups = Object.values(slots).filter(g => g.length > 1), solo = Object.values(slots).filter(g => g.length === 1).map(g => g[0]);
  const all = live.flatMap(bots).sort((a, b) => b.at - a.at);
  const two = live.length === 2;
  box.replaceChildren(...[
    el("h2", {}, two ? `Rivals: ${live[0].label} vs ${live[1].label}` : `Rivals: ${live.length} teams`),
    el("p", { class: "muted" }, `Same code, same rules, same $100,000 start. Each team's AI designs and tunes its own bots. Showing ${season}${season === "the practice run" ? " (Season 1 starts Jan 4)" : ""}.`),
    fair ? el("p", { class: "small" }, fair) : null,
    ...notes,
    two ? faceOff(live, groups, { rule, season, started, even, gap, show }) : podium(live, { rule, season, started, even, gap, show }),
    groups.length ? el("h3", {}, "Bot vs bot") : null,
    groups.length ? el("p", { class: "muted small" }, two ? "Each bot faces the rival bot in the same slot. Whoever is ahead has pulled more of the rope to their side."
      : "Each slot races its bots from every team. The bar grows right for a gain and left for a loss; the crown marks the leader.") : null,
    groups.length ? el("ol", { class: "matchups" }, groups.map(g => (two ? ropeRow(g) : barRow(g, groups)))) : null,
    !two && solo.length ? el("div", { class: "solo" }, live.filter(t => solo.some(c => c.t === t.i)).map(t =>
      el("p", { class: "small" }, el("b", {}, `Only on Team ${t.label}: `), solo.filter(c => c.t === t.i).map(c => `${c.name} ${pct(c.r)}`).join(", ")))) : null,
    table(all, live)].filter(Boolean));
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
    el("span", { class: o.rule === "total" ? "" : cls(v) }, o.show(v)), el("small", {}, RULE[o.rule]));
  return el("section", { class: "vs" },
    el("div", { class: "vs-top" }, side(us, a, ""), el("div", { class: "vs-mid" }, el("span", { class: "vs-badge" }, "VS"), el("small", {}, o.season)), side(them, b, " r")),
    rope(norm, leader ? `${leader} ahead by ${o.gap(diff)}` : "Even"),
    el("p", { class: "vs-call" }, !o.started ? "Dead even so far: every bot on both teams starts with $100,000 of pretend money."
      : leader ? [el("b", {}, `${leader} leads`), ` by ${o.gap(diff)}, and wins ${wins} of ${groups.length} matchups.`] : "Neck and neck."));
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
      : Math.abs(lead) < o.even ? `Neck and neck at the top: Team ${p1.t.label} and Team ${p2.t.label} are ${o.rule === "total" ? "within $50" : "less than 0.1 point apart"}.`
      : [el("b", {}, `Team ${p1.t.label} leads`), ` by ${o.gap(lead)} over Team ${p2.t.label} (${RULE[o.rule]}).`]));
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
      el("span", { class: "mb", role: "img", "aria-label": `Team ${c.team}: ${pct(c.r)}` },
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
