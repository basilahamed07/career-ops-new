# Country: France

## Run settings

```json
{
  "country": "france",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "France",
    "Paris",
    "Lyon",
    "Toulouse",
    "Nice",
    "Grenoble",
    "Lille",
    "Nantes"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/france.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country france` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/france.md` (refresh: `python scripts/discover_companies.py --country france`).
Your own additions: `config/companies.md` (country `france`).

## Work authorisation

- **Visa difficulty:** B — Paris is a major AI hub (many LLM startups and labs). French helps a lot outside AI teams.
- **Main route:** Talent Passport (passeport talent) — skilled employee / EU Blue Card. Official: https://france-visas.gouv.fr
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in France", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- EUR per year, gross (k€ brut annuel). Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/france.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `france` if present, else `default` (2 pages, no photo, A4).
