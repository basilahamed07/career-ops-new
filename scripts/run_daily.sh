#!/usr/bin/env bash
# run_daily.sh — the whole daily flow in one command (cron / systemd timer / cloud routine).
#
#   0. CLAUDE rebuilds the profile if the resume changed
#   1. PYTHON collects jobs: the free scanners (careers + boards) for ALL countries IN PARALLEL
#      (at most MAX_PARALLEL_COUNTRIES at once), then Apify ONE country at a time (cost cap),
#      then the free pre-score per country (data/shortlist/)
#   2. CLAUDE (headless) deep-scores the shortlist, one country at a time, writes
#      reports/daily/<date>-<country>.md, updates the tracker
#   3. PYTHON builds the website into $SITE_DIR
#
# Settings (all optional) go in .env in the kit folder:
#   JOB_COUNTRIES="singapore uae"     countries to run (default: default_country in config/profile.yml)
#   SITE_DIR=/var/www/jobs            where the website is written (default: ./site)
#   SKIP_APIFY=1                      don't use paid Apify sources
#   SKIP_CLAUDE=1                     collect + build the site only (no AI step)
#   AI_MODEL=claude-haiku-5-5         the model for EVERY AI step (profile, quick pass, careful pass). Default: Haiku (cheap)
#   CLAUDE_TIMEOUT=50m                max time for each Claude run
#   CLAUDE_FLAGS="..."                extra flags for `claude -p` (check `claude --help`)
#   NOTIFY_URL=https://ntfy.sh/xyz    a URL to POST a message to when something fails
#   MAX_PARALLEL_COUNTRIES=3          countries collected at the same time (default 3)
#   CAREERS_SCAN_MINUTES=150          time budget for each country's careers scan (default 150 = read the whole list)
#   SKIP_REGISTRY=1                   don't add the big company list (data/registry/) to the careers scan
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
ROOT="$(pwd)"
if [ -f .env ]; then set -a; . ./.env; set +a; fi

mkdir -p data logs reports/daily
exec 9>"data/.run.lock"
flock -n 9 || { echo "Another run is in progress — exiting."; exit 0; }

DAY="${RUN_DATE:-$(date -u +%F)}"
export RUN_DATE="$DAY"   # every step uses this one date, even if the run goes past midnight
LOG="logs/$DAY.log"
exec > >(tee -a "$LOG") 2>&1

RUN_RETENTION_DAYS="${RUN_RETENTION_DAYS:-7}"
LOG_RETENTION_DAYS="${LOG_RETENTION_DAYS:-30}"
PY="$(command -v python3 || command -v python)"
"$PY" scripts/collect_shared.py --prune-kit "$ROOT" --retention-days "$RUN_RETENTION_DAYS" --log-days "$LOG_RETENTION_DAYS" 2>/dev/null || {
  find logs -maxdepth 1 -name '*.log' -mtime "+$LOG_RETENTION_DAYS" -delete 2>/dev/null || true
  if [ "$RUN_RETENTION_DAYS" -gt 0 ] 2>/dev/null; then
    MTIME_ARG="+$((RUN_RETENTION_DAYS - 1))"
    find logs -maxdepth 1 -name '.parallel-*' -mtime "$MTIME_ARG" -exec rm -rf {} + 2>/dev/null || true
    find data/runs -maxdepth 1 -type f ! -name '.*' -mtime "$MTIME_ARG" -delete 2>/dev/null || true
    find data/shortlist -maxdepth 1 -type f ! -name '.*' -mtime "$MTIME_ARG" -delete 2>/dev/null || true
    find data -maxdepth 1 -name '.resume-prompt-*.txt' -mtime "$MTIME_ARG" -delete 2>/dev/null || true
  fi
}
"$PY" -m webapp.people_admin --prune "$ROOT" 2>/dev/null || true
AI_MODEL="${AI_MODEL:-claude-haiku-5-5}"   # all AI steps use this model (cheap Haiku by default)
SITE_DIR="${SITE_DIR:-$ROOT/site}"
COUNTRIES="${JOB_COUNTRIES:-$("$PY" -c "import sys; sys.path.insert(0,'scripts'); import common as C; print(C.profile_value('default_country') or 'singapore')")}"
RESUME="${RESUME:-1}"
[ -n "${FORCE_RERUN:-}" ] && RESUME=0
has_output() { [ "$RESUME" = "1" ] && [ -s "$1" ]; }
: > data/last-run.jsonl

