# Country: Ireland

## Run settings

```json
{
  "country": "ireland",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Ireland",
    "Dublin",
    "Cork",
    "Galway",
    "Limerick"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/ireland.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country ireland` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/ireland.md` (refresh: `python scripts/discover_companies.py --country ireland`).
Your own additions: `config/companies.md` (country `ireland`).

## Work authorisation

- **Visa difficulty:** A — EU HQs of many US tech firms (Dublin); English-speaking; Critical Skills permit covers most AI/ML roles.
- **Main route:** Critical Skills Employment Permit (ICT/AI roles listed) — path to residency. Official: https://enterprise.gov.ie/en/what-we-do/workplace-and-skills/employment-permits/
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Ireland", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- EUR per year, gross. Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/ireland.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `ireland` if present, else `default` (2 pages, no photo, A4).
