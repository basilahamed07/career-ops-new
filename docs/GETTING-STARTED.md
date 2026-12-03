# Getting started — set up the job finder for yourself

This guide is for a **new user** who just cloned this repo. It explains the ideas, then the setup step by step.
An AI agent (Claude Code, Codex, Gemini…) can follow it for you: just say **"set me up"** (see "Ask the AI to do it").

---

## 1. The idea in one minute

You give it **your resume**. Every day it:

1. **Collects** fresh jobs (last 7 days) for your country:
   - ~43,000 company career pages (free), sorted by country every night
   - local job sites (MyCareersFuture, JobStreet, StepStone, Naukri… free)
   - LinkedIn / Indeed through Apify (paid, optional, with a cost cap)
2. **Filters** them with simple rules: right job title, right country, not too senior, no duplicates.
3. **Scores** them with AI against your resume (all on the cheap **Haiku** model):
   - free keyword pre-score → top 100
   - quick AI pass on the 100 → best 30
   - careful AI check of the 30 → **20–30 jobs shown** (Apply / Maybe / Low match)
4. **Shows** the result: daily report (`reports/daily/`), tracker (`data/tracker.md`), private website.
5. **On request**: deep-check one job, make a country-styled CV + cover letter PDF, interview prep, follow-ups.

It **never applies** for you. You read the job and click Apply yourself.

---

## 2. What you need

| Thing | Why | Required? |
|---|---|---|
| A Linux server (Ubuntu 22.04+, 2 CPU / 4 GB is enough) or your own computer | runs the daily job | yes |
| Python 3.10+ | the scripts | yes |
| `pip install -r requirements.txt` | PyYAML always; Flask for the website; WeasyPrint (or Chrome) for CV PDFs | yes (see README) |
| An AI agent, logged in: Claude Code (`claude`), or AGY / Codex / Gemini CLI | the AI steps | yes (or set `SKIP_CLAUDE=1` for collect-only) |
| An Apify account + token | LinkedIn / Indeed / JobStreet / Naukri / Bayt | no (free sources work without it) |
| nginx | the private website | no |

---

## 3. Setup, step by step

### Step 1 — Get the code
```bash
git clone <your-copy-of-this-repo> job-finder
cd job-finder
```
On a fresh Ubuntu server you can run `bash deploy/setup-ubuntu.sh` (installs Python, nginx, Claude Code). Details: `docs/DEPLOY.md`.

### Step 2 — Put in your resume (the most important step)
- Paste your resume as plain text into **`data/resume.md`**. It is the **only source of truth** about you.
  The AI never adds skills, titles or years that are not in it.
- Then ask the AI: **"build my profile"**. It does two things:
  1. `modes/profile-builder.md` → fills `config/profile.yml`: your name, target roles (max 4 for paid sites),
     title keywords, default country, where you can already work.
  2. `modes/tailor-cv.md` Step 0 → builds `data/cv.json` (your master CV, used for PDFs).
- Later, whenever `data/resume.md` changes, the daily run notices it and rebuilds the profile by itself.

### Step 3 — Check your settings: `config/profile.yml`
This is the **only file you edit regularly**. The main keys:

| Key | What it means | Example |
|---|---|---|
| `default_country` | country to search (any file name in `countries/`) | `singapore` |
| `sources` | `free` ($0) or `full` (+ paid sites via Apify) — see `python3 scripts/setup.py sources` | `full` |
| `target_roles` | job titles to search (first 4 go to paid sites) | `"AI Engineer"` |
| `title_keywords` | a job title must contain one of these | `"LLM"`, `"Agentic"` |
| `search_window_days` | how many days back to look | `7` |
| `salary_floor` | lowest salary you accept, per country | fill it in |
| `work_authorization` | countries you can work in without a visa | `india` |
| `sponsorship.mode` | `normal` / `strict` (only jobs that mention a visa) / `off` | `normal` |
| `dealbreakers` | words that drop a job | `"security clearance"` |
| `min_cards_per_run` / `max_cards_per_run` | jobs shown per day | `20` / `30` |
| `cost_cap_usd_per_run` | most money one run may spend on Apify | `0.25` |

