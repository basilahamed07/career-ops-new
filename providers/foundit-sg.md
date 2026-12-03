# Provider: Foundit Singapore

Foundit's Singapore site (separate job pool from India). Pricier per job, so `max_items` is small.
Syndicated rows (copied from other boards) apply off-site — fine, just use that link.

```json
{
  "id": "foundit-sg",
  "board": "foundit.sg",
  "actor": "memo23/foundit-jobs-scraper",
  "store_url": "https://apify.com/memo23/foundit-jobs-scraper",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.005,
  "per_result_usd": 0.006,
  "max_items": 10,
  "per_keyword_runs": true,
  "input": {
    "searchKeywords": "{{keyword}}",
    "country": "Singapore",
    "postedWithinDays": "{{days}}",
    "fetchDescriptions": true,
    "maxItems": "{{max_items}}"
  },
  "days_map": {},
  "countries": { "singapore": {} },
  "web_search_fallback": "site:foundit.sg {{keywords_or}}"
}
```
