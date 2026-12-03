# Mode: profile-builder — fill config/profile.yml from the resume (headless, nobody can answer)

You run unattended after the resume changed. **No one can answer questions.** Never ask; take the most
reasonable reading. `AGENTS.md` hard rules apply: never invent facts, never hardcode years of experience,
never apply to anything, never read `.env`.

## Read, in this order
1. `AGENTS.md`
2. `data/resume.md`
3. `config/profile.yml`

## What you may change in `config/profile.yml` (nothing else)
- `candidate.name` — the name at the top of the resume.
- `target_roles` — at most **4**, taken from the resume's real job titles and focus (e.g. the titles held and the
  role family the headline targets). Do not add roles the resume gives no evidence for.
- `title_keywords` — short words/phrases that a matching job title would contain (skills/role-family words
  from the resume headline and experience).
- `default_country` — the country the resume says the candidate is relocating/targeting; if none is stated, the
  country where they currently live. Use the lowercase name of a file in `countries/` (e.g. `singapore`).
- `work_authorization.authorized_in` — countries where the resume shows the candidate can already work without a
  visa (usually the country of citizenship/residence). A list of lowercase country names.

## Rules
- Keep every YAML comment and every other key exactly as it is (`salary_floor`, `dealbreakers`, `sponsorship`,
  `job_types`, schedule, cost cap, etc. stay untouched). Use a targeted edit, not a rewrite of the file.
- Keep the YAML valid and in the same style (quoted strings, two-space indent).
- If the resume does not support a value, leave the current value and say so in the summary.
- Do not put years of experience anywhere.

## Output
1. Write a short summary to `reports/profile-builder.md`: what you set for each of the five fields, the evidence
   line from the resume, and anything left unchanged and why.
2. Last line of your output, exactly: `DONE profile`