### Step 4 — Secrets and run settings: `.env`
```bash
cp deploy/env.example .env && chmod 600 .env
```
Open `.env` in your editor and fill in:
- `APIFY_TOKEN=...` (optional, for paid job sites)
- `JOB_COUNTRIES="singapore"` (one or more countries, space-separated)
- `SITE_DIR=/var/www/jobs` (where the website goes)

**Never commit `.env`** (it is in `.gitignore`). AI agents in this kit are told never to open it.

### Step 5 — Test once by hand
```bash
SKIP_APIFY=1 CAREERS_SCAN_MINUTES=15 bash scripts/run_daily.sh   # free, quick first test (~20–30 min)
python3 -m unittest discover -s tests       # all tests should pass
```
Look at `reports/daily/<today>-<country>.md`. If it looks right, run once without `SKIP_APIFY`.

### Step 6 — The company list (once, then nightly)
The 43k company list is already in `data/registry/`. To sort it by country the first time (takes a few hours,
runs in the background): `bash scripts/start_sort.sh`. Check progress: `python3 scripts/sort_progress.py`.
After that the nightly timer keeps it fresh.

### Step 7 — Turn on the schedule
```bash
sudo bash scripts/install_timers.sh
```
This installs two timers:

| Timer | When | What | Time limit |
|---|---|---|---|
| `kit-daily` | every day, **default 07:00 India time** (change: §4) | the whole daily flow | 6 hours |
| `kit-sort` | every night, 5 h before the daily run | refresh the company list by country | 90 min |

Check everything: `python3 scripts/setup.py check` (must say "Runs by itself every day: YES") · logs: `journalctl -u kit-daily -n 50`.

---

## 4. Changing the schedule

Easiest way (the helper writes the files for you):
```bash
python3 scripts/setup.py suggest-time                       # a good time: report ready by 08:00 your time
python3 scripts/setup.py set-time 05:00 --tz Asia/Singapore  # every day (add --weekdays for Mon–Fri)
sudo bash scripts/install_timers.sh                         # apply it on the server (needs your password)
python3 scripts/setup.py show-time                          # what is in deploy/ vs what is installed
```
The times live in `deploy/kit-daily.timer` and `deploy/kit-sort.timer` (`OnCalendar=`); the company sort is set
5 hours before the daily run. The time limit is in `deploy/kit-daily.service` (`TimeoutStartSec=6h`).

**Important:** files in `deploy/` do nothing until you run `sudo bash scripts/install_timers.sh`. If you forget,
the server keeps the old schedule (this happened once: an old 60-minute limit killed a 3-hour run).
`python3 scripts/setup.py check` tells you if the installed time differs from `deploy/`.

**Rule for AI agents:** change the time only with `scripts/setup.py set-time`, then ask the user to re-install, run
`setup.py check`, and note the new time in `docs/PROJECT-KNOWLEDGE.md`.

---

## 5. AI model and cost

**Every AI step uses Haiku** (`claude-haiku-5-5`), the cheapest Claude model:

| Step | Model setting | Default |
|---|---|---|
| Profile builder (when the resume changes) | `AI_MODEL` | Haiku |
| Quick pass (100 jobs) | `QUICK_MODEL` (falls back to `AI_MODEL`) | Haiku |
| Careful check (30 jobs) + report | `AI_MODEL` | Haiku |
| Chat work: CV tailoring, job check, interview prep | the `job-helper` agent (`.claude/agents/job-helper.md`, `model: haiku`) | Haiku |

- To use a stronger model for the daily run, put `AI_MODEL=claude-sonnet-5-5` in `.env`.
- For chat work you can also start Claude on Haiku directly: `claude --model claude-haiku-5-5`.
- Apify (paid job sites) is capped by `cost_cap_usd_per_run` in the profile.

---

## 6. Daily use — what to say to the AI

| You want | Say |
|---|---|
| Today's jobs | open the website, or "show today's report" |
| Run now (not waiting for the timer) | "run the daily search for singapore" |
| Deep check one job | "check #3" or "check this job: <link>" |
| CV + cover letter PDF | "tailor my CV for #3" → files in `output/` |
| What to follow up | "what follow-ups are due?" |
| Interview prep | "prepare me for the interview at <company>" |
| Add a country | "add a new country: netherlands" |
| Status | "what's the status?" |

