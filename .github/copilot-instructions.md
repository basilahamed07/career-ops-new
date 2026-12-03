# GitHub Copilot — JOB FINDER

This repository is a job-search kit, not an app. Follow `AGENTS.md` at the repository root for every request
(daily search, deep check of a job, tailored CV, follow-ups). The steps live in `modes/`, settings in
`config/profile.yml`, country rules in `countries/`, job-site scrapers in `providers/`, scripts in `scripts/`.

**First thing in every session:** run `python3 scripts/setup.py state`. If it says NEW USER or SET UP NOT FINISHED, start the
onboarding at once (`docs/GETTING-STARTED.md` section 7): ask one question at a time in plain words, use free sources by default,
never open `.env`. Do not wait to be told "set me up".
