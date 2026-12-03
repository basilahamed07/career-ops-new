# Country: Japan

## Run settings

```json
{
  "country": "japan",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Japan",
    "Tokyo",
    "Osaka",
    "Kyoto",
    "Fukuoka",
    "Yokohama"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/japan.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country japan` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/japan.md` (refresh: `python scripts/discover_companies.py --country japan`).
Your own additions: `config/companies.md` (country `japan`).

## Work authorisation

- **Visa difficulty:** B — Growing English-speaking tech roles in Tokyo; visa process is employer-led and predictable.
- **Main route:** Engineer/Specialist in Humanities visa (employer sponsors); Highly Skilled Professional points visa. Official: https://www.isa.go.jp/en/index.html
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Japan", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- JPY per year, gross (bonus often separate). Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/japan.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `japan` if present, else `default` (2 pages, no photo, A4).
