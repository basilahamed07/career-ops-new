# Provider: JobStreet (Singapore market)

SEEK-owned board for SG / MY / ID / PH. The priciest source per job, so keep `max_items` low.
Cheaper alternative if cost gets tight: `scrapersdelight/jobstreet-jobs-scraper` (~$0.0002/job, fewer fields).

```json
{
  "id": "jobstreet",
  "board": "sg.jobstreet.com",
  "actor": "blackfalcondata/jobstreet-scraper",
  "store_url": "https://apify.com/blackfalcondata/jobstreet-scraper",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.01,
  "per_result_usd": 0.002,
  "max_items": 30,
  "per_keyword_runs": false,
  "input": {
    "query": "{{keywords_json_string}}",
    "sortMode": "date",
    "dateRange": "{{days_enum}}",
    "maxResults": "{{max_items}}",
    "includeDetails": true,
    "includeApplicantInsights": false
  },
  "days_map": { "1": "1", "3": "3", "7": "7", "14": "14", "31": "31" },
  "countries": { "singapore": { "country": "SG" } },
  "web_search_fallback": "site:sg.jobstreet.com/job {{keywords_or}}"
}
```
