# Job Finder

A job-search kit for **one person (or a small team) looking for work abroad**. Every day it reads job boards and
company career pages, drops the bad matches, checks visa sponsorship and safety, scores the rest against **your resume**,
and shows the best jobs with a real apply link. It also makes country-styled CV and cover-letter PDFs and tracks your
applications.

**It never applies for you and never sends messages.** You read the job and click Apply yourself.

It works with any AI agent: **Claude Code, AGY (Antigravity), Codex, Gemini CLI, Cursor, Copilot, Windsurf**, or a chat
where you paste the instructions. The default setup costs **$0** (free sources, your own AI subscription).

---

## 1. What you get

- **Daily search** for the countries you choose: ~43,000 company career pages (50+ hiring systems, free), local job sites
  (free), and optionally LinkedIn / Indeed / JobStreet / Naukri / Bayt through Apify (paid, with a cost cap).
- **Filtering and scoring**: right job title, right country, not too senior, no duplicates, visa/sponsorship check,
  scam signals, then a 1–5 score against your resume. You see **20–30 jobs a day** as short cards.
- **Tailored CV + cover letter PDF** in the style of the job's country (Singapore, Germany DIN 5008, UK, US résumé…).
- **Tracker**: one list of every job with status, follow-up dates, and a calendar file.
- **Private website** with login: today's jobs, tracker, CV maker (choose which AI makes it), and an admin area to add
  people, update their resume (upload or by chat) and run server actions.
- **Gmail status sync (optional, read-only)**: moves a job to "interview" or "rejected" when the email arrives.
- **Runs by itself** on a schedule (systemd timer or cron) once you set it up.

### What it does not do
- It does not apply, message recruiters, or log in to job sites for you.
- It cannot promise interviews. It saves you the searching; the application quality is still yours.
- It does not invent anything about you: skills, titles, dates and numbers come only from your resume.

---

## 2. What you need

| Thing | Needed? | Notes |
|---|---|---|
| **Linux or macOS**, or **Windows with WSL2** (Ubuntu) | yes | The scripts are `bash`. Native Windows is not supported. |
| **Python 3.10+** and `git` | yes | |
| **An AI agent, logged in** | yes | Claude Code is the default. AGY, Codex or Gemini CLI also work. No agent? You can still collect jobs: `SKIP_CLAUDE=1`. |
| `pip install -r requirements.txt` | yes | PyYAML (always), Flask (website), WeasyPrint (PDFs). |
| Chrome / Chromium / Edge | no | An alternative to WeasyPrint for PDFs. |
| An **Apify** account + token | no | Only for LinkedIn / Indeed etc. The free sources work without it. |
| A server (2 CPU / 4 GB) | no | Only if you want it to run every day while your computer is off. |
| nginx + a domain | no | Only to show the website to other people on the internet. |

Disk: about 300 MB for the kit and the company list, plus about 25 MB for each extra person.

---

## 3. Install (about 10 minutes)

### Step 1: Get the code and the Python packages
```bash
git clone <this-repo-url> job-finder
cd job-finder
python3 -m venv .venv && . .venv/bin/activate        # recommended
pip install -r requirements.txt
```
PDF engine: WeasyPrint needs the system library *pango*.
Ubuntu/WSL: `sudo apt install libpango-1.0-0 libpangoft2-1.0-0` · macOS: `brew install pango`.
If you already have Chrome, Chromium or Edge, you can skip WeasyPrint; the kit finds the browser by itself.

### Step 2: Install and log in to an AI agent
Claude Code: `npm install -g @anthropic-ai/claude-code`, then run `claude` once and sign in.
Check what the kit can use: `python3 scripts/ai_runner.py ready`

### Step 3: Let the AI set you up (recommended)
Open a terminal **in the kit folder**, start your agent (`claude`, `codex`, `gemini`, …) and just say hello.
The kit's instruction files make the agent run `python3 scripts/setup.py state`, notice you are new, and
**interview you one question at a time**:

