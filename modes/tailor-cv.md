# Mode: tailor-cv — country-styled CV + cover letter PDF for ONE job

Input: one job (card number from today's report, a deep-check report, a URL, or pasted job text).
Output: `output/<Name>_CV_<Company>.pdf` and `<Name>_Cover_Letter_<Company>.pdf` (e.g. `Priya_Sharma_CV_ByteDance.pdf`; `make_pdf.py` names them; add the role only if two files for one company would clash). Downloads always carry the candidate and company name.

## Step 0 — Master CV (once)

If `data/cv.json` doesn't exist, build it from the resume (`data/resume.md` or the attached file) using the
shape in `templates/cv/cv.example.json`. Copy facts **exactly**: names, titles, employers, dates (`YYYY-MM`),
numbers. Fill `personal` only with what the resume or `config/profile.yml` says (leave the rest empty).
Show it to the user once to confirm. This is the **source of truth** for every tailored CV.

## Step 1 — Read the rules

1. The job text + its keywords (from the deep-check report if one exists).
2. The job's country → `templates/cv/country-styles.json` → that country's entry (paper, pages, photo,
   personal details, layout, spelling, cover-letter format, notes). Unknown country → `default`.
3. Language: write in the job ad's language when the style allows it (Germany: German ad → `"language": "de"`).
   Otherwise English, with the style's spelling (British / American).

## Step 2 — Tailor (copy `data/cv.json` → `data/applications/<YYYY-MM-DD>-<company>/cv.json`)

**Allowed:** reorder sections, bullets and skills · reword a bullet with the job's exact wording when the
meaning is the same · shorten · drop weak or unrelated bullets · rewrite the summary and headline.

**Not allowed (the facts check flags these):** new employers, titles or dates · numbers that aren't in the
master · skills that aren't in the master · upgrading "used X" to "built X" · more seniority than the resume shows.

How:
1. **Headline** = the job title if it's honest for the resume, else the closest true title.
2. **Summary (3 lines):** role + years (from resume) + the 2 proof points that hit the job's top requirements. Bold the years and 1 key result.
3. **Skills:** job-matching skills first, grouped. Only skills from the master.
4. **Experience** (bullet rules, every bullet):
   - Starts with a strong past-tense action verb (Built, Designed, Delivered, Cut, Automated, Led…). Never a
     project-name prefix like "Project X: …" — put project names in `groups` (`{name, start, end, bullets}`).
   - Company/platform context goes in the role's `about` (one line), never as a bullet.
   - Lead each role with the bullets that carry real numbers from the master (%, users, hours, counts, scale).
   - Never invent a number. A bullet with no metric in the master stays as is; list it in the final message
     under **"Metrics to add"** so the person can supply the real figure.
   - Vary opening verbs: no verb used 3 or more times in the CV.
   - Bold 1–2 key results or technologies per role with `**…**` (about 5–10% of the text; use the country's `bold_ratio`).
   - Count per role = the country's `bullets_per_role` (recent / older). Don't repeat the same fact across roles or in summary and bullets.
5. **Projects:** the most relevant, at most the country's `projects_max`; bullets follow the same verb rules.
6. **Personal details:** fill only the fields the country style shows (e.g. Singapore: nationality, work-pass
   status, notice period; Germany: + languages with CEFR levels; USA: none). Visa wording comes from the
   deep-check work-authorisation result, e.g. "Requires Employment Pass" / "Eligible for EU Blue Card" /
   "Requires Skilled Worker visa sponsorship".
7. **Spelling:** the country's `spelling` (British or American) in every word; no typos, no double spaces.
8. **Pages:** fit `target pages` = the first `max_pages_by_years` rule that matches `MY_YEARS` (3 years or
   less = 1 page; USA 1 page up to 10 years), else `max_pages`. Cut the oldest and weakest bullets first.

## Step 3 — Cover letter (`data/applications/<…>/cover.json`, shape: `templates/cv/cover.example.json`)

- 3–4 short paragraphs, under 300 words, max 1 page:
  1. the role + one specific reason for this company (from the job ad or company research — no flattery)
  2. 2 proof points from the resume mapped to their top requirements (numbers only from the master)
  3. what you'd bring + logistics (visa route, notice period) in one sentence
  4. a short close
- Country format is automatic (`make_pdf.py`): Germany = DIN 5008 letter with recipient address, place +
  date and "Bewerbung als …" / "Application as …"; UK = "Yours sincerely" when the person is named;
  USA = "Sincerely". Fill `to.name` only if the hiring manager's name is in the ad.

## Step 4 — Build and check

- Terminal:
  `python3 scripts/make_pdf.py --cv data/applications/<…>/cv.json --cover data/applications/<…>/cover.json --country <country> --keywords "<k1>,<k2>,…" --strict`
  Design: add `--theme <name>` when the candidate asks for a look (default, modern = tech/product, compact = fit on
  fewer pages, executive = banks/traditional, leadership = senior roles, skills before experience, jake = classic
  engineering layout), or set `cv_theme:` in `config/profile.yml`. The theme only changes the look; country rules
  (paper, photo, dates, German layout, section titles) always win.
  Fix every ⚠️ and every Quality error it prints (invented facts, pages over target, spelling, bullets without an
  action verb, repeated verbs, bold out of range, missing keywords that ARE in the master). Re-run until it exits 0
  (max 3 rounds). Then report any warnings left. Never "fix" a metrics warning by making up a number.
- No terminal: output the CV and cover letter as clean Markdown in the country's order and tell the user to paste
  it into the HTML template, or run the command later.

## Step 5 — Tell the user

- The two file paths, the page count, keyword coverage (e.g. "11/13 keywords"), and the gaps you did **not**
  add because they aren't in the resume.
- **Metrics to add:** the bullets with no number, so the person can add real figures (never guessed).
- Any Quality warnings still left after 3 rounds.
- Update `data/tracker.md`: status `ready to apply` (terminal: `python scripts/tracker.py set <url> --status ready`).
