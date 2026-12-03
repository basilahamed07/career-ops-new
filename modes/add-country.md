# Mode: add-country — make a new country file

Input: a country name (for example Canada, Poland, Portugal).

1. Copy `countries/_template.md` to `countries/<country>.md`.
2. **Job sources:** find the 3–5 boards foreign tech applicants actually use in that country (always include LinkedIn and Indeed if they cover it). For each board with no provider file yet, search the Apify Store, pick the actor with the most monthly users and a rating ≥ 4.5, and create `providers/<id>.md` from `providers/_template.md` (record start fee, per-result fee, input fields).
3. **Work authorisation:** research the main skilled-worker permit from the government's official site. Write the rule as "check X at <official URL>" — do not hardcode salary thresholds that change yearly.
4. **Salary format:** monthly or yearly, gross or net, currency, common extras.
5. **Apply routes** that work from abroad.
6. Set `cost` so the sum of the sources fits the cap (see `_shared.md` §3), and fill `location_keywords`
   (country name + main cities) in the run settings.
7. Add the country to `linkedin.md` / `indeed.md` → `countries` (location / country code).
8. Add a CV style to `templates/cv/country-styles.json` (paper, pages, photo, personal details, layout,
   spelling, cover-letter greeting/closing) — research the local CV norms first.
9. Add the country's big employers to `config/companies.md` (then `modes/find-careers.md`).
10. Show the user the new file and ask them to test one run (`run_apify.py --dry-run`) before scheduling it.
