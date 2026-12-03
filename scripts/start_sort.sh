#!/usr/bin/env bash
# start_sort.sh — run the company sort in the background, on its own.
# It keeps running when you close the terminal or the Claude session.
#
#   bash scripts/start_sort.sh          # start the full sort (all companies)
#   bash scripts/start_sort.sh night    # start only tonight's one-seventh (what the timer does)
#   bash scripts/start_sort.sh failed   # re-try only the companies that failed last time
#   bash scripts/start_sort.sh status   # is it running? + progress
#   bash scripts/start_sort.sh stop     # stop it safely (progress is saved)
#
# Log: logs/sort-<date>.log · PID: data/registry/sort.pid
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
PIDFILE="data/registry/sort.pid"
LOG="logs/sort-$(date -u +%F).log"
mkdir -p logs data/registry

is_running() { [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }

case "${1:-all}" in
  status)
    if is_running; then echo "Sort is running (PID $(cat "$PIDFILE")). Log: $LOG"; else echo "Sort is not running."; fi
    python3 scripts/sort_progress.py
    ;;
  stop)
    if is_running; then
      kill -TERM "$(cat "$PIDFILE")"
      echo "Stop signal sent. It finishes the pages it already started, saves, and exits (can take a minute)."
    else
      echo "Sort is not running."
    fi
    ;;
  all|night|failed)
    if is_running; then
      echo "Sort is already running (PID $(cat "$PIDFILE")). Check it: bash scripts/start_sort.sh status"
      exit 0
    fi
    ARGS=""
    [ "${1:-all}" = "all" ] && ARGS="--all"
    [ "${1:-all}" = "failed" ] && ARGS="--failed"
    # optional settings (REGISTRY_SORT_WORKERS, REGISTRY_SORT_MINUTES) from .env, like run_daily.sh
    if [ -f .env ]; then set -a; . ./.env; set +a; fi
    # setsid + nohup: its own session, so closing this terminal / Claude doesn't stop it
    setsid nohup nice -n 10 python3 scripts/sort_registry.py $ARGS >> "$LOG" 2>&1 < /dev/null &
    echo $! > "$PIDFILE"
    sleep 2
    if is_running; then
      echo "Sort started in the background (PID $(cat "$PIDFILE"))."
      echo "Progress: python3 scripts/sort_progress.py   ·   Log: $LOG   ·   Stop: bash scripts/start_sort.sh stop"
    else
      echo "Sort did not start. Last lines of the log:"; tail -5 "$LOG"; exit 1
    fi
    ;;
  *)
    echo "Use: bash scripts/start_sort.sh [all|night|failed|status|stop]"; exit 2
    ;;
esac
