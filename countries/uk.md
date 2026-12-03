# Country: United Kingdom

## Run settings

```json
{
  "country": "uk",
  "sources": ["reed", "linkedin", "indeed"],
  "weekday_window_days": 1,
  "monday_window_days": 3,
  "monday_extra": "company_career_pages",
  "location_keywords": ["United Kingdom", "UK", "England", "Scotland", "Wales", "London", "Manchester", "Cambridge", "Oxford", "Edinburgh", "Bristol", "Birmingham", "Leeds", "Glasgow", "Belfast", "Reading"]
}
```

Planned cost at default caps ≈ $0.06 per run. Many UK tech employers use Greenhouse / Lever / Ashby /
Workday — add them to `config/companies.md` (free).

## Company watchlist (career pages)

Edit in `config/companies.md` (country `uk`).

## Work authorisation

- Main route: **Skilled Worker visa**. The employer must hold a **Home Office sponsor licence** and issue a
  Certificate of Sponsorship; the role must meet the route's skill and salary rules, plus English language.
  Thresholds change — check https://www.gov.uk/skilled-worker-visa when salary decides apply / skip.
- **Sponsor check (do it for every shortlisted UK job):**
  - terminal: `python scripts/sponsor_check.py --country uk --company "<Company>"` (or `--run <run file>`)
  - no terminal: search the company on the register: https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers
  - Result `licensed` + Skilled Worker route → Route score +1. `not-found` = **unconfirmed**, not "no".
    Check the legal name before dropping. A UK subsidiary may hire under its parent's licence.
- Other routes (mention only if relevant to the resume): Global Talent, High Potential Individual (recent graduates of listed universities).
- **Blocker (G7):** "no visa sponsorship", "we cannot sponsor", "must have the right to work in the UK without sponsorship", "UK nationals only".
- **Lawful vs. unlawful:** asking "do you have the right to work / will you need sponsorship?" is lawful screening.
  A nationality-only demand ("British citizens only") with no legal reason (e.g. security clearance) is a legitimacy flag.
- **Good sign:** "visa sponsorship available", "Skilled Worker sponsorship", "relocation".

## Salary format

- **GBP per year, gross.** Show: `£55,000–£70,000 / year`. Daily rates (contracts): `£450 / day`.
- London roles often add "London weighting" — note it if stated.

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Reed | Reed apply or employer link |
| LinkedIn | Easy Apply or company site |
| Indeed | Indeed apply or company site |
| Company career pages | the company's own board |

## Local red flags

- Asks the candidate to pay for the Certificate of Sponsorship or the Immigration Skills Charge → **Suspicious**
  (UK rules don't allow passing these costs to the worker).
- "Visa guaranteed" by an agency with no named employer → Suspicious.

## CV & cover letter style

UK CV — see `templates/cv/country-styles.json` → `uk`: no photo, no date of birth, British spelling, 2 pages.