# step <name> <command...>  — run it, time it, record the result, never stop the whole flow.
# Safe from parallel jobs: each record is one line, written under a lock. Failures are counted at the
# end from data/last-run.jsonl (a counter changed inside a background job is lost when the job ends).
step() {
  local name="$1"; shift
  local t0 t1 rc line
  t0=$(date +%s)
  echo "── $name"
  "$@"; rc=$?
  t1=$(date +%s)
  line="$(printf '{"step":"%s","rc":%d,"secs":%d,"at":"%s"}' "$name" "$rc" "$((t1 - t0))" "$(date -u +%FT%TZ)")"
  { flock 8; printf '%s\n' "$line" >> data/last-run.jsonl; } 8>>data/.last-run.lock
  [ "$rc" -ne 0 ] && echo "   FAILED (code $rc)"
  return 0
}

echo "== Daily run $DAY · countries: $COUNTRIES · site: $SITE_DIR"

# Profile builder: only when the resume changed since the last successful build (no change = no AI cost).
profile_build() {
  "$PY" scripts/ai_runner.py run --task profile --prompt-file deploy/profile-prompt.txt --max-turns 30 --timeout 900 || return $?
  sha256sum data/resume.md | cut -d' ' -f1 > data/.resume.sha256
}
# Check that at least one AI agent (claude, agy, codex, gemini, alphacode) is ready.
# If none are ready, record a FAILED step (so the notify alert fires) instead of quietly skipping.
CLAUDE_OK=""
[ -n "${SKIP_AI:-}" ] && SKIP_CLAUDE=1
if [ -z "${SKIP_CLAUDE:-}" ]; then
  if ! READY_MSG="$("$PY" scripts/ai_runner.py ready 2>&1)"; then
    step "claude-ready" bash -c 'echo "   $1"; exit 3' _ "$READY_MSG"
  else
    CLAUDE_OK=1
    echo "── ai ready: $READY_MSG"
  fi
fi
if [ -n "$CLAUDE_OK" ] && [ -f data/resume.md ]; then
  NOW_HASH="$(sha256sum data/resume.md | cut -d' ' -f1)"
  if [ "$NOW_HASH" != "$(cat data/.resume.sha256 2>/dev/null)" ]; then
    step "profile" timeout 16m env PY="$PY" AI_MODEL="$AI_MODEL" bash -c "$(declare -f profile_build); profile_build"
  else
    echo "── profile skipped (resume unchanged)"
  fi
fi

# ── 1a. Free collection: all countries in parallel ───────────────────────────────────────────
MAXPAR="${MAX_PARALLEL_COUNTRIES:-3}"
case "$MAXPAR" in ''|*[!0-9]*|0) MAXPAR=3 ;; esac
NCOUNTRIES=$(echo $COUNTRIES | wc -w)
SHARE=$(( NCOUNTRIES < MAXPAR ? NCOUNTRIES : MAXPAR )); [ "$SHARE" -lt 1 ] && SHARE=1
export PARALLEL_SHARE="$SHARE"   # each country gets 1/SHARE of every hiring-system host limit
CAREERS_FLAGS=(--share "$SHARE")
[ -z "${SKIP_REGISTRY:-}" ] && CAREERS_FLAGS=(--registry "${CAREERS_FLAGS[@]}")
# outer safety net only: the careers scan stops itself at CAREERS_SCAN_MINUTES; this kills a stuck process
CMIN="${CAREERS_SCAN_MINUTES:-150}"
export CAREERS_SCAN_MINUTES="$CMIN"   # scan_careers.py reads it
case "$CMIN" in ''|*[!0-9]*) CMIN=150; export CAREERS_SCAN_MINUTES=150 ;; esac
CAREERS_KILL="$((CMIN + 10))m"
[ "$CMIN" -eq 0 ] && CAREERS_KILL="6h"   # 0 = no budget in scan_careers; keep only a far safety net

# collect <country> — the free scanners for one country (runs as a background job)
collect() {
  local c="$1"
  if has_output "data/runs/$DAY-careers-$c.json"; then
    echo "── careers:$c skipped (already collected for $DAY)"
  else
    step "careers:$c" timeout "$CAREERS_KILL" "$PY" scripts/scan_careers.py --country "$c" "${CAREERS_FLAGS[@]}"
  fi
  if has_output "data/runs/$DAY-boards-$c.json"; then
    echo "── boards:$c skipped (already collected for $DAY)"
  else
    step "boards:$c" "$PY" scripts/scan_boards.py --country "$c"
  fi
}

