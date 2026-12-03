# Provider: MyCareersFuture (Singapore)

Singapore's government job portal. Salary ranges are required on every post, so it is
great for salary data. **Discovery only** — applying needs Singpass, which overseas
applicants don't have. Find the same job on the company site or LinkedIn to apply.
Takes one keyword per run, so it runs once per target role (cheap: start fee is tiny).

```json
{
  "id": "mycareersfuture",
  "board": "mycareersfuture.gov.sg",
  "actor": "automation-lab/mycareersfuture-singapore-jobs-scraper",
  "store_url": "https://apify.com/automation-lab/mycareersfuture-singapore-jobs-scraper",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.005,
  "per_result_usd": 0.000025,
  "max_items": 60,
  "per_keyword_runs": true,
  "input": {
    "searchQuery": "{{keyword}}",
    "sortBy": "newest",
    "postedWithinDays": "{{days}}",
    "maxItems": "{{max_items}}",
    "maxPages": 2
  },
  "days_map": {},
  "countries": { "singapore": {} },
  "web_search_fallback": "site:mycareersfuture.gov.sg/job {{keywords_or}}"
}
```
