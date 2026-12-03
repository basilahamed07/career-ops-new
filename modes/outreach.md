# Mode: outreach — reach a recruiter or hiring manager directly

Input: a job (or a company) the user wants to apply to.

1. **Find the right person (≤ 4 lookups):** the recruiter named in the post, or search
   `site:linkedin.com/in "<company>" (recruiter OR "talent acquisition") <country>` and
   `site:linkedin.com/in "<company>" ("engineering manager" OR "head of AI")`. List up to 3 people with their title.
   Never guess email addresses.
2. **Draft a connection note (≤ 300 characters)** and a **follow-up message (≤ 120 words)**:
   - the exact role (and that you applied, if you did)
   - one proof point from the resume that matches their top requirement
   - overseas: one line — "I'm based in <city>, eligible for <visa route>, notice period <n> days"
   - one clear ask (a 15-minute chat, or who to speak to)
3. Tone: plain and specific. No flattery, no "I hope this finds you well".
4. The user sends it. Note it in the tracker: `python scripts/tracker.py set <url> --note "messaged <name> on LinkedIn"`.
