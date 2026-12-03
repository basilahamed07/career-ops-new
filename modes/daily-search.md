# Mode: daily-search — find, filter, score, show

Input: a country name (or `default_country` from the profile).
Output: a daily report in the format of `templates/daily-report.md`.

## Step 0 — Load

1. Read the resume. Extract: `MY_YEARS`, top skills (max 15), current title, certifications.
2. Read `config/profile.yml`.
3. Read `countries/<country>.md` and every provider file it lists.
4. Read `data/tracker.md` (if it exists) for the seen-jobs list.
5. Work out today's run window from the country file (weekday window, or Monday window on Mondays). Run every day the timer starts you (weekends too).

## Step 1 — Plan the run and check cost

1. Build the search keywords: profile `target_roles` (max 4) — never the candidate's years.
2. Fill each provider's input template with the keywords, the country's location value and the run window.
3. Apply the cost cap from `_shared.md` §3. Print one line: `Planned cost: $X.XX (cap $Y.YY)`.

## Step 2 — Discover

Run each source. How depends on where you are running:

| Where | How to run a provider |
|-------|----------------------|
| Claude chat / Claude Code with the Apify connector | first time per session: `fetch-actor-details` (inputSchema) to confirm field names → `call-actor` with the filled input → `get-dataset-items` |
| Claude Code / any IDE with a terminal | `python scripts/run_apify.py --country <country> --keywords "<k1>,<k2>"` (needs `APIFY_TOKEN`) → read `data/runs/<date>-<country>.json` |
| A chat with web search but no Apify | use the provider's `web_search_fallback` query; keep only results with a direct job URL |
| A chat with no tools | ask the user to paste job links or job text, then continue from Step 3 |

If one source fails, note it and continue with the others. Never retry a paid source more than once.

**Company career pages (direct, free):** on `company_watchlist_day` (or when the user asks, or **every day**
when the country file says career pages are the main source — e.g. USA), read the companies for this
country in `companies/<country>.md` (discovered) and `config/companies.md` (your own):

| Where | How |
|-------|-----|
| A terminal is available | `python scripts/scan_careers.py --country <country>` (use `--days 7` on the watchlist day; add `--include-all` to also read every company in `companies/all/<country>.md`) → read `data/runs/<date>-careers-<country>.json` |
| A terminal is available (free job boards) | `python scripts/scan_boards.py --country <country>` — RemoteOK, Remotive, Arbeitnow, Himalayas, Jobicy, WeWorkRemotely, HN "Who is hiring"; remote jobs count for every country → `data/runs/<date>-boards-<country>.json` |
| No terminal | for each company, open its `careers_url` (or web-search `<company> careers <target role> <country>`) and read the open roles |
| A row has no `careers_url` | run `modes/find-careers.md` for it first |
| A row is marked `(manual)` | always use web search for it |

Keep jobs with a direct link on the company's own board (route label `Company site`).
Merge them with the job-board results before Step 3; the same job found twice keeps the company-site link.

Normalise every job to this shape (see `providers/README.md`):
`title, company, location, url, posted_at, salary_text, years_text, job_type, description, source`.

## Step 3 — Gates

Apply G1–G8 from `_shared.md` §4 and the sponsorship check §4b. Keep counts per gate for the summary.

## Step 4 — Country checks

For each surviving job, apply the country file's **Work authorisation**, **Apply route** and **Salary** sections.
UK / USA: run the sponsor check on the shortlisted companies (terminal: `python scripts/sponsor_check.py --country uk --run <run file>`;
USA needs the H-1B CSV) and show the result on the 🛂 line. `not-found` = unconfirmed — keep the job.
Quick visa/legitimacy screen on every shortlisted job (terminal: `python scripts/job_signals.py --run <run file>`): drop `BLOCKED` jobs when the country's sponsorship mode is `normal` or `strict`; drop `SUSPICIOUS` jobs always and flag them. Show 🟡 warnings on the card.
Record the route label (for example `Company site`, `LinkedIn Easy Apply`, `Bayt apply`).

## Step 5 — Safety check

Apply `_shared.md` §6. Drop flagged jobs into "Suspicious".

## Step 6 — Score

Apply `_shared.md` §5. Sort by score, then by newest.

## Step 7 — Output

Use `templates/daily-report.md` and `templates/job-card.md`.
Show between `min_cards_per_run` and `max_cards_per_run` jobs (profile: 20–30): Apply cards first, then Maybe, then Low match only to reach the minimum. Never show a job that fails a hard gate to reach the minimum.

## Step 8 — Save

**Also save the report** to `reports/daily/<YYYY-MM-DD>-<country>.md` when you can write files (the website reads these). Unattended runs: follow `modes/unattended.md`.
Append shown jobs to `data/tracker.md` (`_shared.md` §8). Terminal: `python scripts/tracker.py import-run <run file>` (skips duplicates), then `python scripts/tracker.py dashboard` and `ics` for the visual board and calendar reminders.
If `delivery.email` is set AND an email tool is connected, send (or draft) the report to that address. Otherwise just show it in chat.

## Step 9 — Self-check (do it silently, fix before showing)

- [ ] Every card has a direct apply URL copied from source data
- [ ] No job's minimum years > MY_YEARS
- [ ] No job already in the tracker
- [ ] No job outside the target country
- [ ] Cost stayed under the cap
- [ ] Salary shown in the country format, or "Not stated"
- [ ] No candidate fact that is not in the resume