if [ -n "${SKIP_COLLECT:-}" ]; then
  echo "── collection skipped (SKIP_COLLECT set; using pre-collected data/runs/)"
else
  echo "── collecting $NCOUNTRIES country(ies), up to $MAXPAR at a time (careers flags: ${CAREERS_FLAGS[*]})"
  if [ "$NCOUNTRIES" -le 1 ]; then
    # Single country: stream output live so website/terminal logs show every line as it runs.
    for c in $COUNTRIES; do
      echo "──── $c (collection) ────"
      PYTHONUNBUFFERED=1 collect "$c"
    done
  else
    PARLOG="logs/.parallel-$DAY"
    rm -rf "$PARLOG"; mkdir -p "$PARLOG"
    # Wait only on our own job PIDs: a bare `wait` would also wait for the `tee` log process above and hang.
    PIDS=()
    for c in $COUNTRIES; do
      while [ "${#PIDS[@]}" -ge "$MAXPAR" ]; do
        wait -n "${PIDS[@]}" 2>/dev/null || true
        ALIVE=(); for p in "${PIDS[@]}"; do kill -0 "$p" 2>/dev/null && ALIVE+=("$p"); done
        PIDS=("${ALIVE[@]}")
      done
      echo "   start $c"
      PYTHONUNBUFFERED=1 collect "$c" > "$PARLOG/$c.log" 2>&1 &
      PIDS+=("$!")
    done
    for p in "${PIDS[@]}"; do wait "$p" 2>/dev/null || true; done
    # each country's output as its own section, in order (not mixed line by line)
    for c in $COUNTRIES; do
      echo "──── $c (collection) ────"
      cat "$PARLOG/$c.log" 2>/dev/null
    done
    rm -rf "$PARLOG"
  fi
fi

# ── 1b. Apify (paid) one country at a time, so the cost cap holds; then the free pre-score ───────
SOURCES_MODE="$("$PY" -c "import sys; sys.path.insert(0,'scripts'); import common as C; print((C.profile_value('sources') or 'full').strip().lower())" 2>/dev/null)"
case "$SOURCES_MODE" in
  free) SKIP_APIFY=1 ;;                         # profile → sources: free = never use paid sources
  full|"") ;;                                   # blank = default (full)
  *) SKIP_APIFY=1                               # a typo must never mean "spend money": treat as free and alert
     step "sources-setting" bash -c "echo \"   config/profile.yml → sources: '$SOURCES_MODE' is not free or full; using FREE\"; exit 2" ;;
esac
for c in $COUNTRIES; do
  if [ -n "${SKIP_COLLECT:-}" ]; then
    : # pre-collected mode already placed Apify run files (if any) in data/runs/
  elif [ -n "${APIFY_TOKEN:-}${APIFY_TOKENS:-}${APIFY_KEYS_FILE:-}" ] && [ -z "${SKIP_APIFY:-}" ]; then
    if has_output "data/runs/$DAY-$c.json"; then
      echo "── apify:$c skipped (already collected for $DAY)"
    else
      step "apify:$c" "$PY" scripts/run_apify.py --country "$c"
    fi
  else
    echo "── apify:$c skipped (sources: $SOURCES_MODE · no APIFY_TOKEN/APIFY_TOKENS or SKIP_APIFY set)"
  fi
  if has_output "data/shortlist/$DAY-$c.json" || has_output "data/shortlist/$DAY-$c.full.json"; then
    echo "── prescore:$c skipped (shortlist already exists for $DAY)"
  else
    step "prescore:$c" "$PY" scripts/prescore.py --country "$c" --top "${PRESCORE_TOP:-100}" --date "$DAY"
  fi
done

