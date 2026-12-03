# Multi-user Job Finder Website Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Login web app with per-person areas, redesigned site with job cards + "Make my CV", Python pre-score → Claude top-30 scoring, and a profile-builder agent mode.

**Architecture:** One kit copy per person (`~/job-finder`, `~/job-finder-<name>`). Each kit builds its own static site; a Flask app on 127.0.0.1:8090 (behind nginx HTTPS) logs people in and serves only their kit's site, and runs `claude -p` to tailor CVs. Three independent tracks with disjoint files run in parallel.

**Tech Stack:** Python 3.10 stdlib + Flask/werkzeug (installed), bash, systemd, nginx, `claude -p`. Tests: `unittest` (no pytest installed) — run `python3 -m unittest tests.<module> -v` from the kit root.

**Spec:** `docs/superpowers/specs/2026-11-19-multi-user-site-design.md` — read it first; it holds the JSON schemas and route list.

## Global Constraints
- Kit root: `/home/ubuntu/job-finder`. Not a git repo — no commit steps.
- Never read, print or log `.env` contents or tokens. Scripts may parse `.env` to pass values to a subprocess env only.
- Do not modify `AGENTS.md` or `.claude/settings.json`.
- Never apply/send anything; tailoring may use only facts from `data/cv.json` / `data/resume.md`.
- All job text rendered to HTML must be escaped; only `http://`/`https://` hrefs for job links.
- No new pip dependencies. No external network calls in tests.
- Do not run `scripts/run_daily.sh`, `run_apify.py`, or any `claude` command during the build (costs money); mock them in tests.
- Shared JSON schema `reports/daily/<date>-<country>.json`: `{"date","country","found","shown","cost_usd","jobs":[{"rank","bucket":"apply|maybe","score","title","company","location","job_type","salary","visa","match","gaps","flags","url","source"}],"suspicious":[{"company","reason"}],"problems":[str]}`
- "Make my CV" link format (Track 2 emits, Track 1 serves): `/cv?url=<urllib.parse.quote(job_url, safe='')>`. Logout link: `/logout`.

## Review Focus
- Logged-in normal user requests another user's file (`/as/other/`, `../` path, absolute path) → 403/404, never the file.
- Job URL with quotes/`<script>`/`javascript:` in the shortlist JSON → escaped text, no live link, no script.
- CV request for a URL not found in `data/runs/*.json` → job ends `failed` with plain message, no crash; second click while running → returns the running job id, no second `claude` process.
- Report JSON missing or malformed → Today page falls back to the markdown report (no crash).
- Resume unchanged → daily run does NOT call the profile builder (no Claude cost).

---

### Task 1 (Track 1): Web app, user management, deploy files

