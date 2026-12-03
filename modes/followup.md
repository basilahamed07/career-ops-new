# Mode: followup — what to chase today, and the messages to send

Input: "what's due?", "follow up on <company>", or a scheduled weekly run.

1. List what's due: terminal `python scripts/tracker.py due`; otherwise read `data/tracker.md` and apply:
   - `applied` 7+ days, no reply → 1st follow-up
   - `followed-up` 7+ days → 2nd (last) follow-up, then suggest moving on
   - `interview` 5+ days, no news → polite update request
   - `ready` 2+ days → remind to apply (check it's still open: `scripts/check_liveness.py`)
   - `new`/`shortlisted` 10+ days → decide apply or skip
2. For each follow-up, draft a short message (max 80 words) for the channel the user applied through
   (email to the recruiter if known, else a LinkedIn message to the recruiter / hiring manager):
   - mention the exact role and date applied
   - one proof point from the resume that matches the job's top requirement
   - one clear ask ("Is the role still open? Happy to share more.")
   - for overseas applications, one line on visa route + notice period (from the profile / deep check)
3. Never send anything yourself. The user sends it.
4. After the user confirms they sent it: `python scripts/tracker.py set <url> --status followed-up --note "<channel>"`.
