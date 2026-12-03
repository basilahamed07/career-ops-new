---
name: job-finder
description: Overseas job search kit (Singapore, India, UAE, Germany, UK, USA) - daily search via job boards + company career pages, deep job check, country-styled CV/cover PDFs, sponsorship checks, tracker and follow-ups.
---

# JOB FINDER

This project folder is the full kit. Read `AGENTS.md` at the project root and follow it — it routes every
request to a mode in `modes/` and lists the scripts in `scripts/`.

- Daily search: `modes/daily-search.md` — Apify connector (or `scripts/run_apify.py`) + `scripts/scan_careers.py`.
- One job: `modes/evaluate-one.md` (run `scripts/check_liveness.py` first; UK/US: `scripts/sponsor_check.py`).
- CV + cover letter: `modes/tailor-cv.md` → `scripts/make_pdf.py`.
- Follow-ups / interview / outreach: `modes/followup.md`, `modes/interview-prep.md`, `modes/outreach.md`.
- Tracker: `scripts/tracker.py` writes `data/tracker.md`.
