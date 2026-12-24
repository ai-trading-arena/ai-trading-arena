#!/usr/bin/env bash
# Automatic rollback in the trading tick (architecture review P0-3, owner approved Dec 24).
#
# When the update itself crashes (scripts/tick_update.sh exit 3: nothing saved) twice in a row, the tick runs ONE
# more update on the previous released code, the `live-previous` branch. Only CI's `promote` job writes that branch
# (the live commit it is about to replace, as a fast-forward), so it is always code that passed every check before.
# Claude's checks then see the rollback in the run log and status.json and fix forward on main.
#
#   scripts/tick_rollback.sh decide <store>            roll back now? exit 0 yes, 1 no (the reason on stderr).
#        On yes it prints `previous_sha=<sha>` and `reason=<text>` lines for $GITHUB_OUTPUT. It first puts the store
#        back to its checkout: the crashed attempt still appended its own run-log row, which must not count.
#        env: GH_TOKEN, REPO (owner/name), GITHUB_RUN_ID (this run, left out of the list), LIVE_SHA (default HEAD)
#   scripts/tick_rollback.sh run <store> <code_dir>    reset the store, run <code_dir>/scripts/tick_update.sh once,
#        and on success mark this update's run-log rows rolled_back. Exit: tick_update.sh's own code; on any failure
#        the store is reset again, so nothing from either attempt can be saved.
#        env: LIVE_SHA (the release that crashed), PREV_SHA (the code that ran), plus what tick_update.sh needs
#   scripts/tick_rollback.sh reset <store>             put the store back to its checked-out state
#
# Rules (owner approved): roll back only when this update crashed AND (the previous completed tick run failed, or
# the previous saved update was itself a rollback). Never when live-previous is missing or is the same commit as
# live. One attempt per tick, never a loop: if the old code fails too, the crash comes from the data or the outside
# world, not the release, so the tick fails exactly as it did before this existed. Reads the run list with the job's
# own token (actions: read); never pushes, never prints a secret.
set -uo pipefail

reset_store() {
  git -C "$1" checkout -q -- . 2>/dev/null || true
  git -C "$1" clean -fdq 2>/dev/null || true
}

no() { echo "no rollback: $*" >&2; exit 1; }

# The last saved run-log row's rolled_back flag ("true" or "false"), standard library only.
last_rolled_back() {
  env -u GH_TOKEN -u GITHUB_TOKEN python3 - "$1" <<'PY'   # the run log needs no token
import json, pathlib, sys
files = sorted((pathlib.Path(sys.argv[1]) / "runs").glob("*.jsonl"))
row = {}
for f in reversed(files):
    lines = [l for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    if lines:
        try:
            row = json.loads(lines[-1])
        except ValueError:
            row = {}
        break
print("true" if isinstance(row, dict) and row.get("rolled_back") is True else "false")
PY
}

decide() {
  local store="$1" live prev runs concl reason
  reset_store "$store"
  live="${LIVE_SHA:-$(git rev-parse HEAD 2>/dev/null || true)}"
  [ -n "${GH_TOKEN:-}" ] && [ -n "${REPO:-}" ] || no "no token or repository name to read the run list"
  command -v gh >/dev/null && command -v jq >/dev/null || no "gh or jq is missing"
  prev=$(timeout 10 gh api "repos/$REPO/git/ref/heads/live-previous" --jq .object.sha 2>/dev/null) \
    || no "there is no live-previous branch yet (CI's promote job writes it at the next release)"
  [[ "$prev" =~ ^[0-9a-f]{40}$ ]] || no "live-previous did not read as a commit"
  [ "$prev" != "$live" ] || no "live-previous is the same commit as live, so there is no older code to run"
  if [ "$(last_rolled_back "$store")" = true ]; then
    reason="the previous update already ran on the previous code"
  else
    runs=$(timeout 10 gh api "repos/$REPO/actions/workflows/tick.yml/runs?status=completed&per_page=10" 2>/dev/null) \
      || no "could not read the previous tick runs"
    concl=$(jq -r --arg id "${GITHUB_RUN_ID:-0}" '[.workflow_runs[]
        | select((.id | tostring) != $id and .conclusion != "cancelled" and .conclusion != "skipped")]
        | sort_by(.created_at) | reverse | (.[0].conclusion // "")' <<< "$runs" 2>/dev/null) \
      || no "could not read the previous tick runs"
    case "$concl" in
      failure|timed_out|startup_failure) reason="the previous update failed too (two in a row)" ;;
      *) no "this is the first failure in a row (the previous tick: ${concl:-none}); the next update tries the new code again" ;;
    esac
  fi
  echo "previous_sha=$prev"
  echo "reason=$reason"
  echo "rolling back: $reason" >&2
}

run() {
  local store code rc
  store=$(cd "$1" && pwd) || exit 3
  code=$(cd "$2" && pwd) || exit 3
  [ -x "$code/scripts/tick_update.sh" ] || { echo "::error::the previous code has no scripts/tick_update.sh"; exit 3; }
  reset_store "$store"
  (cd "$code" && scripts/tick_update.sh "$store")
  rc=$?
  if [ "$rc" != 0 ]; then
    reset_store "$store"
    echo "::error::the previous code failed too (exit $rc), so the problem is in the data or an outside source, not the new release: nothing is saved this update"
    exit "$rc"
  fi
  python3 - "$store" "${LIVE_SHA:-}" "${PREV_SHA:-}" <<'PY' || { reset_store "$store"; echo "::error::could not mark the run log"; exit 3; }
import json, pathlib, subprocess, sys
store, live, prev = pathlib.Path(sys.argv[1]), sys.argv[2][:12] or None, sys.argv[3][:12] or None
marked = 0
for f in sorted((store / "runs").glob("*.jsonl")):
    rel = f.relative_to(store).as_posix()
    old = subprocess.run(["git", "-C", str(store), "show", f"HEAD:{rel}"], capture_output=True, text=True)
    base = len([l for l in old.stdout.splitlines() if l.strip()]) if old.returncode == 0 else 0
    lines = [l for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    if len(lines) <= base:
        continue
    for i in range(base, len(lines)):
        row = json.loads(lines[i])
        row.update(rolled_back=True, live_code=live, previous_code=prev)
        lines[i] = json.dumps(row, separators=(",", ":"))
        marked += 1
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
sys.exit(0 if marked else 1)
PY
  echo "::warning title=Rollback::Running on the previous code: the newest release failed twice; Claude's checks will fix it (release ${LIVE_SHA:0:12} crashed; this update ran ${PREV_SHA:0:12})"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    {
      echo "### Rollback: this update ran on the previous code"
      echo "The newest release (\`${LIVE_SHA:0:12}\`) crashed twice in a row, so this update ran \`${PREV_SHA:0:12}\` (live-previous)."
      echo "The run log and status.json say \`rolled_back: true\`. Fix forward on main (docs/RUNBOOK.md, section k)."
    } >> "$GITHUB_STEP_SUMMARY"
  fi
  exit 0
}

case "${1:-}" in
  decide) decide "${2:?usage: scripts/tick_rollback.sh decide <store>}" ;;
  run) run "${2:?usage: scripts/tick_rollback.sh run <store> <code_dir>}" "${3:?usage: scripts/tick_rollback.sh run <store> <code_dir>}" ;;
  reset) reset_store "${2:?usage: scripts/tick_rollback.sh reset <store>}" ;;
  *) echo "usage: scripts/tick_rollback.sh decide <store> | run <store> <code_dir> | reset <store>" >&2; exit 2 ;;
esac
