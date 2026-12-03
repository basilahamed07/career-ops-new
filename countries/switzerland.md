# Country: Switzerland

## Run settings

```json
{
  "country": "switzerland",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Switzerland",
    "Schweiz",
    "Suisse",
    "Zurich",
    "Zürich",
    "Geneva",
    "Genève",
    "Basel",
    "Lausanne",
    "Bern"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/switzerland.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country switzerland` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/switzerland.md` (refresh: `python scripts/discover_companies.py --country switzerland`).
Your own additions: `config/companies.md` (country `switzerland`).

## Work authorisation

- **Visa difficulty:** C — Top salaries (Zurich has big AI labs) but hard for non-EU hires — target large employers that sponsor.
- **Main route:** Non-EU permits are quota-limited; employer must show no EU candidate fits (SEM). Official: https://www.sem.admin.ch/sem/en/home/themen/arbeit/nicht-eu_efta-angehoerige.html
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Switzerland", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- CHF per year, gross. Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/switzerland.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `switzerland` if present, else `default` (2 pages, no photo, A4).
