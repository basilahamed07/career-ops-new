Read and follow `AGENTS.md` in this folder. It is the master rulebook for this project.

**First thing in every session:** run `python3 scripts/setup.py state`. If it says NEW USER or SET UP NOT FINISHED, start the
onboarding at once (`docs/GETTING-STARTED.md` section 7): ask one question at a time in plain words, use free sources by default,
never open `.env`. Do not wait to be told "set me up".

New user or "set me up"? Follow `docs/GETTING-STARTED.md`.
Model: job-finder work runs on Haiku. If this session is not on Haiku, hand job tasks (CV, job check, search,
follow-ups, interview prep) to the `job-helper` agent (`model: haiku`). The daily run uses `AI_MODEL` (default Haiku).

Then read `docs/PROJECT-KNOWLEDGE.md` if it exists (private, not in git): what happened so far, the current state and the user's decisions.
If it does not exist, this is a new user: create it after setup and keep it updated.
Check the live state before answering status questions (e.g. `python3 scripts/sort_progress.py`), and update that file after important changes.
