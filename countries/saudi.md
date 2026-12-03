# Country: Saudi Arabia

## Run settings

```json
{
  "country": "saudi",
  "sources": [
    "linkedin",
    "indeed"
  ],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": [
    "Saudi Arabia",
    "KSA",
    "Riyadh",
    "Jeddah",
    "Dammam",
    "Khobar",
    "NEOM"
  ]
}
```

Planned cost at default caps ≈ $0.03 per run (LinkedIn + Indeed). The bigger source here is
**company career pages**: `companies/saudi.md` lists companies hiring AI/ML roles now, with direct boards —
run `python scripts/scan_careers.py --country saudi` (free). Local job sites are listed there too.

## Company watchlist (career pages)

Discovered list: `companies/saudi.md` (refresh: `python scripts/discover_companies.py --country saudi`).
Your own additions: `config/companies.md` (country `saudi`).

## Work authorisation

- **Visa difficulty:** A — Huge AI/data investment (Vision 2030, NEOM, SDAIA); tax-free salaries; employer handles the visa.
- **Main route:** Employer-sponsored work visa (Qiwa / MHRSD); Premium Residency for high-skilled profiles. Official: https://qiwa.sa/en
- Rules and salary thresholds change — check the official page when a salary or permit decides apply / skip.
- **Blocker (G7):** "no visa sponsorship", "must already have the right to work in Saudi Arabia", "citizens / permanent residents only", "EU citizens only" (EU countries).
- **Good sign:** "visa sponsorship", "relocation support", "work permit provided", "international candidates welcome".
- Silence = neutral.

## Salary format

- SAR per month, tax-free; housing/transport allowances common. Show the job's own figure in this format, or "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| Company career pages | the company's own board (best) |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Local job sites | see `companies/saudi.md` |

## Local red flags

- Any request for the candidate to pay for a visa, permit, training or "processing" → Suspicious.
- Agency posts with no named employer → mark "Agency", Legitimacy −1.

## CV & cover letter style

See `templates/cv/country-styles.json` → `saudi` if present, else `default` (2 pages, no photo, A4).
