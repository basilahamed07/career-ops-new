# Country: Portugal

## Run settings

```json
{
  "country": "portugal",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Portugal",
    "Lisbon",
    "Lisboa",
    "Porto",
    "Braga",
    "Coimbra"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/portugal.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country portugal` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/portugal.md` (refresh: `python scripts/discover_companies.py --country portugal`).
Your own additions: `config/companies.md` (country `portugal`).

## Work authorisation

- **Visa difficulty:** B — Lisbon/Porto tech scene; Tech Visa speeds hiring at certified companies; relatively easy residency path.
- **Main route:** Tech Visa (certified companies), highly qualified activity visa or EU Blue Card (AIMA). Official: https://aima.gov.pt
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Portugal", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- EUR per year, gross (often paid in 14 months). Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/portugal.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `portugal` if present, else `default` (2 pages, no photo, A4).
