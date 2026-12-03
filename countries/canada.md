# Country: Canada

## Run settings

```json
{
  "country": "canada",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Canada",
    "Toronto",
    "Vancouver",
    "Montreal",
    "Montréal",
    "Ottawa",
    "Calgary",
    "Waterloo"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/canada.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country canada` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/canada.md` (refresh: `python scripts/discover_companies.py --country canada`).
Your own additions: `config/companies.md` (country `canada`).

## Work authorisation

- **Visa difficulty:** B — Strong AI research hubs (Toronto, Montréal). Express Entry lets you move without a job offer if your points are high enough.
- **Main route:** Express Entry (points-based PR) or employer work permit; Global Talent Stream = fast work permits for tech roles. Official: https://www.canada.ca/en/immigration-refugees-citizenship/services/immigrate-canada/express-entry.html
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Canada", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- CAD per year, gross. Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/canada.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `canada` if present, else `default` (2 pages, no photo, A4).