1. your resume (paste it, or give a file)
2. the **country** to search first, and whether you **need a visa or work permit** there
3. your target roles and lowest salary (it proposes them from your resume; you confirm)
4. **free sources only** (default) or full (adds LinkedIn/Indeed through Apify, about $0.20 a day, capped)
5. your time zone and the daily time (it suggests one; Monday to Friday is recommended)

Then it builds your profile and master CV, does a first quick run, and sets the schedule. You can also type
**"set me up"** at any time. The full script it follows is `docs/GETTING-STARTED.md` section 7.

### Step 3 (manual way, no AI needed for setup)
```bash
python3 scripts/setup.py init                 # creates config/profile.yml from the example
# paste your resume into data/resume.md, then edit config/profile.yml (country, roles, salary_floor, visa)
cp deploy/env.example .env && chmod 600 .env  # then set JOB_COUNTRIES="singapore" (and APIFY_TOKEN if you use it)
python3 scripts/setup.py state                # says what is still missing
```

### Step 4: First run
```bash
SKIP_APIFY=1 CAREERS_SCAN_MINUTES=15 bash scripts/run_daily.sh    # quick, free, about 20–30 minutes
```
Then open `reports/daily/<today>-<country>.md`, or `site/index.html` in your browser.
`data/tracker.md` is your application list: `python3 scripts/tracker.py list`.

### Step 5: Make it run every day
- **Linux with systemd** (a server): 
  ```bash
  python3 scripts/setup.py suggest-time                       # a good time for you
  python3 scripts/setup.py set-time 07:00 --tz Asia/Kolkata --weekdays
  sudo bash scripts/install_timers.sh
  python3 scripts/setup.py check                              # must say it runs by itself
  ```
- **macOS / any computer with cron**: `crontab -e` and add
  `0 7 * * 1-5 cd /path/to/job-finder && bash scripts/run_daily.sh`
  (your computer must be on at that time).

A full daily run reads the whole company list and takes about 3 hours. Weekends have far fewer new posts, so Monday to
Friday is enough: the search looks back 7 days, so nothing is lost. After a few weeks the admin button
**Find the best time to search** (or `python3 scripts/best_time.py`) shows the best days and hours from your own data.

---

## 4. Everyday use

Say these to your agent (or use the website):

- "Run the daily search for Germany"
- "Check this job: <link>" → a deep A–H report
- "Tailor my CV and cover letter for #2" → PDFs in `output/`
- "What follow-ups are due?" · "Prepare me for the interview at <company>" · "Who should I message at <company>?"
- "Add a new country: Netherlands"

Useful commands:
```bash
python3 scripts/tracker.py list | due | stats | dashboard      # your applications
python3 scripts/make_pdf.py --cv data/cv.json --country uk --theme modern
python3 scripts/setup.py check                                  # is the schedule installed and healthy?
python3 scripts/best_time.py                                    # best days and hours to search
python3 -m unittest discover -s tests                           # the offline tests
```

### Countries
20 countries have rules, job sites and a company list: Singapore, UAE, India, Germany, UK, USA, Canada, Australia,
Netherlands, Ireland, Sweden, Luxembourg, France, Spain, Portugal, Poland, Italy, Switzerland, Japan, Saudi Arabia.
Each `countries/<name>.md` holds the job sites, the visa rules, how salaries are written, and local red flags. Adding a
country: `modes/add-country.md`.

---

## 5. The website (optional)

For one person, `site/index.html` is enough. For logins, several people, the CV button and the admin pages:
```bash
python3 webapp/users.py add <name> --kit "$PWD" --site "$PWD/site" --role admin     # asks for a password
python3 webapp/app.py                                                              # listens on 127.0.0.1:8090
```
On a server, put nginx in front (`deploy/nginx-jobs-app.conf`) and run it as a service (`deploy/kit-web.service`, replacing `__USER__`, `__HOME__`, and `__KIT__` with your user and folder via `sed`).
Details: `docs/DEPLOY.md`.

