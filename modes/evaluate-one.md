# Mode: evaluate-one — deep check of ONE job (A–H report + 22 legal/visa/legitimacy signals)

Input: a job URL or pasted job text. Optional: the country (else detect it from the job's location).
Output: a report saved to `reports/<YYYY-MM-DD>-<company>-<role>.md` (print it in chat if there's no file access).

Budget: at most **6 web lookups** for the whole report (company, salary, news). Say when data was not found
instead of filling the gap.

---

## Gate 1 — Is it still open? (URL inputs)

- Terminal: `python scripts/check_liveness.py <url>`. Otherwise open the page yourself.
- `closed` / `redirected` → stop. Say "This posting is closed", mark it `closed` in the tracker, write no report.
- `unknown` → say so, then continue only if you can read the full job text (or ask the user to paste it).
- Pasted text (no URL) → note "liveness not checked" and continue.

## Gate 2 — Hard stops

Run from `modes/_shared.md`: G4 (years), G6 (dealbreakers / blacklist), and the work-authorisation check below.
If one fails → stop, say which gate and quote the job text that triggered it.

## Step 0 — Archetype

Match the job to the closest `target_roles` entry in `config/profile.yml`. If two fit, name both.
If **none** fits, say "None of your target roles" — don't force a match. Score "Role fit" 1 and continue.
The archetype decides which resume proof points come first in Block B and which stories go in Block F.

---

## A) Role summary

| Field | Value |
|---|---|
| Company · Role | |
| Location · Work mode | onsite / hybrid / remote (and from where) |
| Job type | permanent / contract / part-time |
| Seniority asked | as written in the job |
| Posted | date (or "unknown") |
| Archetype | from Step 0 |

Then 3 bullets: what the job actually is, in plain words.

**Work-authorisation check** — read `config/profile.yml → work_authorization` and the country file. Pick exactly one:

- ✅ **Sponsors** — the job explicitly offers visa sponsorship / relocation, and the country isn't in `authorized_in`.
- ➖ **Not needed** — the country is in `authorized_in`, or `needs_sponsorship: false`.
- ⚠️ **Unstated** — outside `authorized_in` and the job says nothing. **Neutral** — silence is not a refusal.
- ⛔ **No sponsorship** — the job explicitly refuses and the country isn't in `authorized_in` → hard stop.

Quote the job text **word for word** for ✅ and ⛔. Add the country's extra check
(UK sponsor register, US H-1B history, German language level) with its result.

## B) Match with resume

**Do it in two passes — order matters:**

1. **Pass 1, job text only** (don't look at the resume yet): list the requirements and give each an
   **Importance** band + evidence tier.
2. **Pass 2, resume:** fill **Match** and **Evidence**. Never change Importance in pass 2.

| Requirement | Importance | Match | Job text | Evidence / gap |
|---|---|---|---|---|

- **Importance bands:** `critical` · `high` · `meaningful` · `preferred` · `low_signal`
- **Evidence tier** in brackets: `(stated)` = the job says required/must → quote it word for word ·
  `(structural)` = its place in the job (Requirements section, repeated) · `(inferred)` = your market knowledge
- **Rule:** an `(inferred)` row can **never** be `critical` or `high`.
- **Match:** ✅ Strong · ⚠️ Partial · ❌ Missing · ➖ N/A — **only** from the resume (or profile.yml).
  Quote the resume line. No resume line = ❌. Never upgrade a tool you *used* into something you *built*.
- Max 12 rows. Never drop a `critical` or `high` row to fit. Sort: importance first, then unmet before met.

**Gaps** — for every ❌ / ⚠️ at `critical` or `high`:
1. Hard blocker or nice-to-have?
2. Adjacent experience in the resume? (quote it)
3. Interview risk: what will they probe?
4. Mitigation: a phrase for the cover letter, a 1-weekend project, or a course — be specific.

## C) Level and strategy

1. Level the job asks for vs. the level the resume supports (years from the resume only).
2. **How to present yourself without exaggerating** — 3 concrete phrases built from real resume lines.
3. If they offer a lower level: what to accept, what to ask for (review date, clear promotion criteria).

## D) Salary and demand

- First row is always the job's own figure, **word for word**: `| Advertised (job) | <figure or "not stated"> | job post |`
- **Company type** (pick one, with one evidence phrase): big tech / growth startup / early startup /
  enterprise / consulting-outsourcing / local SME / staffing agency / government-academic / unknown.
- **Pay reliability:** High / Medium / Low / Unknown. Treat "up to", "total package", "OTE", "incl. allowances" as Low until the fixed base is clear.
- If a figure exists: split fixed base vs. variable vs. benefits, and list 3 questions to ask HR.
- Market data only from this run's lookups, labelled "market estimate" with source.
- Convert to the country format (country file) and compare with `salary_floor`.

## E) Customisation plan

| # | Section | Now | Change | Why (job requirement) |
|---|---|---|---|---|

Top 5 resume changes + top 3 LinkedIn changes. Only rewording of real experience — never new skills.
End with: "Want the tailored CV + cover letter PDF? (→ `modes/tailor-cv.md`)".

## F) Interview plan

6–10 stories from the resume mapped to the job's top requirements, as STAR+R:

| # | Job requirement | Story (from resume line) | Situation | Task | Action | Result | Reflection |
|---|---|---|---|---|---|---|---|

Add new stories to `data/story-bank.md` (skip ones already there). Mark each `source: resume`.
Also list: 3 likely technical questions · 2 questions **you** should ask them.

## G) Legal, visa & legitimacy signals (22 checks)

**Step 1 — run the checker on the job text** (save the text to a file first, or pipe it):

    python scripts/job_signals.py --file <job.txt> --posted <YYYY-MM-DD> --salary "<if stated>" --country <country>

No terminal? Apply the same 22 checks by reading the job text yourself:

| Group | Checks (🔴 stop · 🟡 warn · 🟢 good) |
|---|---|
| **Visa / work rights (9)** | 🔴 citizens/PR only · 🔴 "we do not sponsor" · 🔴 security clearance · 🟡 must already have right to work · 🟡 export-control / ITAR / defence · 🟡 must already live there · 🟡 local language required · 🟢 sponsorship / relocation offered · 🟢 names a real skilled-worker route (Blue Card, Skilled Worker, Employment Pass, H-1B…) |
| **Legitimacy (7)** | 🔴 asks you to pay · 🔴 guaranteed / unrealistic earnings · 🟡 WhatsApp/Telegram-only contact · 🟡 free-email recruiter · 🟡 pressure wording · 🟡 very thin description · 🟡 old posting (>45 days) or years asked far above yours |
| **Terms (6)** | 🔴 unpaid / commission-only · 🟡 contract / freelance / C2C (rarely sponsored) · 🟡 service bond / non-compete / notice-buyout · ⚪ agency post ("our client") · ⚪ no salary stated |

**Step 2 — add what only a person can check** (one line each, ✅ / ⚠️ / — no data):

1. **Company signals** — real website, LinkedIn presence, recent news (layoffs / funding).
2. **Repost** — same company + title already in `data/tracker.md` in the last 60 days?
3. **Sponsor evidence** — UK: `python scripts/sponsor_check.py "<company>"`; USA: H-1B history (`modes/_shared.md` §4b).
4. **AI-buzzword mismatch** — many "GenAI/agents" words but no data, infra or product detail → ⚠️ (descriptive only).

**Step 3 — show the result**
- First line: `Visa signal: BLOCKED / UNCLEAR / POSITIVE` and `Legitimacy: OK / CAUTION / SUSPICIOUS`.
- Then the signal table (🔴 first). Quote the job's own words as evidence — never invent a signal.
- `BLOCKED` + sponsorship mode `normal/strict` for that country → verdict **Skip** (say which phrase triggered it).
- `SUSPICIOUS` → verdict **Skip**; tell the user not to share documents or pay anything.
- These are wording hints, not proof. When unsure, say "unclear — ask the recruiter" instead of guessing.

**Assessment:** `Looks real` · `Some concerns` · `Likely not genuine` — with the 2 strongest reasons.

## Verdict (put this at the TOP of the saved report)

- **Score** 1–5 (`_shared.md` §5, five dimensions shown) and **Apply / Maybe / Skip**
- One sentence why.
- **Risks:** up to 3 bullets (hard stops first).

## H) Draft application answers

Short drafts (from the resume only) for the usual questions: Why this company? · Why this role? ·
Notice period / start date (from profile) · Visa status (from the work-authorisation result) ·
Expected salary (from `salary_floor`, as a range in the country format).

## Keywords

10–15 exact keywords from the job (skills, tools, domain words) — reused by `tailor-cv.md`.

---

## Save

1. Write the report to `reports/<YYYY-MM-DD>-<company>-<role>.md` with the Verdict first, then A–H.
2. Update `data/tracker.md`: add or update the row with status `evaluated` and the score
   (terminal: `python scripts/tracker.py add …` / `set …`).
