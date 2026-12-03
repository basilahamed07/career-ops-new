#!/usr/bin/env bash
# install_timers.sh — install or update the job finder's systemd timers. YOU run it, with sudo:
#
#     sudo bash scripts/install_timers.sh
#
# It installs (times come from deploy/*.timer; set them with: python3 scripts/setup.py set-time HH:MM --tz Area/City):
#   kit-daily.timer + kit-daily.service   the daily run (default every day 07:00 Asia/Kolkata)
#   kit-sort.timer  + kit-sort.service    the nightly company sort (default 02:00 Asia/Kolkata)
# Safe to run again after you edit a file in deploy/ (it overwrites the installed copies).
#
#   --dry-run    only print what would be written (no sudo needed, nothing changed)
#   --user NAME  the Linux user the jobs run as (default: the user who ran sudo)
set -euo pipefail
KIT="$(cd "$(dirname "$0")/.." && pwd)"
UNITS="kit-daily.service kit-daily.timer kit-sort.service kit-sort.timer kit-gmail.service kit-gmail.timer kit-notify@.service"
DRY=""; RUN_USER="${SUDO_USER:-$(id -un)}"
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --user) RUN_USER="${2:?--user needs a name}"; shift ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

if [ "$RUN_USER" = "root" ] && [ -z "$DRY" ]; then
  echo "Run it with sudo from your normal user (sudo bash scripts/install_timers.sh), or add --user NAME." >&2
  exit 1
fi
RUN_HOME="$(getent passwd "$RUN_USER" | cut -d: -f6 || true)"
RUN_HOME="${RUN_HOME:-/home/$RUN_USER}"

render() { sed -e "s|__USER__|$RUN_USER|g" -e "s|__KIT__|$KIT|g" -e "s|__HOME__|$RUN_HOME|g" "$KIT/deploy/$1"; }

if [ -n "$DRY" ]; then
  for f in $UNITS; do echo "### /etc/systemd/system/$f"; render "$f"; echo; done
  echo "### then: systemctl daemon-reload && systemctl enable --now kit-daily.timer kit-sort.timer kit-gmail.timer"
  exit 0
fi

if [ "$(id -u)" -ne 0 ]; then
  echo "This needs root. Run:  sudo bash $KIT/scripts/install_timers.sh" >&2
  exit 1
fi

for f in $UNITS; do
  render "$f" > "/etc/systemd/system/$f"
  chmod 644 "/etc/systemd/system/$f"
  echo "installed /etc/systemd/system/$f"
done
systemctl daemon-reload
systemctl enable --now kit-daily.timer kit-sort.timer kit-gmail.timer
systemctl list-timers kit-daily.timer kit-sort.timer kit-gmail.timer --no-pager || true
echo "Done. Daily run: $(grep -m1 ^OnCalendar= "$KIT/deploy/kit-daily.timer" | cut -d= -f2-) · company sort: $(grep -m1 ^OnCalendar= "$KIT/deploy/kit-sort.timer" | cut -d= -f2-)"
echo "Check everything: python3 $KIT/scripts/setup.py check"
echo "Logs: journalctl -u kit-daily -n 50   ·   journalctl -u kit-sort -n 50"
