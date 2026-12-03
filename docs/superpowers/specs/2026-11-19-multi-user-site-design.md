# Design — two-person login website, profile builder, top-30 scoring, "Make my CV" button

Date: 2026-11-19 · Status: approved by the user ("approved"; settings.json edit approved separately)

## Why
The user (the owner) and one more person want to share the Job Finder server. Each must log in with their own
name + password and see **only their own** best jobs. The site should look professional. From any job the
user wants to click once, wait, and see a tailored resume PDF (with download). A new "info-gatherer" agent
reads a person's resume and fills their settings so adding a person is easy.

## Goals
- Login page (name + password), sessions, logout. Each person sees only their own area. the owner is `admin`
  and may switch to view the other person's area; normal users cannot.
- Professional look: job cards, score badge, colour by bucket (Apply green / Maybe amber / Suspicious red),
  phone-friendly, light + dark.
- Website shows only the best jobs (Apply + Maybe, max 10). No "all jobs" table.
- Scoring: free Python pre-score of every collected job → Claude deep-scores the top 30 only.
- Profile builder (info-gatherer) mode: reads `data/resume.md`, updates `config/profile.yml`.
  Runs when a person is added, and automatically in the daily run when the resume changed.
- "Make my CV" on each job card → page waits (spinner) → PDF shown inline + Download button.

## Non-goals / anti-goals
- Never apply or send anything (AGENTS.md). Never invent resume facts (tailoring uses `data/cv.json` only).
- Don't change `AGENTS.md`. Don't read `.env` (scripts may pass it through to subprocesses).
- No big all-jobs table. No public sign-up page. No external services.

## Approach (picked: B)
- A. One kit, per-person folders inside — rejected: ~10 scripts to refactor, high break risk.
- **B. One kit copy per person + one shared login web app (picked).** `~/job-finder` = the owner,
  `~/job-finder-<name>` = other person. Each kit runs its own daily flow and builds its own static site.
  The web app maps the logged-in user → their kit's site folder.

## Parts and interfaces

### 1. Web app — `webapp/` (Flask, already installed; Python 3.10)
- `webapp/app.py`: binds `127.0.0.1:8090`. nginx terminates HTTPS and proxies to it.
- Users file `webapp/users.json` (chmod 600, not in the site):
  `{"users": {"alice": {"password_hash": "...", "role": "admin", "kit_dir": "/home/ubuntu/job-finder", "site_dir": "/var/www/jobs"}}}`
  Hashes via `werkzeug.security.generate_password_hash`. Secret key in `webapp/secret.key` (auto-created, 600).
- `webapp/users.py add|passwd|remove|list <name> [--kit DIR] [--site DIR] [--role admin|user]` — password read
  with `getpass` (never on the command line, never printed).
- Routes:
  - `GET/POST /login` (own styled page), `GET /logout`.
  - `GET /` and `GET /<path>` → file from the current user's `site_dir` (safe join, 404 outside it). Not logged in → redirect `/login`.
  - Admin only: `GET /as/<name>/` … view another person's site; a small "Viewing: <name>" switcher in the header.
  - `GET /cv?url=<job url>` → waiting page; JS `POST /api/cv {url}` → `{"id": ...}`; polls `GET /api/cv/<id>` →
    `{"state": "running|done|failed", "message": ...}`; when done shows `<iframe src="/cv/<id>/view">` + Download button
    (`/cv/<id>/download`, attachment). Served PDF must be inside the user's `kit_dir/output/`.
  - CV job runner: background thread runs in the user's `kit_dir`:
    `claude -p "<prompt>" --max-turns 40` with env from the kit's `.env` passed through (app parses KEY=VALUE lines; never logs them),
    timeout 12 min, one running job per user. Prompt: follow `modes/tailor-cv.md` for the job URL; the job text is in
    `data/runs/*.json` (match on `url`); if `data/cv.json` is missing build it from `data/resume.md` without asking;
    run `python3 scripts/make_pdf.py ...`; last line `PDF: output/<file>.pdf`. App takes that path, or else the newest
    `output/*cv*.pdf` created after the job started.
- Security: session cookie `Secure`, `HttpOnly`, `SameSite=Strict`; POSTs check `Origin`/`Referer` host; login
  lockout 5 failures / 10 min per IP+name; generic "wrong name or password" message.