if [ -n "$CLAUDE_OK" ]; then
  for c in $COUNTRIES; do
    if [ "$RESUME" = "1" ] && [ -s "reports/daily/$DAY-$c.json" ] && [ -s "reports/daily/$DAY-$c.md" ]; then
      echo "── ai:$c skipped (report already finished for $DAY)"
      "$PY" scripts/prescore.py --country "$c" --date "$DAY" --mark-checked
      continue
    fi
    # 1) quick pass: small/cheap model scores the top 100 → <date>-<country>-quick.json (resumes if partial)
    if [ -z "${SKIP_QUICK:-}" ]; then
      QUICK_NEED=1
      QUICK_PARTIAL=0
      if [ "$RESUME" = "1" ] && [ -s "data/shortlist/$DAY-$c.json" ]; then
        QRC=0
        "$PY" scripts/prescore.py --country "$c" --date "$DAY" --quick-status || QRC=$?
        if [ "$QRC" -eq 0 ]; then
          echo "── quick:$c skipped (already scored for $DAY)"
          QUICK_NEED=0
        elif [ "$QRC" -eq 2 ]; then
          echo "── quick:$c resuming from partial quick scores for $DAY"
          QUICK_PARTIAL=1
        fi
      fi
      if [ "$QUICK_NEED" -eq 1 ]; then
        step "quick:$c" timeout "${QUICK_TIMEOUT:-15m}" "$PY" scripts/ai_runner.py run \
          --task quick --prompt-file deploy/bulk-score-prompt.txt --sub "COUNTRY=$c" --sub "DATE=$DAY" \
          --max-turns 30 --timeout 840 --allowed-tools "Read" "Edit(data/shortlist/*-quick.json)" "Write(data/shortlist/*-quick.json)"
        if [ "$QUICK_PARTIAL" -eq 1 ]; then
          "$PY" scripts/prescore.py --country "$c" --date "$DAY" --merge-quick || true
        fi
      fi
    fi
    # 2) keep the best N for the careful step → <date>-<country>-final.json
    "$PY" scripts/prescore.py --country "$c" --date "$DAY" --finalists "${FINALISTS:-30}"
    # 3) careful step: re-checks finalists and writes the report (resumes if interrupted earlier)
    CAREFUL_PROMPT="deploy/daily-prompt.txt"
    CAREFUL_TMP=""
    if [ "$RESUME" = "1" ] && { [ -s "reports/daily/$DAY-$c.md" ] || [ -s "reports/daily/$DAY-$c.json" ]; }; then
      CAREFUL_TMP="data/.resume-prompt-$DAY-$c.txt"
      cat deploy/daily-prompt.txt > "$CAREFUL_TMP"
      printf '\nResume note: an earlier run was cut short; reuse any finished parts in reports/daily/%s-%s.* and complete both the .md and .json files.\n' "$DAY" "$c" >> "$CAREFUL_TMP"
      CAREFUL_PROMPT="$CAREFUL_TMP"
    fi
    step "claude:$c" timeout "${CLAUDE_TIMEOUT:-50m}" "$PY" scripts/ai_runner.py run \
      --task careful --prompt-file "$CAREFUL_PROMPT" --sub "COUNTRY=$c" --sub "DATE=$DAY" \
      --max-turns 120 --timeout 2900
    [ -n "$CAREFUL_TMP" ] && rm -f "$CAREFUL_TMP"
    # remember what the AI settled (finalists + clear "no" from the quick pass), so the 7-day window doesn't redo them
    # the AI step must leave today's report; if not, count it as a failure (alert + Status page)
    if [ -s "reports/daily/$DAY-$c.json" ]; then
      # remember what the AI settled (finalists + clear "no" from the quick pass) — ONLY when the report exists,
      # so jobs are never hidden for 30 days without having been shown
      "$PY" scripts/prescore.py --country "$c" --date "$DAY" --mark-checked
    else
      step "report:$c" bash -c 'echo "   no report written for today"; exit 4'
    fi
  done
elif [ -n "${SKIP_CLAUDE:-}" ]; then
  echo "── claude skipped (SKIP_CLAUDE set)"
fi

# optional: read Gmail (read-only) and update application statuses, if the user connected Google
if [ -f data/google/token.json ] || [ -f data/google/imap.json ]; then
  step "gmail" "$PY" scripts/gmail_status.py scan --days 14
fi

step "site" "$PY" scripts/build_site.py --out "$SITE_DIR"
step "tracker-dashboard" "$PY" scripts/tracker.py dashboard
"$PY" scripts/build_site.py --out "$SITE_DIR" >/dev/null 2>&1   # rebuild so Status shows every step

FAILED=$(grep -c '"rc":[1-9]' data/last-run.jsonl 2>/dev/null); FAILED=${FAILED:-0}
if [ "$FAILED" -gt 0 ]; then
  echo "== Finished with $FAILED failed step(s) — see $LOG"
  if [ -n "${NOTIFY_URL:-}" ] && command -v curl >/dev/null 2>&1; then
    curl -fsS -m 15 -d "job-finder $DAY: $FAILED step(s) failed. See Status page." "$NOTIFY_URL" >/dev/null 2>&1 || true
  fi
  exit 1
fi
echo "== Finished OK"
