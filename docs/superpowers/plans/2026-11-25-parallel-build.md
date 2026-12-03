# Parallel build plan: big company list + extra sources + CV themes

Spec (part 1): `docs/superpowers/specs/2026-11-25-big-company-list-design.md`. Read it first.
Reference code (MIT, Node.js, read only, never run it):
`/tmp/claude-1000/-home-ubuntu-job-finder/efd02688-648e-4f51-bcae-28e9b6f21db3/scratchpad/co/repo`
(providers/*.mjs, employers/boards/, templates/cv-template.*.html). Port the logic to Python stdlib. Copy no
career-ops branding. Keep the MIT notice where code is closely ported: add a line
`# Ported from career-ops (MIT, github.com/career-ops-hq/career-ops)`.

## Rules for every agent
- Follow `AGENTS.md` hard rules. Python 3 stdlib only. Don't open or print `.env`. Don't edit `AGENTS.md`,
  `.claude/settings.json`, `.gitignore`, `config/profile.yml`, or `data/resume.md`, `data/cv.json`, `data/tracker.md`.
- Stay inside **your own files** (listed per task). If you truly must touch a shared file, keep the change
  tiny and say so in your report.
- Tests: offline `unittest` in `tests/test_<topic>.py`, using fixtures (no live network in tests). Run
  `python3 -m unittest discover -s tests` before finishing. The only test allowed to fail is the known
  `test_boards.test_rss_and_failure_isolated` (Task C fixes it).
- You may do ONE small live smoke call per new reader to check the endpoint shape, if the network allows.
  Mark readers `api` (checked live and worked), `html`, or `guess` (not checked) in CONFIDENCE.
- Commit your work in your worktree with a clear message ending with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Use `git -c user.name=job-finder -c user.email=local@localhost commit`.
- Final report: files changed, how to run, test result, anything left unsure.

## Shared contracts (already in the repo)
- `scripts/pool.py` → `Pool(workers, budget_s, share)`, `.run(items, func, key)`, `.fetch(url, data, headers, timeout)`,
  `.gate(host)`, `host_key(url)`. Use it for all parallel reading. Don't change its interface.
- Job dict shape: same as `scan_careers.py` readers yield (`title, company, location, url, posted_at, description, source…`).
  Copy the exact keys from an existing reader in `scripts/ats_extra.py`.
- Reader signature: `def read_<ats>(info, company, roles) -> iterator of job dicts`; detection entry:
  `(ats_name, compiled_regex, info_builder, confidence)` like `ats_extra.DETECTORS`. Each new module exposes
  `DETECTORS`, `READERS`, `CONFIDENCE`, `detect_more(url)` (returns `(ats, info)` or `(None, None)`), and a
  module-level `FETCH = C.http` that tests replace.

### Registry file contract (Task A writes, Task B reads)
- `data/registry/companies.jsonl`: one JSON per line:
  `{"name","ats","careers_url","website","source","added","readable": bool}`
- `data/registry/by-country/<country>.txt`, `_unknown.txt`, `_other.txt`, `_dormant.txt`:
  one company per line: `careers_url<TAB>name` (`_other.txt`: `careers_url<TAB>name<TAB>country codes comma-sep`).
  Lines starting with `#` are comments. `<country>` = the file stem in `countries/` (e.g. `germany`, `usa`, `uk`).
- `data/registry/sort-status.json`, `data/registry/places.json`, `data/registry/ATTRIBUTION.md`.
- `data/registry/` is NOT git-ignored except `data/registry/raw/`; the by-country lists are small text and fine to keep.

## Tasks (one agent each, run in parallel)

### Task A — registry import + places + nightly sort
Files: `scripts/import_registry.py`, `scripts/places.py`, `data/registry/places.json`, `scripts/sort_registry.py`,
`tests/test_registry.py`. Spec sections 1 and 2 exactly (rolling one-seventh, oldest first, time budget
`REGISTRY_SORT_MINUTES` default 60, own lock `data/.sort.lock`, `--all`, resume, `_unknown/_other/_dormant`,
state beats city, "Remote - X"). Import can read from the local reference clone path (flag `--from DIR`) or
download from GitHub (default; pin commit, record it in ATTRIBUTION.md). Use `scan_careers.detect` +
`scan_careers.READERS` for reading (import them; they'll include Task D/E readers after merge automatically
if you look up READERS at call time). Actually run the import against the local clone so
`data/registry/companies.jsonl` exists in your commit (it's ~5–8 MB; ok). Don't run the full live sort.

### Task B — parallel career scan + registry in the daily scan
Files: `scripts/scan_careers.py` (owner), `tests/test_scan_careers.py` (extend), `tests/test_scan_registry.py`.
Spec section 3, first three bullets: `--registry` flag (on when env `SKIP_REGISTRY` unset and flag given by
run_daily; also `--no-registry`), add `by-country/<country>.txt` + `_unknown.txt`, dedupe by careers URL,
read companies in parallel with `pool.Pool` (budget `CAREERS_SCAN_MINUTES` default 20, `--share N` to divide
host limits, default from env `PARALLEL_SHARE`), route each reader's HTTP through the pool (simplest: set
`FETCH`/`X.FETCH` to a wrapper calling `pool.fetch`). `_unknown` read once per day: save raw jobs to
`data/runs/<date>-unknown-raw.json` with a lock so parallel countries don't both read it; others reuse it.
Status lines: read / failed / skipped (not readable) / budget hit. Keep existing CLI behaviour and tests working.
Also make `READERS`/`detect` pick up optional modules `ats_more` (Task D) and `ats_more2` (Task E) if they
exist (try/except ImportError), so merge is trivial.

### Task C — daily run in parallel, every-day timers, failing test
Files: `scripts/run_daily.sh`, `deploy/kit-daily.timer`, `deploy/kit-sort.timer`, `deploy/kit-sort.service`,
`deploy/env.example`, `deploy/setup-ubuntu.sh` (only the timer install lines), `scripts/install_timers.sh`
(prints/does the sudo copy + `systemctl daemon-reload` + enable; the user runs it), `tests/test_run_daily.py`,
`scripts/scan_boards.py` + `tests/test_boards.py` (fix the WWR failure, find the real cause).
Spec section 3 bullets on run_daily: careers+boards for all countries in parallel (max `MAX_PARALLEL_COUNTRIES`
default 3, pass `--registry --share N` to scan_careers), then Apify one country at a time, then prescore per
country, then Claude one at a time. Each parallel country logs to its own section; step() records still go to
`data/last-run.jsonl` (append safely). Timer: every day 07:00 Asia/Kolkata. Sort timer: 02:00 nightly running
`python3 scripts/sort_registry.py`. Don't run sudo yourself.

### Task D — enterprise hiring systems (Europe / US / Australia)
Files: `scripts/ats_more.py`, `tests/test_ats_more.py`. Readers for: icims, taleo, successfactors,
successfactors-classic, phenom, avature, csod (Cornerstone), paylocity, ultipro (UKG), adp-workforcenow,
adp-myjobs, pageup, oraclecloud if it differs from the kit's existing oracle reader (check `ats_extra.py` first;
don't duplicate). Port from the reference `providers/<name>.mjs`.

### Task E — smaller hiring systems + country job boards
Files: `scripts/ats_more2.py`, `tests/test_ats_more2.py`, `scripts/boards_more.py`, `tests/test_boards_more.py`.
Hiring systems (in `ats_more2.py`): join, applicantpro, homerun, hibob, hirehive, trakstar, taleez, keka,
darwinbox, turbohire, zoho-recruit, prevueaps, schoolspring, softgarden, rexx, factorial, comeet, dover.
Country boards (in `boards_more.py`, each a function returning jobs for a country, plus a
`BOARDS_BY_COUNTRY = {"germany": [...], ...}` map that `scan_boards.py` can call): seek (australia),
arbeitsagentur (germany), germantechjobs (germany), platsbanken (sweden), jobbankca (canada), vdab
(netherlands? no — Belgium; map only to countries the kit has), justjoin + nofluffjobs (poland), itjobs +
landingjobs (portugal), wttj (france), builtin + themuse (usa), glints + techinasia (singapore), and remote feeds
4dayweek, workingnomads, remotive-like extras not already in scan_boards. Expose
`run(country, roles, keywords, loc_words, days)`. Don't edit scan_boards.py; the merge step wires it.

### Task F — CV design themes
Files: `templates/cv/themes/*.css` (or .html fragments), `scripts/make_pdf.py` (owner), `tests/test_cv_themes.py`.
Add `--theme {default,modern,compact,executive,leadership,jake}` to make_pdf (also read `cv_theme:` from
`config/profile.yml` via `C.profile_value` if present; don't edit profile.yml). Port the look from the reference
`templates/cv-template.<name>.html` into CSS that layers on top of the country style. Country rules always win
(paper size, photo, date format, Lebenslauf layout, section titles). Keep text selectable, single column,
ATS-safe; existing fact/ATS checks must still run. Leadership = competencies block before experience.
Also note `modes/tailor-cv.md` usage in your report (the merge step updates docs).

## After the agents (Opus merge review, then Haiku tests)
1. Merge each worktree branch into `master`, resolve conflicts, wire `boards_more` into `scan_boards.py`.
2. Opus reviewer: correctness, hard rules, the spec; fix real issues.
3. Haiku: run all tests + CLI smoke (`--help`, a tiny fake registry run) and report.
4. Update docs: README/AGENTS.md scripts table (user gave access this session), `docs/career-ops-features.txt`.
