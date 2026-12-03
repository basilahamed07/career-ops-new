# Provider: Naukri (India)

India's largest board. `searchQueries` runs every role in one actor run. `compact` keeps output small.

```json
{
  "id": "naukri",
  "board": "naukri.com",
  "actor": "blackfalcondata/naukri-jobs-feed",
  "store_url": "https://apify.com/blackfalcondata/naukri-jobs-feed",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.001,
  "per_result_usd": 0.00039,
  "max_items": 80,
  "per_keyword_runs": false,
  "input": {
    "searchQueries": "{{keywords_list}}",
    "sortBy": "date",
    "freshness": "{{days_enum}}",
    "maxResults": "{{max_items}}",
    "compact": true
  },
  "days_map": { "1": 1, "3": 3, "7": 7, "15": 15, "30": 30 },
  "countries": { "india": {} },
  "web_search_fallback": "site:naukri.com/job-listings {{keywords_or}}"
}
```
