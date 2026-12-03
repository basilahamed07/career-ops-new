# Provider: Foundit India (ex-Monster India)

```json
{
  "id": "foundit-in",
  "board": "foundit.in",
  "actor": "themineworks/foundit-jobs-scraper",
  "store_url": "https://apify.com/themineworks/foundit-jobs-scraper",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.0,
  "per_result_usd": 0.0025,
  "max_items": 40,
  "per_keyword_runs": false,
  "input": {
    "searchKeywords": "{{keywords_list}}",
    "postedWithinDays": "{{days_enum}}",
    "maxJobs": "{{max_items}}",
    "includeJobDescription": true
  },
  "days_map": { "1": "1", "3": "3", "7": "7", "15": "15", "30": "30" },
  "countries": { "india": {} },
  "web_search_fallback": "site:foundit.in/job {{keywords_or}}"
}
```
