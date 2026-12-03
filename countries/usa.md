# Country: United States

## Run settings

```json
{
  "country": "usa",
  "sources": ["linkedin", "indeed"],
  "weekday_window_days": 1,
  "monday_window_days": 3,
  "monday_extra": "company_career_pages",
  "location_keywords": ["United States", "USA", "US", "U.S.", "New York", "San Francisco", "Seattle", "Austin", "Boston", "Chicago", "Los Angeles", "Mountain View", "Palo Alto", "San Jose", "Sunnyvale", "Atlanta", "Denver", "Dallas", "Washington"]
}
```

Planned cost at default caps ≈ $0.03 per run. **In the US, company career pages are the main source** —
most tech employers post on Greenhouse / Lever / Ashby / Workday. Fill `config/companies.md` (country `usa`)
and run `scripts/scan_careers.py --country usa` (free).

## Company watchlist (career pages)

Edit in `config/companies.md` (country `usa`).

## Work authorisation

- An overseas hire usually needs an **H-1B** (employer files; annual lottery; specialty occupation, degree
  needed) — or an **L-1** (transfer after working abroad for the same company), or **O-1** (extraordinary ability).
  Official: https://www.uscis.gov/working-in-the-united-states
- Suggested setting: `sponsorship.per_country.usa: strict` (only jobs that mention sponsorship).
- **H-1B history check:** download the CSV from https://www.uscis.gov/tools/reports-and-studies/h-1b-employer-data-hub
  then `python scripts/sponsor_check.py --country usa --register <file> --company "<Company>"`.
  `H-1B filer` → Route score +1. `not-found` = unconfirmed.
- **Blocker (G7):** "no sponsorship", "unable to sponsor", "must be authorized to work in the US without sponsorship now or in the future", "US citizens only", "green card holders only", "security clearance required".
- **Lawful vs. unlawful** (from 8 U.S.C. §1324b, enforced by DOJ IER): asking "are you authorized to work in the US?"
  and "will you need sponsorship?" is lawful, and an employer may decline to sponsor. Demanding a specific
  status ("US citizens only", "citizens or green-card holders only") without a legal reason (government contract,
  clearance) is a **legitimacy flag** — note it in the evaluation, but it is still a blocker for this candidate.
- **Good sign:** "visa sponsorship available", "H-1B sponsorship", "will sponsor", "H-1B transfer".

## Salary format

- **USD per year, gross.** Show: `$140,000–$170,000 / year (+ equity)`.
- Many states require pay ranges in postings (e.g. CA, NY, WA, CO) — a very wide range is a soft flag.

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |

## Local red flags

- Asks the candidate to pay H-1B filing or attorney fees → **Suspicious** (US rules require the employer to pay most H-1B costs).
- "Guaranteed H-1B" from a staffing agency with unpaid "bench" periods → flag.

## CV & cover letter style

US resume — see `templates/cv/country-styles.json` → `usa`: 1 page (2 max), no photo / DOB / nationality, Letter paper.
