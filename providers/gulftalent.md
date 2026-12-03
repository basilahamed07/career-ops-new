# Provider: GulfTalent

Gulf board with many mid/senior professional roles; salary often disclosed.

```json
{
  "id": "gulftalent",
  "board": "gulftalent.com",
  "actor": "blackfalcondata/gulftalent-scraper",
  "store_url": "https://apify.com/blackfalcondata/gulftalent-scraper",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.005,
  "per_result_usd": 0.0007,
  "max_items": 50,
  "per_keyword_runs": false,
  "input": {
    "query": "{{keywords_json_string}}",
    "fromDate": "{{from_date}}",
    "maxResults": "{{max_items}}",
    "includeDetails": true
  },
  "days_map": {},
  "countries": { "uae": { "country": "AE" } },
  "web_search_fallback": "site:gulftalent.com/uae/jobs {{keywords_or}}"
}
```