- `deploy/kit-web.service` (systemd, user ubuntu, `ExecStart=/usr/bin/python3 /home/ubuntu/job-finder/webapp/app.py`, PATH incl. `/usr/local/bin` for `claude`).
- `deploy/nginx-jobs-app.conf`: same TLS + headers as today (`/etc/ssl/certs/jobs.crt`, `/etc/ssl/private/jobs.key`,
  server_name <your-server-ip>), **no auth_basic**, `location / { proxy_pass http://127.0.0.1:8090; ... }`,
  `limit_req zone=jobs_login` on `/login`, `proxy_read_timeout 60s`.
- `scripts/run_all.sh`: for each distinct `kit_dir` in `webapp/users.json` run `bash <kit>/scripts/run_daily.sh`
  (falls back to this kit only if no users file).
- `webapp/add_person.sh <name> <resume.md>`: copy kit to `~/job-finder-<name>` without personal data (runs, tracker rows,
  reports, logs, site, output, resume, cv.json, .env); make its `.env` from this kit's `.env` minus `SITE_DIR`/`JOB_COUNTRIES`
  plus `SITE_DIR=<newkit>/site` (done by the script, content never printed); copy the resume; run the profile builder there;
  then `python3 webapp/users.py add <name> --kit <newkit> --site <newkit>/site --role user`.

### 2. Site redesign — `scripts/build_site.py`
- New CSS design system (tokens, light/dark, cards, badges), header with title, tabs, last-run time, Logout (`/logout`).
- Today page: if `reports/daily/<date>-<country>.json` exists (see schema) render **cards**; else fall back to the markdown report.
  Each card: score badge, title, company, location, visa line, match/gap, flags, `Apply` (external link, the job URL as-is)
  and `Make my CV` (`/cv?url=<urlencoded job url>`).
- Status, History, Tracker, Companies restyled with the same shell. All job text HTML-escaped; only `http(s)` links.

### 3. Scoring + profile builder
- `scripts/prescore.py --country X [--top 30]`: reads today's `data/runs/<today>-*<country>*.json`; applies the cheap
  deterministic gates (G1 seen via tracker, G3 country, G4 years from `years_text`/description vs MY_YEARS from resume,
  G5 role, G6 blacklist/dealbreaker words, G8 link); scores the rest by keyword overlap with the resume skills + title match;
  writes `data/shortlist/<today>-<country>.json` = `{"meta": {found, dropped: {reason: n}, kept, top}, "jobs": [... top N with prescore ...]}`.
- `run_daily.sh`: new step `prescore:<country>` after collection; new step `profile` before collection when
  `sha256(data/resume.md)` ≠ `data/.resume.sha256` (runs `claude -p` with the profile-builder prompt, then saves the hash).
- `modes/unattended.md`: Claude deep-scores only the jobs in `data/shortlist/<today>-<country>.json`; besides the `.md`
  report it saves `reports/daily/<today>-<country>.json`:
  `{"date","country","found","shown","cost_usd","jobs":[{"rank","bucket":"apply|maybe","score","title","company","location","job_type","salary","visa","match","gaps","flags","url","source"}],"suspicious":[{"company","reason"}],"problems":[str]}`
- `modes/profile-builder.md`: read resume → update in `config/profile.yml` only: `candidate.name`, `target_roles` (≤4, from the
  resume's real titles/focus), `title_keywords`, `default_country` (target country stated in the resume, else current country),
  `work_authorization.authorized_in`. Leave `salary_floor` and everything else untouched. Never invent. Write a short summary
  to `reports/profile-builder.md`.

## Settings already changed (approved)
`.claude/settings.json` allow: `Edit(reports/daily/**)`, `Edit(reports/*.md)`, `Edit(config/profile.yml)`, `Edit(data/cv.json)`,
`Edit(data/applications/**)`, `Edit(output/**)` (the old `Write(...)` rules did not match). Denies unchanged.

## User actions at the end (sudo, user runs them)
Install `kit-web.service`, swap nginx site to `nginx-jobs-app.conf`, point `kit-daily.service` at `run_all.sh`, create logins with `webapp/users.py`.

## Left to the builder
Exact CSS, waiting-page wording, test structure (existing tests are in `tests/`), pre-score weights.
