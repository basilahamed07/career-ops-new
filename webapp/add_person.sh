#!/usr/bin/env bash
# Prefer the People page in the website; this script copies the whole folder (large).
# Usage: webapp/add_person.sh <name> <resume.md>
# Makes ~/job-finder-<name> from this kit (no personal data), builds the profile from the resume, adds the login.
set -euo pipefail
NAME="${1:-}"; RESUME="${2:-}"
[[ "$NAME" =~ ^[a-z][a-z0-9_-]{1,20}$ ]] || { echo "Name must be lowercase letters/digits/-/_ (2-21 chars, start with a letter)."; exit 1; }
[ -f "$RESUME" ] || { echo "Resume file not found: $RESUME"; exit 1; }
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NEW="$HOME/job-finder-$NAME"
[ ! -e "$NEW" ] || { echo "$NEW already exists. Pick another name or remove it first."; exit 1; }

cp -a "$SRC" "$NEW"
cd "$NEW"
rm -rf data/runs/* data/shortlist data/applications data/cv.json data/resume.md data/last-run.jsonl \
       data/.resume.sha256 data/tracker-history.jsonl data/dashboard.html data/followups.ics data/cache \
       data/shared-runs data/apify-key-state.json data/.run.lock data/.run_all.lock \
       data/google reports/profile-builder.md logs/* site webapp/users.json webapp/secret.key .env
find reports/daily -mindepth 1 ! -name .gitkeep -delete 2>/dev/null || true
find output -mindepth 1 ! -name README.md -delete 2>/dev/null || true
mkdir -p data/runs reports/daily logs output
# tracker: keep only the header lines (everything before the first dated row)
python3 - <<'PY'
import re
p = "data/tracker.md"
try:
    lines = open(p, encoding="utf-8").read().splitlines()
    out = []
    for l in lines:
        if l.startswith("| 20"):
            break
        out.append(l)
    open(p, "w", encoding="utf-8").write("\n".join(out) + "\n")
except FileNotFoundError:
    pass
PY
# reset personal templates and blank personal fields in the profile (prints nothing)
python3 - <<'PY'
import re
def head(p, stop):
    try:
        t = open(p, encoding="utf-8").read()
    except FileNotFoundError:
        return
    i = t.find(stop)
    open(p, "w", encoding="utf-8").write((t[:i] if i >= 0 else t).rstrip() + "\n")
head("data/story-bank.md", "<!-- Format:")
head("data/blacklist.md", "<!-- Example:")
p = "config/profile.yml"
try:
    L = open(p, encoding="utf-8").read().split("\n")
except FileNotFoundError:
    L = []
sec = None
for n, l in enumerate(L):
    m = re.match(r"^([A-Za-z_]+):", l)
    if m:
        sec = m.group(1)
    if sec == "candidate" and re.match(r"^\s+name:", l):
        L[n] = re.sub(r'(name:\s*).*', r'\1""', l)
    elif sec == "delivery" and re.match(r"^\s+email:", l):
        L[n] = re.sub(r'(email:\s*).*', r'\1""', l)
    elif sec == "salary_floor" and re.match(r"^\s+[a-z_]+:", l):
        L[n] = re.sub(r'(:\s*)"[^"]*"', r'\1""', l)
if L:
    open(p, "w", encoding="utf-8").write("\n".join(L))
PY
# .env: copy from this kit minus SITE_DIR / JOB_COUNTRIES, then point SITE_DIR at the new site (content never printed)
if [ -f "$SRC/.env" ]; then
  grep -vE '^(SITE_DIR|JOB_COUNTRIES)=' "$SRC/.env" > "$NEW/.env" || true
fi
echo "SITE_DIR=$NEW/site" >> "$NEW/.env"
chmod 600 "$NEW/.env"
mkdir -p "$NEW/site"
cp "$RESUME" "$NEW/data/resume.md"

echo "Reading the resume and filling in the settings (this can take a few minutes)..."
if ! (cd "$NEW" && python3 "$SRC/scripts/ai_runner.py" run --task profile --prompt-file deploy/profile-prompt.txt --max-turns 30 --timeout 900); then
  echo "The profile builder did not finish, so NO login was created for $NAME."
  echo "Fix the problem, then delete $NEW and run this script again."
  exit 1
fi

python3 "$SRC/webapp/users.py" add "$NAME" --kit "$NEW" --site "$NEW/site" --role user

cat <<MSG

Done. $NAME now has their own folder: $NEW
Next steps:
  1. Open $NEW/config/profile.yml and check the name, target roles and country look right.
  2. Run the daily flow once for them:  bash $NEW/scripts/run_daily.sh
  3. They can sign in with the name "$NAME" and the password you just set.
MSG