---

## 7. Ask the AI to do it ("set me up")

Open a terminal **in this folder**, type `claude` (Claude Code), then say **"set me up"**. **Goal: after this one chat the user never has to chat again** —
the server runs it every day and new jobs appear on the website each morning. The agent does these steps in order,
one question at a time, in plain words. **Questions to ask (only what is still unknown, one at a time):**
the resume; the **country** to search first (list the files in `countries/`); whether they **need a visa or work permit**
there (this sets sponsorship checking); target roles (confirm what the profile builder found); lowest salary and
dealbreakers; **free sources only (default) or full with Apify**; which AI tool(s) are installed and logged in
(`python3 scripts/ai_runner.py ready`); the time zone and the daily time; Monday to Friday only (weekends have far fewer new
posts; the 7-day window loses nothing). Then:

1. **Resume.** Run `python3 scripts/setup.py init` (creates the private `config/profile.yml` from the example).
   Ask for the resume (paste or file) → save to `data/resume.md`.
2. **Profile.** Run `modes/profile-builder.md` → `config/profile.yml`, then `modes/tailor-cv.md` Step 0 → `data/cv.json`.
   Show what was filled (name, roles, country, where they can work) and ask them to confirm it, plus their
   lowest salary (`salary_floor`) and any dealbreakers.
3. **Sources.** Run `python3 scripts/setup.py sources` and explain the result in simple words: how many company
   career pages, which local job sites, which paid sites and their daily cost. Ask:
   **"Free sources only ($0), or full (free + LinkedIn/Indeed etc., about $X a day, capped)?"**
   Write the answer to `config/profile.yml → sources: free | full`. If full: tell them to add `APIFY_TOKEN` to `.env`.
4. **`.env`.** Tell the user to create it themselves: `cp deploy/env.example .env && chmod 600 .env`, then fill in
   `JOB_COUNTRIES` (and `APIFY_TOKEN` if full). The agent never opens `.env`.
   Recommend a phone alert when a run fails: install the free **ntfy** app, pick a secret topic name, and put
   `NOTIFY_URL=https://ntfy.sh/<secret-topic>` in `.env`.
5. **First run.** Start a quick run in the background so they see results soon:
   `CAREERS_SCAN_MINUTES=15 bash scripts/run_daily.sh` (reads part of the company list, ~20–30 min).
   When it finishes, show: jobs read → after filters → shown, and the top 3.
   Tell them: **"The daily automatic run reads all <N> companies, so it finds more than this test."**
6. **Schedule.** Run `python3 scripts/setup.py suggest-time` and explain: "A full run takes about 3 hours. If it starts
   at <time> your time, your jobs are ready by 08:00 every morning. OK, or another time?"
   Then `python3 scripts/setup.py set-time HH:MM --tz <Area/City>` (add `--weekdays` for Mon–Fri only) and ask the user
   to run **`sudo bash scripts/install_timers.sh`** (needs their password).
7. **Check.** Run `python3 scripts/setup.py check`. It must end with **"Runs by itself every day: YES"**. Fix every ❌.
8. **Hand-off.** Tell them, short:
   - "Done. Every day at <time> it collects, scores and shows 20–30 jobs. You don't need to chat with me again."
   - Where to look: the website, or `reports/daily/`.
   - Only come back to: deep-check a job ("check #2"), make a CV ("tailor my CV for #2"), or change settings.
   - It keeps itself up to date: the company list refreshes every night; if they edit `data/resume.md`, the profile
     rebuilds by itself on the next run.
   - Keep Claude Code logged in on the server (`claude` once) — the daily AI step needs it.
9. Write what was set up in `docs/PROJECT-KNOWLEDGE.md`.

## 8. Problems and fixes

| Problem | Cause | Fix |
|---|---|---|
| Run stops after exactly 60 min | old timer installed | `sudo bash scripts/install_timers.sh` |
| "claude-ready" failed | Claude Code missing or logged out on the server | run `claude` once and `/login`; check `python3 scripts/setup.py check` |
| "report:<country>" failed | the AI step ran but wrote no report | `tail -100 logs/<date>.log` |
| No report today | run failed or still running | `journalctl -u kit-daily -n 50`, `tail logs/<date>.log` |
| "Another run is in progress" | a run is already going | wait; it is safe |
| Few jobs shown | strict filters or a quiet day | widen `title_keywords` / `search_window_days` |
| SEEK / The Muse "failed" | they block server IPs | normal, nothing to do |
| Website asks for a password | it is private (nginx basic auth) | see `docs/DEPLOY.md` |

