# Provider: Bayt (Middle East)

Largest MENA board. `limit` is **per query**, so the runner divides `max_items` by the number of roles.
The actor's date filter values are unclear, so it is not set — gate G2 handles freshness.

```json
{
  "id": "bayt",
  "board": "bayt.com",
  "actor": "fatihtahta/bayt-jobs-scraper",
  "store_url": "https://apify.com/fatihtahta/bayt-jobs-scraper",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.001,
  "per_result_usd": 0.0006,
  "max_items": 60,
  "per_keyword_runs": false,
  "limit_is_per_keyword": true,
  "input": {
    "queries": "{{keywords_list}}",
    "limit": "{{max_items}}",
    "enrichData": false
  },
  "days_map": {},
  "countries": { "uae": { "location": "uae" } },
  "web_search_fallback": "site:bayt.com/en/uae/jobs {{keywords_or}}"
}
```
