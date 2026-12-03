# CV Quality Upgrade — Implementation Plan

**Goal:** Fix the 6 resume-checker complaints (spelling/grammar, action verbs, quantified impact, repetition, bold, 1 page for ≤3 years) for every country, with automatic checks that Claude must pass before a CV is shown.

**Architecture:** Three parallel tracks with disjoint files. Track C = proofreader module (no deps, uses `/usr/share/dict/american-english`). Track A = quality checks + renderer + make_pdf integration. Track B = country rules JSON, CV data shape, tailoring rules. Controller then migrates `data/cv.json`, sets profile `cv.max_pages: 1`, and remakes the OpenAI CV.

**Tests:** `unittest`, run from kit root: `python3 -m unittest tests.<module> -v`; full: `python3 -m unittest discover tests`. Not a git repo — no commits.

## Global Constraints
- Never invent facts: no new numbers, skills, employers, titles, dates (AGENTS.md rule 2). Checks may only *flag* missing metrics, never fill them.
- Never read or print `.env`. Don't modify `AGENTS.md` or `.claude/settings.json`. Don't run `claude`, sudo, run_daily.
- No new pip dependencies. WeasyPrint is installed (`--user`) and is the PDF engine in use.
- Backwards compatible: old cv.json files (bullets only at role level, no `about`, no `groups`) must still render and check.

## Shared interfaces (all tracks use these exact names)
**Country style fields** (in `templates/cv/country-styles.json`; readers must default when missing):
- `"spelling"`: `"British English"` or `"American English"` (exists).
- `"max_pages_by_years"`: list of `{"max_years": <number>, "pages": <int>}`, first match wins; default `[{"max_years": 3, "pages": 1}]`; falls back to `"max_pages"`.
- `"bullets_per_role"`: `{"recent": [min, max], "older": [min, max]}`; default `{"recent": [3, 6], "older": [1, 3]}` ("recent" = end is present or within last 3 years).
- `"bold_ratio"`: `[min, max]` fraction of bullet+summary characters inside `**…**`; default `[0.03, 0.10]`.
- `"projects_max"`: int; default `2`.

**cv.json experience entry, new optional fields:**
- `"about"`: one-line context (company/platform description) rendered in italics under the title — never a bullet.
- `"groups"`: `[{"name": str, "start": "YYYY-MM", "end": "YYYY-MM"|"present", "bullets": [str]}]` — project sub-headings inside one job. A role may have `bullets`, `groups`, or both.
- Bullets may contain `**bold**` (renderer already supports it).

**Proofreader (Track C)** `scripts/cv_proofread.py`:
`proofread(text: str, spelling: str = "British English", allow: set[str] = frozenset()) -> list[dict]` each `{"kind": "spelling"|"repeated_word"|"double_space"|"punctuation"|"variant", "text": str, "message": str}`.

**Quality checks (Track A)** `scripts/cv_quality.py`:
`check_quality(cv: dict, style: dict, my_years: float|None, pages: int|None) -> list[dict]` each `{"rule": "spelling"|"verbs"|"numbers"|"repetition"|"bold"|"pages"|"bullets", "level": "error"|"warn", "where": str, "message": str}`; `all_bullets(cv) -> list[tuple[str, str]]` (where, bullet) covering role bullets, group bullets and project bullets; `target_pages(style, my_years) -> int`.
`make_pdf.py --strict` exits 2 when any `error` is present; prints a `Quality:` block either way.

