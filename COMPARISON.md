# JOB FINDER kit vs career-ops

Checked against the career-ops code (github.com/career-ops-hq/career-ops, v1.40.0) on 2026-11-17.
Updated after the kit added career-page scanners, UK/US/Germany visa tools, the A–H deep check and PDFs.

## Verdict

**For finding and applying to jobs abroad across several countries, use the JOB FINDER kit.**
It now covers the main things career-ops was better at (career pages, UK/US sponsorship, deep check, PDFs)
while keeping the local job boards, country rules, cost cap and any-agent setup.

**career-ops still leads on breadth:** 164 scanners (vs. 10 career-page systems + 13 boards here), LaTeX and
many CV themes, a dashboard, batch evaluation and many legal signal tables. Use it if you need those.

## Side by side

| Feature | JOB FINDER kit | career-ops | Better |
|---|---|---|---|
| Job boards — Singapore / India / UAE | ✅ MyCareersFuture, JobStreet, Foundit, Naukri, Instahyre, Bayt, GulfTalent, Naukrigulf | Singapore only | **Kit** |
| Job boards — Germany / UK | ✅ StepStone, Reed (with visa-sponsorship filter) | some | Kit (for these) |
| LinkedIn / Indeed | ✅ every run | LinkedIn alert emails only | **Kit** |
| **Company career pages, direct** | ✅ 10 systems: Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Workable, Recruitee, Teamtailor, Personio, BambooHR + `--discover` | ✅ 17+ systems (adds iCIMS, SuccessFactors, Taleo, Keka, Darwinbox, Zoho Recruit, TurboHire) | career-ops (more systems) |
| **Sponsorship filter** | ✅ normal / strict / off, per country | ✅ normal / strict | Tie |
| **UK sponsor register check** | ✅ `sponsor_check.py` (auto-download, brand→legal-name matching) | ✅ `sponsor-check.mjs` | Tie |
| **US** | ✅ H-1B history check + "citizens only" legitimacy rule | ✅ "citizens only" rule (no H-1B data) | **Kit** |
| **Visa rules: Singapore / UAE / India / Germany** | ✅ EP, employer visa, notice period, Blue Card + German-language gate | ❌ | **Kit** |
| **Deep check of one job** | ✅ A–H: liveness, two-pass match table with importance bands, gaps, level, salary reliability, STAR+R stories, legitimacy, draft answers | ✅ A–H + 22 legal signals | career-ops (more signals) |
| **Liveness check** | ✅ page + Greenhouse/Lever/Ashby API | ✅ + browser checks | Tie |
| **Tailored CV + cover letter PDF** | ✅ per-country style (DE Lebenslauf + DIN 5008, US 1-page Letter, UK, SG, UAE, IN), facts check, ATS check | ✅ many themes, LaTeX, Canva | career-ops (more themes) · Kit (country rules) |
| **Tracker** | ✅ stages, follow-up reminders, stats | ✅ + dashboard | career-ops |
| Interview prep · follow-ups · outreach | ✅ | ✅ | Tie |
| Cost control | ✅ hard cap per run | no Apify | Kit |
| **Setup** | none (chat) · Python stdlib scripts · PDF needs Playwright or Chrome | Node 22 + Playwright + terminal | **Kit** |
| **Runs in any agent** | ✅ Claude Code, Codex, Gemini, Cursor, Copilot, Windsurf, chat | ✅ same list | Tie |
| Stability | changes only when you change it | updated many times a day | **Kit** |
| Tests | 27 offline tests | thousands | career-ops |

## Which one reads company career pages directly?

**Both.** career-ops has more systems; the kit covers the 10 most common ones and finds the system behind a
careers page with `--discover`.

## Which one is best for sponsorship?

- **Singapore / UAE / India / Germany → the kit** (local permit rules and wording).
- **UK → tie** (both check the Home Office register).
- **USA → the kit** (H-1B employer history, which career-ops doesn't check).

## Update v5 — the four weak spots, rebuilt

| Area | Before | Now (v5) |
|---|---|---|
| Company career pages | 10 hiring systems | **20 systems + a generic reader** for any careers page with schema.org job data (`scripts/ats_extra.py`). Each system is labelled `api` / `html` / `guess` so you know which to verify once on your machine. |
| Total job sources | 13 Apify sites + 10 systems | + **7 free job-board feeds** (`scripts/scan_boards.py`) + generic reader. Not "164 scanners": many of those are the same hiring system with another company name, and every company you add here is read through its system. |
| Deep check of one job | A–H report | A–H + **22 visa / legitimacy / terms signals** (`scripts/job_signals.py`) giving a `BLOCKED/UNCLEAR/POSITIVE` visa verdict and an `OK/CAUTION/SUSPICIOUS` legitimacy verdict, with the job's own words as evidence. |
| Application tracker | table + due list | + duplicate blocking (same link or same company+title), dated **history**, visa/legit columns, follow-up dates, **HTML dashboard**, **calendar (.ics) reminders**. |

Honest limits: live calls were not testable in the build sandbox, so readers marked `guess`/`html` are built from each system's usual public feed and need one real run on your machine. career-ops still has more provider scanners and a Go/terminal dashboard.
