# Country: Poland

## Run settings

```json
{
  "country": "poland",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Poland",
    "Polska",
    "Warsaw",
    "Warszawa",
    "Krakow",
    "Kraków",
    "Wroclaw",
    "Wrocław",
    "Gdansk",
    "Gdańsk",
    "Poznan",
    "Poznań"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/poland.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country poland` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/poland.md` (refresh: `python scripts/discover_companies.py --country poland`).
Your own additions: `config/companies.md` (country `poland`).

## Work authorisation

- **Visa difficulty:** A — Big engineering hub for global companies; many English-only teams; permits relatively accessible.
- **Main route:** Work permit or EU Blue Card (Office for Foreigners). Official: https://www.gov.pl/web/udsc-en
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Poland", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- PLN per month — B2B (net + VAT) vs UoP (employment, gross) differ. Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/poland.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `poland` if present, else `default` (2 pages, no photo, A4).