## Connect Gmail (optional)

The kit can **read** your Gmail and update the status of jobs you have **already applied to**. It is
**read-only**: it never sends, deletes or changes any email. Tokens stay on your server.

**What it updates by itself**
- `applied`, `followed-up` or `interview` rows move to `interview` (clear invitation, "schedule an interview",
  "next round", "technical assessment", "coding challenge"), to `rejected` ("not moving forward", "regret to inform",
  or "unfortunately" together with "your application" / "the position"), or to `offer` ("offer letter", "pleased to offer").
- `new` or `ready` moves to `applied` only on a clear confirmation ("thank you for applying", "application received")
  sent from the company's own domain (or the job link's domain).

**What it never does**
- Touch `new`, `shortlisted`, `evaluated`, `ready` or `skipped` jobs otherwise, move a job down, or move a job off `offer`.
- Act on mail from job boards, alerts or newsletters (LinkedIn, Glassdoor, Indeed, JobStreet, Naukri, Substack...) or
  mass mailings. Short or common company names (Sea, Apple, Grab...) need the sender's domain to match.
- Guess. If an email names one of your companies but is not clear, it is listed under **"Please check by hand"** and
  nothing changes. Emails it cannot match at all are listed as "unmatched".

If you click a status on the site while a scan runs, your click wins: the scan re-reads the tracker just before saving.

One-time setup (choose either method):

**Option A — Quick Connect with Gmail App Password (1 minute, never expires):**
1. Turn on **2-Step Verification** in your Google Account, then open https://myaccount.google.com/apppasswords and create an app password (name it `Job Finder`).
2. Open **Gmail** in the website top bar (`/google`), enter your Gmail address + the 16-character App Password, and click **Verify & Connect Gmail** (saved `0600` per user in `data/google/imap.json`; opened in read-only IMAP mode).

**Option B — Google Cloud OAuth (strict `gmail.readonly`, ~10 minutes):**

1. Go to https://console.cloud.google.com and create a **new project** (any name).
2. Open **APIs & Services > Library**, search **Gmail API**, click **Enable**.
3. Open **OAuth consent screen**: choose **External**, fill the app name and your email, and under **Test users**
   add your own Gmail address. Save.
4. Open **Credentials > Create credentials > OAuth client ID**, application type **Desktop app**, create it,
   then **Download JSON**.
5. **On the website (easiest):** open **Gmail** in the top bar (`/google`), upload or paste the downloaded JSON, click **1. Open Google Sign-In (Read-Only)**, approve, and paste the redirected `127.0.0.1` URL back into the page.
   **Or via terminal:** copy that file to the server as `data/google/client_secret.json`, run `python3 scripts/gmail_status.py auth --client data/google/client_secret.json`, and paste the `127.0.0.1` URL back into the terminal.
6. Test with **Scan Gmail now** on the `/google` page (or `python3 scripts/gmail_status.py scan --dry-run` in terminal).

After this, the daily run scans the last 14 days automatically.

**Testing mode warning:** while the app is in "Testing" mode, Google expires the login after 7 days. Either re-run
step 6 when the daily run shows the `gmail` step failed, or on the OAuth consent screen click **Publish app**
(it stays private to you; clicking through the "unverified app" warning for your own account is fine).

**Disconnect:** delete `data/google/token.json` and remove the app at https://myaccount.google.com/permissions.

## Privacy

Your personal files are **git-ignored**, so they never go into the repo: `data/resume.md`, `data/cv.json`,
`config/profile.yml`, `data/tracker.md`, `data/applications/`, `data/shortlist/`, `reports/daily/`, `output/saved/`,
`docs/PROJECT-KNOWLEDGE.md`, `.env`. A new user starts from `data/resume.example.md` and `config/profile.example.yml`.

**Other AI tools (AGY and more):** choose one on the Make my CV page, or add your own: [AI-AGENTS.md](AI-AGENTS.md).
