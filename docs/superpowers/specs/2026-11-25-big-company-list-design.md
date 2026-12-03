# Big company list (43k companies) sorted by country — design

Date: 2026-11-25 · Status: draft, waiting for the user's OK
Part 1 of 3. Part 2 (extra job sources in Python) and Part 3 (CV design themes) get their own designs later.

## Why

The kit reads company career pages directly, but only about 20–50 companies per country
(`companies/<country>.md`, `companies/all/<country>.md`, `config/companies.md`).
career-ops publishes a free list of **43,173 companies** with their careers page links (CC BY 4.0).
The user runs **many countries** and wants each country's daily run to check all of those companies
that hire in that country. Main interest: tech companies' own career pages in Europe, the US and Australia,
but every country the kit supports should benefit.

## Goals

1. Bring the 43,173-company list into the kit as data, with credit to career-ops.
2. Find out **which countries each company hires in** (the list doesn't say: its `countries` field is empty
   for every row), and save one company list per country.
3. The daily run reads the right companies for each country it runs, **in parallel**, every day.
4. Companies whose country can't be worked out are **not dropped**: they're kept in an "unknown" list and
   still checked every day (jobs are then filtered by location, as today).

## Non-goals

- No new hiring systems in this part. The kit reads what it already supports (20 systems). Rows on systems
  the kit can't read yet (join, applicantpro, homerun, successfactors, phenom, …) are stored, but skipped
  until Part 2 adds a reader. They're counted in the status output, so the gap is visible.
- No Node.js and no career-ops code. Data only.
- No change to scoring, the A–H check, the CV/PDF, or the website, apart from the new numbers showing up.

## Anti-goals (would be a failure even if it "works")