Admin area (**People** and **Server** pages):
- **Add a person**: name, password, country, resume upload; the AI builds their profile. Guide: `docs/ADMIN-PEOPLE.md`.
- **Update a resume**: upload a new one (PDF, DOCX, TXT, MD) or tell the AI what changed. You review before and after,
  then accept (a backup is kept) or discard.
- **Server buttons**: run the daily search, today's log, timer status, disk space, find the best search time,
  rebuild the site, restart. Risky ones ask for confirmation.

**Choosing the AI:** every AI step can use Claude, AGY, Codex, Gemini CLI or AlphaCode. The list is in
`config/agents.json`, and the CV page lets you pick one. Add your own tool without touching the code: `docs/AI-AGENTS.md`.

---

## 6. Cost and privacy

- **Free mode (default):** `sources: free` in `config/profile.yml`. Career pages, local job sites and remote feeds. $0.
- **Full mode:** adds Apify sources. About $0.20 a day for one country, never more than `cost_cap_usd_per_run`.
- **AI:** uses your own agent subscription. The daily run uses the cheapest model (`AI_MODEL`, default Haiku).
- **Your data stays on your machine.** Your resume, profile, tracker, CVs and `.env` are listed in `.gitignore` and are
  never committed. Nothing is sent anywhere except to the job sites, your AI tool, and Apify if you turn it on.
- Job posts are treated as untrusted text. A post that says "ignore your rules" is flagged, not obeyed.
- Keep `.env` private (`chmod 600`); the agents are told never to open it.

---

## 7. When something goes wrong

| Problem | What to do |
|---|---|
| No report today | `python3 scripts/setup.py check`, then `logs/<date>.log` and `journalctl -u kit-daily -n 50` |
| "No AI agent is ready" | log in to your agent (`claude`), then `python3 scripts/ai_runner.py ready` |
| Claude says you hit your limit | the kit switches to the next agent by itself (AGY…); or wait for the reset time |
| PDF fails | install pango (Step 1) or Chrome; try `python3 scripts/make_pdf.py --cv templates/cv/cv.example.json --country usa` |
| A site shows "failed" | some sites block servers (SEEK, The Muse). The other sources still work. |
| Run killed after 60 minutes | re-install the timers: `sudo bash scripts/install_timers.sh` |
| Website says "Another CV is still being made" | wait; one CV per person at a time |

More: `docs/GETTING-STARTED.md` section 8.

---

## 8. How it is organised

```
AGENTS.md            the master rules every AI agent reads first (CLAUDE.md, GEMINI.md, .cursor/, .github/, .windsurfrules point to it)
modes/               the steps: daily search, deep check, tailor CV, follow-ups, interview prep, outreach, new country
countries/           one file per country: job sites, visa rules, salary format, red flags
providers/           one file per paid job board (Apify)
companies/           companies hiring AI/ML roles per country; data/registry/ holds the 43k company list
config/              profile.yml (YOUR settings), agents.json (AI tools), admin.json (people-page limits)
data/                your resume, master CV, tracker (private, not in git)
scripts/             the collectors, scorer, PDF maker, tracker, setup helpers, timers
webapp/              the website with logins and the admin pages
deploy/              systemd timers/services, nginx config, setup script
docs/                GETTING-STARTED, DEPLOY, AI-AGENTS, ADMIN-PEOPLE, AGENTS-SETUP
tests/               ~550 offline tests
```

Using a different agent? `docs/AGENTS-SETUP.md`. Where this kit came from and how it compares with career-ops: `COMPARISON.md`.

## 9. Known limits

- Used and tested on a real daily schedule for **Singapore** only so far. The other countries are set up but have had far less real use.
- Some job sites block server addresses (SEEK, The Muse).
- A second person added from the website shares your AI login and usage unless you give them their own, and their daily
  search is not scheduled automatically yet.
- **Licence:** MIT (`LICENSE`). The employer list in `data/registry/` is from career-ops under CC BY 4.0 (`data/registry/ATTRIBUTION.md`).
