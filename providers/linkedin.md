# Provider: LinkedIn (public job search)

Works for every country. No login needed. `keywords` accepts LinkedIn boolean search (`OR`).
Apply links often go to the employer's site or LinkedIn Easy Apply — both work from abroad.

```json
{
  "id": "linkedin",
  "board": "linkedin.com/jobs",
  "actor": "valig/linkedin-jobs-scraper",
  "store_url": "https://apify.com/valig/linkedin-jobs-scraper",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.001,
  "per_result_usd": 0.0004,
  "max_items": 60,
  "per_keyword_runs": false,
  "input": {
    "keywords": "{{keywords_or}}",
    "datePosted": "{{days_enum}}",
    "limit": "{{max_items}}"
  },
  "days_map": {
    "1": "r86400",
    "7": "r604800",
    "30": "r2592000"
  },
  "countries": {
    "singapore": {
      "location": "Singapore"
    },
    "india": {
      "location": "India"
    },
    "uae": {
      "location": "United Arab Emirates"
    },
    "germany": {
      "location": "Germany"
    },
    "uk": {
      "location": "United Kingdom"
    },
    "usa": {
      "location": "United States"
    },
    "canada": {
      "location": "Canada"
    },
    "australia": {
      "location": "Australia"
    },
    "netherlands": {
      "location": "Netherlands"
    },
    "ireland": {
      "location": "Ireland"
    },
    "sweden": {
      "location": "Sweden"
    },
    "luxembourg": {
      "location": "Luxembourg"
    },
    "france": {
      "location": "France"
    },
    "spain": {
      "location": "Spain"
    },
    "portugal": {
      "location": "Portugal"
    },
    "poland": {
      "location": "Poland"
    },
    "italy": {
      "location": "Italy"
    },
    "switzerland": {
      "location": "Switzerland"
    },
    "japan": {
      "location": "Japan"
    },
    "saudi": {
      "location": "Saudi Arabia"
    }
  },
  "web_search_fallback": "site:linkedin.com/jobs/view {{keywords_or}} <country>"
}
```