## Task A — quality checks + renderer (`scripts/cv_quality.py` new, `scripts/make_pdf.py`, `tests/test_cv_quality.py` new, `tests/test_make_pdf.py`)
Rules (level):
- **verbs (error):** every bullet's first word (after stripping `**`) is an action verb from a built-in list of ≥120 past-tense verbs (Built, Designed, Architected, Reduced, Implemented, Led, Automated, Delivered, Optimised/Optimized, Migrated, Integrated, Developed, Created, Launched, Replaced, Improved, Fine-tuned, …) or any word ending in "ed" that is in the dictionary as a verb form; bullets starting with a project name followed by ":" are errors with message "Start with an action verb — move '<name>' into a project sub-heading (groups)".
- **numbers (warn):** list bullets with no digit; message names them so the person can add true metrics. Never an error.
- **repetition (error/warn):** same first verb used ≥3 times across all bullets → warn; same 4+-word phrase appearing in ≥3 bullets → error; a group/project name repeated inside bullets → error.
- **bold (warn):** ratio outside `bold_ratio`.
- **pages (error):** `pages > target_pages(style, my_years)`.
- **bullets (warn):** per role count outside `bullets_per_role` (count group bullets too); projects over `projects_max`.
- **spelling (error):** `cv_proofread.proofread` on summary + bullets + headline with `allow` = every word in skills, company names, titles, project/group names, and the master's text; each issue → error.
Renderer: `about` line in italics under the role; `groups` rendered as bold sub-heading with dates and their own `<ul>`. `check_facts` must include `about` and group bullets in its number/skill scan. `my_years`: reuse `scripts/prescore.py` `my_years(resume_text)` on `data/resume.md` when it exists, else compute from master experience dates. Tests (write first): one per rule with tiny cv dicts; renderer test that groups/about appear in HTML; strict-mode exit code 2 on a cv with a ":"-prefixed bullet; existing make_pdf tests still pass. Track C's module may not exist yet when you start — code against the interface and, in tests, `unittest.mock.patch` `cv_quality.proofread` where needed; at the end run the real thing once Track C's file exists.

## Task B — rules + data shape (`templates/cv/country-styles.json`, `templates/cv/cv.example.json`, `modes/tailor-cv.md`, `tests/test_cv_styles.py` new)
- Add to EVERY country entry + `default`: `max_pages_by_years` (≤3 years → 1 page; ≤10 → 2; Germany/UK/India/Singapore/UAE/USA all 1 page at ≤3 years; USA 1 page up to 10 years), `bullets_per_role`, `bold_ratio`, `projects_max`; keep `spelling` accurate (USA/Canada/Japan/Saudi "American English"; UK/Ireland/India/Singapore/Australia/UAE and EU "British English" unless already set). Keep the `_about` entry and update it to describe the new fields.
- `cv.example.json`: show one role using `about` + 2 `groups`, bullets starting with action verbs, 1–2 `**bold**` metrics per role.
- `modes/tailor-cv.md` Step 2 + Step 4: rules — every bullet starts with a strong past-tense action verb (no project-name prefixes; use `groups`); put company context in `about`; lead with bullets that carry real numbers from the master; never invent numbers — instead list bullets lacking metrics under "Metrics to add" in the final message; vary opening verbs (no verb ≥3 times); bold 1–2 key results/tech per role (≈5–10% of text); spelling per the country's `spelling`; fit `target pages` (≤3 years → 1 page); run `python3 scripts/make_pdf.py … --strict` and fix and re-run until it exits 0 (max 3 rounds), then report remaining warnings.
- Test `tests/test_cv_styles.py`: every country has the 4 new fields with valid shapes; every country with ≤3 years resolves to 1 page; `cv.example.json` bullets all start with a word from a small verb list.

## Task C — proofreader (`scripts/cv_proofread.py` new, `tests/test_cv_proofread.py` new)
- Dictionary: `/usr/share/dict/american-english` (lowercased set), plus British variants accepted when spelling is British (-ise/-isation/-yse/-our/-tre/-ogue/-ll- forms: derive by reversing common US→UK rules), plus a built-in tech allowlist (≥200 terms: LangGraph, LangChain, RAG, MCP, LLM, OpenAI, FastAPI, Pydantic, Milvus, OpenSearch, Pinecone, ChromaDB, PostgreSQL, Redis, JWT, OAuth, RBAC, UBAC, Jira, Confluence, NLP, SQL, JQL, SAS7BDAT, PyTorch, FastSpeech2, Docker, CI/CD, Azure, AWS, Bedrock, GCP, Kubernetes, API, APIs, …), plus `allow`. Tokens with digits, all-caps acronyms ≤6 letters, URLs, emails, CamelCase, and hyphenated parts that are each valid are accepted.
- `variant`: in British mode flag US spellings that have a British form (optimization→optimisation, organize→organise, color→colour…); in American mode the reverse. Message suggests the right form.
- `repeated_word` ("the the"), `double_space`, `punctuation` (space before comma/period; bullet ending style inconsistency is NOT checked here).
- Tests (write first): British accepts "optimisation", flags "optimization" as variant; American the reverse; "recieve" → spelling; "LangGraph", "SAS7BDAT", "NLP-to-SQL", "60+" accepted; "the the" → repeated_word; allow-set suppresses a custom word; returns [] on the real resume's summary paragraph (read `data/resume.md` in the test only to take the PROFESSIONAL SUMMARY line; if file missing, skip).
