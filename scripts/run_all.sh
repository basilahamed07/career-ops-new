#!/usr/bin/env bash
# run_all.sh — Multi-user daily runner optimized for a single small server:
#   1. Collect jobs ONCE per country across all users (union of roles/keywords, shared _unknown cache).
#   2. Distribute each country's collected runs into each user's segregated kit_dir/data/runs/.
#   3. Run per-user prescore + AI scoring + site build with SKIP_COLLECT=1 (sequential by default:
#      USER_PARALLEL=1 for this server config, with same-day resume if interrupted).
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE" || exit 2
if [ -f "$HERE/.env" ]; then set -a; . "$HERE/.env"; set +a; fi

PY="$(command -v python3 || command -v python)"
USERS="${JOBFINDER_USERS:-$HOME/.config/job-finder-web/users.json}"
export RUN_DATE="${RUN_DATE:-$(date -u +%F)}"
export APIFY_STATE_FILE="${APIFY_STATE_FILE:-$HERE/data/apify-key-state.json}"
export SHARED_RUNS_DIR="${SHARED_RUNS_DIR:-$HERE/data/shared-runs}"
export AI_STATE_DIR="${AI_STATE_DIR:-$HERE/data/.ai-pool}"

mkdir -p "$HERE/data" "$HERE/logs"
exec 9>"$HERE/data/.run_all.lock"
flock -n 9 || { echo "Another run_all is already in progress — exiting."; exit 0; }

RUN_RETENTION_DAYS="${RUN_RETENTION_DAYS:-7}"
LOG_RETENTION_DAYS="${LOG_RETENTION_DAYS:-30}"
"$PY" "$HERE/scripts/collect_shared.py" --prune --shared-dir "$SHARED_RUNS_DIR" --users-file "$USERS" \
  --retention-days "$RUN_RETENTION_DAYS" --log-days "$LOG_RETENTION_DAYS" || true

kits=""
if [ -f "$USERS" ]; then
  kits="$("$PY" -c '
import json, sys
try:
    d = json.load(open(sys.argv[1]))
    seen = []
    for u in d.get("users", {}).values():
        k = u.get("kit_dir")
        if k and k not in seen:
            seen.append(k)
    print("\n".join(seen))
except Exception:
    pass
' "$USERS")"
fi
[ -n "$kits" ] || kits="$HERE"

failed=0

# Stage 1: shared country-grouped collection (unless disabled or single-kit fallback wanted)
if [ -z "${SKIP_SHARED_COLLECT:-}" ]; then
  echo "== Stage 1: shared country collection ($RUN_DATE)"
  "$PY" "$HERE/scripts/collect_shared.py" --date "$RUN_DATE" --shared-dir "$SHARED_RUNS_DIR" --users-file "$USERS" \
    || { echo "!! shared collection had failures"; failed=1; }
fi

# Stage 2: per-user scoring + report + site (sequential by default for this server config)
USER_PAR="${USER_PARALLEL:-1}"
case "$USER_PAR" in ''|*[!0-9]*|0) USER_PAR=1 ;; esac

run_user_kit() {
  local kit="$1"
  echo "== Stage 2 daily run (SKIP_COLLECT=1, RESUME=${RESUME:-1}): $kit"
  SKIP_COLLECT=1 RUN_DATE="$RUN_DATE" bash "$kit/scripts/run_daily.sh"
}

if [ "$USER_PAR" -le 1 ]; then
  while IFS= read -r kit; do
    [ -n "$kit" ] || continue
    run_user_kit "$kit" || { echo "!! failed: $kit"; failed=1; }
  done <<< "$kits"
else
  PIDS=()
  KIT_LIST=()
  while IFS= read -r kit; do
    [ -n "$kit" ] || continue
    while [ "${#PIDS[@]}" -ge "$USER_PAR" ]; do
      wait -n "${PIDS[@]}" 2>/dev/null || failed=1
      ALIVE=(); for p in "${PIDS[@]}"; do kill -0 "$p" 2>/dev/null && ALIVE+=("$p"); done
      PIDS=("${ALIVE[@]}")
    done
    run_user_kit "$kit" &
    PIDS+=("$!")
    KIT_LIST+=("$kit")
  done <<< "$kits"
  for p in "${PIDS[@]}"; do
    wait "$p" 2>/dev/null || failed=1
  done
fi

exit $failed
