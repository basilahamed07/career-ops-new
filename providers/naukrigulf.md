# Provider: Naukrigulf

Gulf sister site of Naukri. `experienceYears` keeps only jobs whose required range includes
the candidate's years (computed from the resume at run time) — this cuts cost.

```json
{
  "id": "naukrigulf",
  "board": "naukrigulf.com",
  "actor": "blackfalcondata/naukrigulf-scraper",
  "store_url": "https://apify.com/blackfalcondata/naukrigulf-scraper",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.005,
  "per_result_usd": 0.001,
  "max_items": 50,
  "per_keyword_runs": false,
  "input": {
    "mode": "search",
    "query": "{{keywords_csv}}",
    "datePosted": "{{days_enum}}",
    "experienceYears": "{{my_years}}",
    "sortBy": "date",
    "maxResults": "{{max_items}}",
    "includeDetails": true
  },
  "days_map": { "1": 1, "3": 3, "7": 7, "15": 15 },
  "countries": { "uae": { "location": "uae" } },
  "web_search_fallback": "site:naukrigulf.com {{keywords_or}} uae"
}
```
