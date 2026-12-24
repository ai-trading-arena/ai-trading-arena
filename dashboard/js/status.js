/* The "System status" line on the About tab: data/status.json, written at the end of every trading update by the
   arena's self-check (arena/monitor.py, limits in config/schedule.json). Ids only, set via textContent.
   The file says when it turns stale (stale_warn_after, stale_fail_after), so no schedule lives here. */
import { getJSON, NY } from "./ui.js";

const clock = t => new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", timeZone: NY }).format(new Date(t)) + " ET";

export function statusLine(st, now = Date.now()) {
  if (!st || !st.generated) return { level: "WARN", text: "System status: not published yet." };
  const t = x => (x ? new Date(x).getTime() : Infinity), at = clock(st.generated);
  if (now > t(st.stale_fail_after))
    return { level: "FAIL", text: `System status: no check since ${at}, so trading updates look stopped. The numbers here may be stale.` };
  if (now > t(st.stale_warn_after))
    return { level: "WARN", text: `System status: the last check was at ${at}; updates are running late.` };
  if (st.overall === "OK") return { level: "OK", text: `All systems normal, checked ${at}.` };
  const head = st.overall === "FAIL" ? "Problem" : "Being watched";
  return { level: st.overall, text: `${head}: ${(st.summary || "see the run log").replace(/\.$/, "")} (checked ${at}).` };
}

export async function renderStatus() {
  const box = document.getElementById("system-status");
  if (!box) return;
  let st = null;
  try { st = await getJSON("data/status.json"); } catch (e) { /* not published yet: say so below */ }
  const s = statusLine(st);
  box.textContent = s.text;
  box.dataset.level = s.level;
}
