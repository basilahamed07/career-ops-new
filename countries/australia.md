# Country: Australia

## Run settings

```json
{
  "country": "australia",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Australia",
    "Sydney",
    "Melbourne",
    "Brisbane",
    "Perth",
    "Canberra",
    "Adelaide"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/australia.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country australia` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/australia.md` (refresh: `python scripts/discover_companies.py --country australia`).
Your own additions: `config/companies.md` (country `australia`).

## Work authorisation

- **Visa difficulty:** B — High salaries; employer sponsorship common in tech. Check the occupation lists on Home Affairs.
- **Main route:** Employer-sponsored Skills in Demand visa (subclass 482); skilled independent visas via SkillSelect. Official: https://immi.homeaffairs.gov.au
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Australia", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- AUD per year + superannuation. Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/australia.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `australia` if present, else `default` (2 pages, no photo, A4).
