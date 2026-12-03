#!/usr/bin/env bash
# setup-ubuntu.sh — one-time server setup for Ubuntu 22.04 (tested design: AWS t3.medium).
# Run INSIDE the kit folder on the server, as your normal user (not root):
#     bash deploy/setup-ubuntu.sh
# It asks before every big step. Safe to run twice.
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user (it will use sudo when needed)."; exit 1; }
KIT="$(cd "$(dirname "$0")/.." && pwd)"
USER_NAME="$(id -un)"
SITE_DIR="${SITE_DIR:-/var/www/jobs}"
ask() { read -r -p "$1 [y/N] " a; [[ "$a" =~ ^[Yy]$ ]]; }

echo "Kit: $KIT   User: $USER_NAME   Website folder: $SITE_DIR"

if ask "1/6 Install packages (python3, nginx, apache2-utils, openssl, curl, git, util-linux)?"; then
  sudo apt-get update -y
  sudo apt-get install -y python3 nginx apache2-utils openssl curl git util-linux ca-certificates
fi

if ! command -v node >/dev/null 2>&1 || [ "$(node -v | tr -d v | cut -d. -f1)" -lt 18 ]; then
  if ask "2/6 Install Node.js 20 (needed by Claude Code) from NodeSource?"; then
    curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
    sudo apt-get install -y nodejs
  fi
fi

if ! command -v claude >/dev/null 2>&1; then
  if ask "3/6 Install Claude Code (npm i -g @anthropic-ai/claude-code)?"; then
    sudo npm install -g @anthropic-ai/claude-code
  fi
fi
command -v claude >/dev/null 2>&1 && echo "Claude Code: $(claude --version 2>/dev/null || echo installed)"

if ask "4/6 Create the website folder and HTTPS + password (nginx)?"; then
  sudo mkdir -p "$SITE_DIR" && sudo chown "$USER_NAME":"$USER_NAME" "$SITE_DIR"
  HOST="${SERVER_NAME:-}"
  if [ -z "$HOST" ]; then
    HOST="$(curl -fsS -m 5 https://checkip.amazonaws.com 2>/dev/null | tr -d '[:space:]' || true)"
    read -r -p "Server name or IP for the certificate [$HOST]: " IN; HOST="${IN:-$HOST}"
  fi
  CERT=/etc/ssl/certs/jobs.crt; KEY=/etc/ssl/private/jobs.key
  if [[ "$HOST" =~ ^[0-9.]+$ ]]; then SAN="IP:$HOST"; else SAN="DNS:$HOST"; fi
  if [ ! -f "$CERT" ]; then
    sudo openssl req -x509 -nodes -days 825 -newkey rsa:2048 -keyout "$KEY" -out "$CERT" \
      -subj "/CN=$HOST" -addext "subjectAltName=$SAN"
    echo "Self-signed certificate made. Your browser will warn once — that is expected."
    echo "(For a clean padlock, use a domain + Let's Encrypt: see docs/DEPLOY.md.)"
  fi
  read -r -p "Website username [jobs]: " WU; WU="${WU:-jobs}"
  sudo htpasswd -c /etc/nginx/.jobs.htpasswd "$WU"
  sudo tee /etc/nginx/conf.d/jobs-ratelimit.conf >/dev/null <<'EOC'
limit_req_zone $binary_remote_addr zone=jobs_login:10m rate=10r/m;
EOC
  sed -e "s|__SERVER_NAME__|$HOST|" -e "s|__CERT__|$CERT|" -e "s|__CERT_KEY__|$KEY|" -e "s|__SITE_DIR__|$SITE_DIR|" \
    "$KIT/deploy/nginx-jobs.conf" | sudo tee /etc/nginx/sites-available/jobs >/dev/null
  sudo ln -sf /etc/nginx/sites-available/jobs /etc/nginx/sites-enabled/jobs
  sudo rm -f /etc/nginx/sites-enabled/default
  sudo nginx -t && sudo systemctl enable --now nginx && sudo systemctl reload nginx
fi

if [ ! -f "$KIT/.env" ]; then
  cp "$KIT/deploy/env.example" "$KIT/.env"; chmod 600 "$KIT/.env"
  echo "5/6 Created $KIT/.env — EDIT IT NOW (APIFY_TOKEN, Claude token/key, JOB_COUNTRIES)."
fi

if ask "6/6 Install the timers (daily run every day 07:00, company sort 02:00, Asia/Kolkata — edit deploy/*.timer first to change)?"; then
  sudo bash "$KIT/scripts/install_timers.sh" --user "$USER_NAME"
fi

cat <<MSG

Done. Next:
  1. Edit $KIT/.env, then paste your resume into $KIT/data/resume.md
  2. Test once by hand:   cd $KIT && bash scripts/run_daily.sh
  3. Open https://<your-server-ip>/  (accept the certificate warning once, log in)
  4. Watch the schedule:  systemctl list-timers kit-daily.timer kit-sort.timer   ·   journalctl -u kit-daily -n 50
MSG
