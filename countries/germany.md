# Country: Germany

## Run settings

```json
{
  "country": "germany",
  "sources": ["stepstone", "linkedin", "indeed"],
  "weekday_window_days": 1,
  "monday_window_days": 7,
  "monday_extra": "company_career_pages",
  "location_keywords": ["Germany", "Deutschland", "Berlin", "Munich", "München", "Hamburg", "Frankfurt", "Cologne", "Köln", "Stuttgart", "Düsseldorf", "Leipzig", "Dresden", "Nuremberg", "Nürnberg", "Karlsruhe", "Bonn", "Hannover"]
}
```

Planned cost at default caps ≈ $0.06 per run. Many German companies use **Personio**, SmartRecruiters,
Workday or Greenhouse — add them to `config/companies.md` (country `germany`, free).

## Company watchlist (career pages)

Edit in `config/companies.md` (country `germany`).

## Work authorisation

- Main route: **EU Blue Card** — a job offer above a salary threshold (lower for shortage jobs incl. IT) and a
  recognised degree; IT specialists can also qualify through professional experience. The **candidate**
  applies (visa at the German embassy) with the job offer — the employer needs **no sponsor licence**.
  Thresholds change yearly — check https://www.make-it-in-germany.com/en/visa-residence/types/eu-blue-card
- Degree recognition: check the university on anabin / ZAB (linked from make-it-in-germany.com).
- Job-seeker option: **Opportunity Card (Chancenkarte)** — https://www.make-it-in-germany.com/en/visa-residence/types/job-search-opportunity-card
- Because the employer doesn't sponsor in the UK/US sense, **silence on "sponsorship" is normal here**. Suggested: `sponsorship.per_country.germany: normal`.
- **Language gate (Germany-specific, runs with G7):** if the post requires German at a level the resume
  doesn't show ("fließend Deutsch", "verhandlungssicher", "German C1", "sehr gute Deutschkenntnisse") → drop.
  "German is a plus" → keep, flag `🚩 German a plus`.
- **Blocker (G7):** "EU citizens only", "valid EU work permit required", "no relocation / no visa support"
  (the last only lowers Route score by 1 — Blue Card is still possible).
- **Good sign:** "relocation support", "visa support", "Blue Card", "English-speaking team", "Arbeitssprache Englisch".

## Salary format

- **EUR per year, gross.** Show: `€65,000–€80,000 / year`. Monthly figures × 12 (some add a 13th month — note it).
- Postings often omit salary ("attraktive Vergütung") — write "Not stated".

## Apply routes (from abroad)

| Source | How to apply |
|--------|--------------|
| StepStone | StepStone apply or employer link |
| LinkedIn | Easy Apply or company site |
| Indeed | company site |
| Company career pages | Personio / SmartRecruiters / Workday board |

## Local red flags

- Asks for a fee for "visa processing" or "recognition" from the employer side → Suspicious.
- "Freelancer" contract presented as a permanent job (Scheinselbstständigkeit risk) → flag.

## CV & cover letter style

German Lebenslauf — see `templates/cv/country-styles.json` → `germany`: tabular layout (dates left), photo
optional and common, personal details block, 2 pages, place + date at the end; Anschreiben in DIN 5008 letter layout.
Write in German only if the job ad is in German; otherwise English.
