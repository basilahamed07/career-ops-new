# Provider: Instahyre (India tech jobs)

Tech-focused, mostly product companies. No date filter in the actor — gate G2 handles freshness.
`includeDetails` adds the experience range (needed for gate G4) for a tiny extra fee.
Many Instahyre roles state a notice-period preference — flag it when it is shorter than the profile's `notice_period_days`.

```json
{
  "id": "instahyre",
  "board": "instahyre.com",
  "actor": "getascraper/instahyre-jobs-scraper",
  "store_url": "https://apify.com/getascraper/instahyre-jobs-scraper",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.00005,
  "per_result_usd": 0.00115,
  "max_items": 40,
  "per_keyword_runs": false,
  "input": {
    "jobFunctionSlugs": [],
    "keywords": "{{keywords_list}}",
    "keywordMatch": "any",
    "includeDetails": true,
    "maxItems": "{{max_items}}",
    "maxPages": 5
  },
  "days_map": {},
  "countries": { "india": {} },
  "web_search_fallback": "site:instahyre.com/job {{keywords_or}}"
}
```
