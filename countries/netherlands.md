# Country: Netherlands

## Run settings

```json
{
  "country": "netherlands",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Netherlands",
    "Amsterdam",
    "Rotterdam",
    "Utrecht",
    "Eindhoven",
    "The Hague",
    "Den Haag",
    "Delft"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/netherlands.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country netherlands` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/netherlands.md` (refresh: `python scripts/discover_companies.py --country netherlands`).
Your own additions: `config/companies.md` (country `netherlands`).

## Work authorisation

- **Visa difficulty:** A — Fast permits (weeks) if the employer is a recognised sponsor; English widely used at work; 30% tax ruling (check current rules).
- **Main route:** Highly Skilled Migrant permit — only IND 'recognised sponsors' can hire (public register exists). Official: https://ind.nl/en/public-register-recognised-sponsors
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Netherlands", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- EUR per year, gross (8% holiday pay often extra). Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/netherlands.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `netherlands` if present, else `default` (2 pages, no photo, A4).