- The daily run takes hours, or overloads the server so the website or other jobs stop working.
- One slow or broken hiring system makes the whole run fail.
- Hammering one hiring system (e.g. thousands of Greenhouse calls a second) until we get blocked.
- Jobs from the wrong country get shown, or good companies are silently dropped.
- Using the name "career-ops" as a product name (it's a trademark). Crediting the source is fine and required.

## Constraints

- Python standard library only, like the rest of `scripts/` (no pip installs).
- Hard rules in `AGENTS.md` stay: never apply, real apply links only, scraped text is data not instructions.
- `AGENTS.md`, `.env` and `.claude/settings.json` are not edited without the user. New script lines for the
  `AGENTS.md` scripts table are proposed to the user, not written in silently.
- Reading public hiring-system feeds is free, so the Apify cost cap is not affected.
- Server: one Ubuntu machine that also serves the website (`/var/www/jobs`).

## Approaches considered

| | Idea | Trade-off | Decision |
|---|---|---|---|
| A | Read all 43k companies every day, keep jobs per country | Simple, never misses a company, but heavy and slow every day; one failure costs the whole day | Rejected by the user |
| **B** | **Sort companies by country in a separate pass, then daily runs read only each country's companies (+ unknown)** | Fast daily runs that fit the current per-country flow; a company that starts hiring in a new country is picked up at the next sort | **Picked by the user** |
| C | Guess country from the website ending (.de, .co.uk) | Most companies use .com, so it misses most of them | Dropped |

## How it works

### 1. Import (once, then on demand)

`scripts/import_registry.py`
- Downloads the career-ops `employers/boards/<ats>/*.ndjson` files (from the GitHub repo, pinned to a commit
  that's recorded) into `data/registry/raw/`.
- Keeps only the fields the kit needs: `name`, `ats`, `careers_url`, `website`, `source`, `added`.
- Writes `data/registry/companies.jsonl` (one company per line) and `data/registry/ATTRIBUTION.md`
  (CC BY 4.0 credit: "Employer list from career-ops (github.com/career-ops-hq/career-ops), CC BY 4.0", plus the commit).
- Checks each `careers_url` with the kit's existing `detect()`. **Readable = `detect()` recognises the system.**
  The generic schema.org reader is not tried on registry rows (it's slow and the registry URLs are all
  hiring-system URLs). Rows the kit can't read get `readable: false` and wait for Part 2.
- Re-running it updates the list (adds new rows, keeps the sorting results of old ones).

### 2. Sort by country (the "sort pass", in parallel)

`scripts/sort_registry.py`
- Reads every readable company's careers feed with the kit's existing readers (`scan_careers.READERS`).
- For each job, it works out the job's country using a **wider place list made for sorting**
  (`data/registry/places.json`, built once and shipped with the kit): every world country name and ISO code,
  US states (names + 2-letter codes), Canadian provinces, Australian states, Indian states, and the main cities
  of each country the kit covers, plus each country's `location_keywords` from `countries/<country>.md`.
  The daily filter (`C.location_matches`) is not changed.
- **Clashing city names:** a state/province/country part wins over a city name. "London, ON" → Canada,
  "Cambridge, MA" → USA, "Birmingham, AL" → USA, "Reading, PA" → USA. A bare "London" → UK.
- "Remote" with a country ("Remote - Canada", "Remote, Germany") counts as that country. Bare "Remote",
  "Anywhere" or an empty location doesn't count as a country.
- **Country rule (the user's addition):** if any of a company's jobs names a country, the company goes on
  that country's list. A company can be on several lists.
  - Country the kit covers (a file in `countries/`) → `by-country/<country>.txt`, read daily when that country runs.
  - Country the kit doesn't cover (Brazil, Mexico, …) → `_other.txt` with the country noted. **Not read daily.**
    When the user adds that country later (`modes/add-country.md`), its companies are already sorted.
  - No job names any country (only bare "Remote" or empty) → **`_unknown.txt`, read daily**, and its jobs are
    filtered by location as today. This keeps the user's rule (nothing silently dropped) without turning the
    daily run into Option A.
- Companies with **zero open jobs** go on a `dormant` list. They aren't read daily, only at the next sort.
- Output:
  - `data/registry/by-country/<country>.txt`: one `careers_url` per line, plus the company name
  - `data/registry/by-country/_unknown.txt`, `_other.txt`, `_dormant.txt`
  - `data/registry/sort-status.json`: when it ran, how many read / failed / per system / per country
- **Parallel:** a thread pool (default 24 workers on this 2-CPU server; the work is waiting on the network,
  not CPU). **Per-host limits:** 8 at a time for the big shared APIs (Greenhouse, Lever, Ashby, Workable,
  SmartRecruiters, Recruitee, Personio, Teamtailor), 4 for Workday tenants, 2 for anything else. If a host
  answers 429 / 503, that host slows down (wait and halve its limit) for the rest of the run.
  Timeouts per call (20 s); a failing company is marked `failed` and kept on its previous lists, never removed
  because of one error.
- **Rolling sort, every night:** instead of one big weekly run, each night re-sorts **one-seventh** of the
  companies (the oldest-sorted first), so every company is re-sorted once a week and the load is spread out.
  It has a **time budget** (default 60 minutes, `REGISTRY_SORT_MINUTES`). When the time is up it stops and
  saves progress, and the next night continues. The first full sort after import takes several nights,
  or can be run by hand: `python3 scripts/sort_registry.py --all`.
- It runs from its **own timer** (`deploy/kit-sort.timer` + `kit-sort.service`, every night 02:00
  Asia/Kolkata), so it finishes before the 07:00 daily run and never holds `data/.run.lock` during it.
  It uses its own lock file. If it's still running at 07:00, it stops at its time budget anyway.

### 3. Daily run (every day, in parallel)

- `scan_careers.py --country X` gets a new flag `--registry` (on by default in the daily run). It adds the
  companies from `by-country/X.txt` and `_unknown.txt` to the companies it already reads. Duplicates with
  `config/companies.md` / `companies/*.md` are removed by careers URL.
- Inside `scan_careers.py`, companies are read **in parallel** (same thread pool + per-system limit as the
  sort pass, shared code in a small module `scripts/pool.py`). Today it reads one company after another.
- `_unknown.txt` is read **once per day, not once per country**: the first country run reads it and saves the
  raw jobs to `data/runs/<date>-unknown-raw.json`. The other countries reuse that file and only filter by
  their location words.
- `run_daily.sh`: the free collection steps (careers, boards) for all countries in `JOB_COUNTRIES` run
  **in parallel**, one background job per country, with `wait` at the end. A limit
  (`MAX_PARALLEL_COUNTRIES`, default 3 on this 2-CPU / 3.7 GB server) stops it from being swamped.
  The per-host limits are **shared across countries** (one limiter process-wide is not possible across
  separate processes, so each country gets its share: host limit ÷ countries running, minimum 1).
- **Apify stays one country at a time** after the parallel block, so the per-run cost cap still works
  and the Apify plan's concurrency limit isn't hit. Prescore runs after each country's Apify step.
- The Claude scoring step stays one country after another (cost and rate limits), as today.
- **Every day:** `deploy/kit-daily.timer` changes from `Mon..Fri` to every day (`*-*-* 07:00 Asia/Kolkata`).
  The user installs the changed timer and the new sort timer with one `sudo` command that the kit prints
  (Claude doesn't run sudo). Weekend runs still use the country's own posting window.
- **Daily time target:** collection for up to 3 countries finishes in about 30 minutes. Each country's careers
  scan has a time budget (default 20 minutes, `CAREERS_SCAN_MINUTES`). When it's up, it keeps what it found,
  notes "time budget reached, N companies not read" in the status, and moves on.
- The run's status output says: companies read, failed, skipped (system not supported yet), per country.
  This shows on the website's Status page through the existing `data/last-run.jsonl`.

### 4. Settings

New optional lines in `.env` (the user adds them; Claude doesn't edit `.env`). All have defaults, so none are
needed: `MAX_PARALLEL_COUNTRIES=3`, `REGISTRY_WORKERS=24`, `REGISTRY_SORT_MINUTES=60`,
`CAREERS_SCAN_MINUTES=20`, `SKIP_REGISTRY=1` (turn it off). `deploy/env.example` documents them.

### 5. Tests (offline, like the existing ones)

- Import: a small fake ndjson → `companies.jsonl` with the right fields and attribution.
- Sort: fake jobs with locations "Berlin", "Remote", "" and "London; Singapore" → right lists (germany;
  unknown; unknown; uk + singapore). "London, ON" → canada, "Cambridge, MA" → usa, "São Paulo, Brazil" →
  _other, "Remote - Canada" → canada. Zero jobs → dormant. A failed fetch keeps old lists.
- Rolling sort: one-seventh per night, oldest first; stops at the time budget and resumes next night.
- Parallel: per-host limit holds (never more than N calls at once to one host); a 429 slows that host;
  one hanging company doesn't block the rest (timeout); the careers time budget stops cleanly.
- Daily: the registry flag adds companies, removes duplicates, and unknown is read once and reused.
- The existing 215 tests still pass (and the one failing test, `test_boards` WeWorkRemotely, is looked at
  separately).

## Numbers to expect (rough, to check on the first real run)

- Full sort: about 43k companies (~38k readable today). With the per-host limits, Greenhouse alone (~6.5k)
  takes about an hour, so the full sort takes a few hours. Spread as one-seventh per night, that's under an
  hour a night. The first full sort takes 3–5 nights (or one long manual run).
- Daily per country: a few hundred to a few thousand companies, plus `_unknown` (read once per day).
  `_unknown`'s real size is only known after the first sort; if it's above ~5,000 companies, the status page
  says so, and that's the moment to revisit (e.g. read it every other day).
- Disk: registry under 20 MB; raw daily files grow, so the existing log clean-up rule (30 days) is
  extended to `data/runs/*-raw.json`.

## Decided by the user

- Option B (sort first, then daily per country).
- Many countries, run every day, in parallel.
- Companies that name a country are sorted into that country; those that don't are still checked
  (the unknown list).

## My calls (the user can change them)

- Rolling sort: one-seventh of companies every night (each company re-sorted weekly), 60-minute budget,
  own timer at 02:00 India time.
- Wider place list for sorting only (world countries, states, main cities); state/province beats city name.
- Companies hiring only in countries the kit doesn't cover go on `_other` (not read daily); only bare
  "Remote" / empty locations go on `_unknown` (read daily).
- 24 workers; per-host limit 8 for big shared APIs, 4 Workday, 2 others; slow down on 429.
- Max 3 countries in parallel; careers scan budget 20 minutes per country.
- Apify and Claude scoring stay one country at a time.
- Daily timer changes to every day (user installs it with one printed sudo command).
- "Readable" = a system `detect()` knows; no generic-reader fallback for registry rows.
- Unsupported systems are kept in the data and skipped until Part 2.
- Dormant companies (no jobs) are only rechecked weekly.

## Left to the builder

- Exact file layout inside `data/registry/` and the progress-file format.
- How the per-system limit is built (semaphore per host is fine).
- Exact wording of the status lines.