**Files:**
- Create: `webapp/__init__.py` (empty), `webapp/app.py`, `webapp/users.py`, `webapp/cvjobs.py`, `webapp/templates_html.py` (login + CV waiting page HTML strings, styled to match Track 2's look: dark navy header `#0f172a`, accent `#2563eb`, system-ui font, light/dark), `webapp/add_person.sh`, `scripts/run_all.sh`, `deploy/kit-web.service`, `deploy/nginx-jobs-app.conf`
- Test: `tests/test_webapp.py`

**Interfaces:**
- Produces (users.py): `load_users(path=USERS_PATH) -> dict`, `save_users(data, path=USERS_PATH) -> None` (writes atomically, chmod 600), `add_user(name, password, kit_dir, site_dir, role="user", path=...)`, `set_password(name, password, path=...)`, `remove_user(name, path=...)`, `check_login(name, password, path=...) -> dict|None`. CLI: `python3 webapp/users.py add|passwd|remove|list <name> [--kit DIR] [--site DIR] [--role admin|user]`, password via `getpass` twice. `USERS_PATH` = `webapp/users.json`; env `JOBFINDER_USERS` overrides (tests).
- Produces (cvjobs.py): `class CVJobs: start(user:str, kit_dir:str, url:str) -> str` (job id; returns existing id if that user has one running), `status(job_id) -> {"state":"running|done|failed","message":str,"pdf":str|None,"user":str}`; constructor takes `runner=None` (callable `(kit_dir, prompt, env) -> (returncode, stdout)`; default runs `["claude","-p",prompt,"--max-turns","40"]`, cwd=kit_dir, timeout 720s). Before running: if `url` not in any `kit_dir/data/runs/*.json` job `url` → `failed`, "This job is no longer in your saved job data." PDF path = from stdout last line `PDF: <rel path>` else newest `output/*cv*.pdf` with mtime ≥ start; must resolve inside `kit_dir/output/`. `read_env(kit_dir) -> dict` parses `KEY=VALUE` lines of `kit_dir/.env` (strip quotes, skip comments) — never logged.
- Produces (app.py): `create_app(users_path=None, cvjobs=None) -> Flask`; `if __name__ == "__main__": app.run("127.0.0.1", 8090)`. Routes exactly as the spec. Secret key from `webapp/secret.key` (create 32 random bytes, chmod 600 if missing; env `JOBFINDER_SECRET` overrides in tests). Cookie `Secure`, `HttpOnly`, `SameSite=Strict`; set `SESSION_COOKIE_SECURE` False only when `app.testing`. Lockout: 5 failures per (ip,name) in 10 min → "Too many tries. Wait 10 minutes." Errors generic: "Wrong name or password."
- Consumes: Track 2 builds `index.html` etc. into each `site_dir` (just static files).

- [ ] **Step 1: Write failing tests** in `tests/test_webapp.py` (unittest, temp dirs, fake runner):
  - `test_add_and_check_login` — `check_login("alice","alice007")` returns dict with role; wrong password → None; users.json mode `0o600`; file contains no plain password.
  - `test_redirects_to_login_when_logged_out` — `GET /` → 302 to `/login`.
  - `test_user_sees_only_own_site` — two users, two site dirs with different `index.html`; login as `her` → `/` shows her text; `/as/alice/` → 403; `/../alice/index.html` and `/%2e%2e/` → 404.
  - `test_admin_can_view_other` — admin `/as/her/` → her index.
  - `test_lockout_after_5_failures`.
  - `test_logout_clears_session`.
  - `test_cv_flow_done` — fake runner writes `output/alice-acme-singapore-cv.pdf` and prints `PDF: output/alice-acme-singapore-cv.pdf`; runs file has the URL; `POST /api/cv` (with `Origin` header matching host) → id; poll until `done`; `/cv/<id>/view` → `application/pdf` inline; `/cv/<id>/download` → `attachment`.
  - `test_cv_unknown_url_fails_cleanly`, `test_cv_second_click_reuses_running_job`, `test_cv_other_user_cannot_read_job` (her session → `/cv/<alice id>/view` → 404), `test_post_without_origin_rejected` (403).
  - `test_pdf_outside_output_rejected` — runner prints `PDF: ../../etc/passwd` → `failed`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_webapp -v` → FAIL (module missing).
- [ ] **Step 3: Implement** `webapp/users.py`, `webapp/cvjobs.py` (thread per job, `threading.Lock`), `webapp/templates_html.py`, `webapp/app.py`. File serving: `werkzeug.utils.safe_join(site_dir, path)` + `send_file`; `/` and dirs → `index.html`. CV prompt text:
  ```
  Follow modes/tailor-cv.md for ONE job, unattended: nobody can answer, never ask. Job URL: {url}
  The job text is in data/runs/*.json (match the "url" field). If data/cv.json is missing, build it from
  data/resume.md (facts copied exactly) without asking for confirmation. Use the job's country style.
  Run python3 scripts/make_pdf.py to make the PDF. Do not apply or send anything.
  Last line of your output, exactly: PDF: <path of the CV pdf relative to the kit folder>
  ```
- [ ] **Step 4: Run** `python3 -m unittest tests.test_webapp -v` → all PASS; also `python3 -m unittest discover tests` → no regressions.
- [ ] **Step 5: Deploy files.** `deploy/kit-web.service` (User=ubuntu, WorkingDirectory=/home/ubuntu/job-finder, `Environment=PATH=/usr/local/bin:/usr/bin:/bin`, `Environment=HOME=/home/ubuntu`, ExecStart `/usr/bin/python3 /home/ubuntu/job-finder/webapp/app.py`, Restart=on-failure). `deploy/nginx-jobs-app.conf` = copy of `deploy/nginx-jobs.conf` with real values (server_name <your-server-ip>, certs `/etc/ssl/certs/jobs.crt` `/etc/ssl/private/jobs.key`), no `auth_basic`, `location / { proxy_pass http://127.0.0.1:8090; proxy_set_header Host $host; proxy_set_header X-Forwarded-For $remote_addr; proxy_set_header X-Forwarded-Proto https; proxy_read_timeout 60s; }`, `location = /login { limit_req zone=jobs_login burst=10 nodelay; proxy_pass ...same headers }`; keep the security headers but CSP add `frame-src 'self'; object-src 'none'`. Flask app uses `werkzeug.middleware.proxy_fix.ProxyFix(x_for=1, x_proto=1)`.
  `scripts/run_all.sh`: reads distinct `kit_dir` values from `webapp/users.json` with python3 one-liner, runs `bash "$kit/scripts/run_daily.sh"` for each (continue on failure, exit 1 if any failed); no users file → this kit only.
  `webapp/add_person.sh <name> <resume.md>`: validate name `^[a-z][a-z0-9_-]{1,20}$`; refuse if `~/job-finder-<name>` exists; `cp -a` kit then delete in the copy: `data/runs/*`, `data/shortlist`, `data/applications`, `data/cv.json`, `data/resume.md`, `data/last-run.jsonl`, `data/.resume.sha256`, `data/tracker-history.jsonl`, `reports/daily/*` (keep `.gitkeep`), `reports/profile-builder.md`, `logs/*`, `site`, `output/*` (keep README.md), `webapp/users.json`, `webapp/secret.key`, `.env`; reset `data/tracker.md` to its header lines (lines before the first `| 20` row); build `.env` with `grep -vE '^(SITE_DIR|JOB_COUNTRIES)=' .env > new/.env; echo "SITE_DIR=$NEW/site" >> new/.env; chmod 600`; copy resume; run `(cd $NEW && claude -p "$(cat deploy/profile-prompt.txt)" --max-turns 30)`; then `python3 webapp/users.py add <name> --kit $NEW --site $NEW/site --role user`. Print next steps in plain words. (`deploy/profile-prompt.txt` is created by Task 3.)
- [ ] **Step 6: Verify** `bash -n scripts/run_all.sh webapp/add_person.sh` → no output; `python3 -c "import webapp.app as a; a.create_app()"` with `JOBFINDER_USERS` pointing at a temp file → no error.

---

### Task 2 (Track 2): Site redesign + job cards

**Files:**
- Modify: `scripts/build_site.py` (CSS, `page()`, `build_today()`, status/history styling; keep `md_to_html`/`_inline` behaviour and their existing tests passing)
- Test: `tests/test_site.py` (add tests)

**Interfaces:**
- Consumes: report JSON schema (Global Constraints); `reports/daily/*.md` as before.
- Produces: `latest_report_json() -> dict|None` (newest `reports/daily/*.json` whose basename matches `\d{4}-\d{2}-\d{2}-[a-z-]+\.json`; malformed → None), `job_card(job: dict) -> str`, `cv_link(url: str) -> str` returning `/cv?url=` + `urllib.parse.quote(url, safe='')`. Every page header has nav + "Logout" link to `/logout` + "Last run" time from `data/last-run.jsonl` (last `at`).

- [ ] **Step 1: Write failing tests** in `tests/test_site.py`:
  - `test_job_card_escapes_and_links` — job with `title='<script>x</script>'`, `url='https://a.com/j?x=1&y=2'` → no `<script>`, contains `href="https://a.com/j?x=1&amp;y=2"` and `href="/cv?url=https%3A%2F%2Fa.com%2Fj%3Fx%3D1%26y%3D2"`.
  - `test_job_card_rejects_js_url` — `url='javascript:alert(1)'` → no `href="javascript`, no Apply/CV buttons.
  - `test_bucket_class` — `bucket:"apply"` → class `card apply`; `"maybe"` → `card maybe`; score shown as `4.5`.
  - `test_today_uses_json_then_falls_back` — temp `reports/daily` (monkeypatch `C.path` root via `C.ROOT`) with valid JSON → cards; malformed JSON + md → markdown rendered, no exception.
  - `test_page_has_logout_and_viewport` — `page()` output contains `/logout`, `name="viewport"`, `prefers-color-scheme: dark`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_site -v` → new tests FAIL.
- [ ] **Step 3: Implement.** Design: CSS tokens on `:root` (bg, surface, text, muted, border, accent `#2563eb`, apply `#16a34a`, maybe `#d97706`, bad `#dc2626`) redefined in `@media (prefers-color-scheme: dark)`; sticky header (brand "Job Finder", tabs, last run, Logout); max-width 1040px; cards in a responsive grid (`repeat(auto-fill,minmax(300px,1fr))`, single column < 640px, 16px gutters); card: big score badge, title, company · location · type, rows for 💰 salary, 🛂 visa, 🎯 match / gap, 🚩 flags, buttons "Apply ↗" (target _blank, rel noopener noreferrer) and "Make my CV". Today page header strip: country, date, `found → shown`, cost. Sections "Apply" then "Maybe", then compact lists for Suspicious and Problems. Tables restyled (rounded, zebra, horizontal scroll wrapper on mobile). No external fonts/scripts.
- [ ] **Step 4: Run** `python3 -m unittest tests.test_site -v` and `python3 -m unittest discover tests` → PASS.
- [ ] **Step 5: Verify** `python3 scripts/build_site.py --out /tmp/claude-1000/-home-ubuntu-job-finder/e8784bfc-5ef2-4c88-b9af-110f93121bc7/scratchpad/site-preview` → "Built 5 pages…"; do NOT write to `/var/www/jobs`.

---

### Task 3 (Track 3): Pre-score, profile builder, daily flow

**Files:**
- Create: `scripts/prescore.py`, `modes/profile-builder.md`, `deploy/profile-prompt.txt`
- Modify: `scripts/run_daily.sh`, `modes/unattended.md`, `templates/daily-report.md` (add the JSON file section)
- Test: `tests/test_prescore.py`, `tests/test_run_daily.py`

**Interfaces:**
- Consumes: `common.py` helpers (`C.title_matches`, `C.location_matches`, `C.tracker_urls`, `C.profile_list`, `C.country_cfg`, `C.path`).
- Produces: `prescore.py`: `my_years(resume_text: str) -> float` (from "N+ years" phrases, else from experience date ranges; never hardcoded), `min_years(job: dict) -> float|None` (from `years_text` then description: "at least N", "N+ years", "N-M years" → N), `gate(job, ctx) -> str|None` (reason key: `seen|country|years|role|dealbreaker|link`), `score(job, skills:set, roles:list) -> float` (0–100), `resume_skills(resume_text) -> set` (lower-cased terms from the "TECHNICAL SKILLS" lines and tool names, split on `,:;/|`), `main()` CLI `--country X --top 30 [--date YYYY-MM-DD]` writing `data/shortlist/<date>-<country>.json` = `{"meta":{"country","date","found","dropped":{reason:n},"kept","top"},"jobs":[job + {"prescore": float}]}`, dedup by normalised URL and by (company,title). Prints one summary line.
- Produces: `deploy/profile-prompt.txt` (one-paragraph prompt: "Follow modes/profile-builder.md. Nobody can answer questions. Last line: DONE profile").

- [ ] **Step 1: Write failing tests** `tests/test_prescore.py`:
  - `test_my_years_from_resume` — `"AI Engineer with 2+ years of production experience"` → 2.0.
  - `test_min_years_variants` — `"at least 3 years"`→3, `"2-5 years"`→2, `"5+ yrs"`→5, none → None.
  - `test_gate_reasons` — no url → `link`; title "Accountant" → `role`; min years 5 vs my 2 → `years`; "unpaid internship" → `dealbreaker`; location "London" for singapore → `country`; good job → None.
  - `test_score_orders_by_skill_overlap` — job mentioning LangGraph, RAG, Python outranks job mentioning only Excel.
  - `test_main_writes_top_n` — temp root with two run files (5 jobs, one duplicate URL) → shortlist file with `found=5`, dedup applied, `len(jobs) <= top`, sorted by prescore desc.
  `tests/test_run_daily.py`:
  - `test_run_daily_has_prescore_and_profile_steps` — script text contains `step "prescore:$c"` and the resume-hash check calling `deploy/profile-prompt.txt`; `bash -n` passes.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_prescore tests.test_run_daily -v` → FAIL.
- [ ] **Step 3: Implement `scripts/prescore.py`.** Use existing `common.py` helpers for role/location/tracker; years and dealbreaker words from profile `dealbreakers` + fixed list `["unpaid","internship","intern ","pay to apply","registration fee"]`; blacklist companies from `data/blacklist.md` lines starting `- `. Score = 60·(matched skills / max(8, min(len(skills),20))) capped 60 + 25 if title matches a target role (else 10 if a title keyword) + 10 if sponsorship/visa/relocation words in description + 5 if salary_text present; round 1.
- [ ] **Step 4: Modify `scripts/run_daily.sh`.** Before the collect loop: if `claude` exists and `SKIP_CLAUDE` empty and `data/resume.md` exists and `sha256sum data/resume.md` ≠ contents of `data/.resume.sha256` → `step "profile" timeout 15m claude -p "$(cat deploy/profile-prompt.txt)" --max-turns 30 ${CLAUDE_FLAGS:-}`, and on success write the hash. Inside the collect loop after apify: `step "prescore:$c" "$PY" scripts/prescore.py --country "$c" --top 30`.
- [ ] **Step 5: Modify `modes/unattended.md`** step 2–4: read `data/shortlist/<today>-<country>.json` (the top 30 by free pre-score) and deep-score only those (still run full gates G1–G8 + visa screen on them); if missing, fall back to today's run files. Step 4 adds: also save `reports/daily/<today>-<country>.json` with the exact schema from the spec (only shown jobs; `url` copied exactly from source data). Add the JSON block to `templates/daily-report.md`. Keep "DONE <country> shown=<n>".
- [ ] **Step 6: Write `modes/profile-builder.md`** per spec §3 (read order: AGENTS.md, `data/resume.md`, `config/profile.yml`; edit only `candidate.name`, `target_roles` ≤4, `title_keywords`, `default_country`, `work_authorization.authorized_in`; keep YAML comments and all other keys; never invent; summary to `reports/profile-builder.md`; last line `DONE profile`) and `deploy/profile-prompt.txt`.
- [ ] **Step 7: Run** `python3 -m unittest tests.test_prescore tests.test_run_daily -v` and `python3 -m unittest discover tests` → PASS; `python3 scripts/prescore.py --country singapore --date 2026-11-19` → prints summary and writes `data/shortlist/2026-11-19-singapore.json` with ≤30 jobs.

---

### Task 4 (me, after Tracks 1–3): Integrate + hand-off
- [ ] Save today's report: convert the 2026-11-19 Claude output (already in the run log) into `reports/daily/2026-11-19-singapore.md` + `.json`; delete nothing.
- [ ] `python3 -m unittest discover tests` → all PASS.
- [ ] Build preview site into scratchpad; run app locally on 8090 with a temp users file; curl-free check via Flask test client of login → cards → CV page.
- [ ] Give the user the exact sudo commands (install `kit-web.service`, swap nginx site, point `kit-daily.service` at `run_all.sh`, create logins).
