# Country: Sweden

## Run settings

```json
{
  "country": "sweden",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Sweden",
    "Stockholm",
    "Gothenburg",
    "Göteborg",
    "Malmö",
    "Malmo",
    "Uppsala",
    "Lund"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/sweden.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country sweden` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/sweden.md` (refresh: `python scripts/discover_companies.py --country sweden`).
Your own additions: `config/companies.md` (country `sweden`).

## Work authorisation

- **Visa difficulty:** B — Strong product companies (Stockholm); English at work is common. Permits can take time — apply early.
- **Main route:** Work permit or EU Blue Card via Migrationsverket. Official: https://www.migrationsverket.se/English/Private-individuals/Working-in-Sweden.html
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Sweden", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- SEK per month, gross. Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/sweden.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `sweden` if present, else `default` (2 pages, no photo, A4).
