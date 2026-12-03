# Country: Italy

## Run settings

```json
{
  "country": "italy",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Italy",
    "Italia",
    "Milan",
    "Milano",
    "Rome",
    "Roma",
    "Turin",
    "Torino",
    "Bologna"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/italy.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country italy` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/italy.md` (refresh: `python scripts/discover_companies.py --country italy`).
Your own additions: `config/companies.md` (country `italy`).

## Work authorisation

- **Visa difficulty:** C — Smaller AI market (mostly Milan); Italian usually needed outside multinationals.
- **Main route:** EU Blue Card (outside the annual quota system). Official: https://integrazionemigranti.gov.it
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Italy", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- EUR per year, gross (RAL). Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/italy.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `italy` if present, else `default` (2 pages, no photo, A4).
