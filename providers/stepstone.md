# Provider: StepStone (Germany)

Germany's biggest job board. `fdl: en` keeps only English-language postings — remove it if you read German.

```json
{
  "id": "stepstone",
  "board": "stepstone.de",
  "actor": "valig/stepstone-jobs-scraper",
  "store_url": "https://apify.com/valig/stepstone-jobs-scraper",
  "prices_checked": "2026-11-17",
  "start_fee_usd": 0.001,
  "per_result_usd": 0.0004,
  "max_items": 60,
  "per_keyword_runs": false,
  "input": {
    "keywords": "{{keywords_or}}",
    "ag": "{{days_enum}}",
    "sort": "2",
    "fdl": "en",
    "limit": "{{max_items}}"
  },
  "days_map": { "1": "age_1", "7": "age_7" },
  "countries": { "germany": { "location": "Deutschland" } },
  "web_search_fallback": "site:stepstone.de/stellenangebote {{keywords_or}}"
}
```
