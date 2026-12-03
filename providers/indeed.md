# Provider: Indeed

Works for every country Indeed runs in (country code below). Very cheap.

```json
{
  "id": "indeed",
  "board": "indeed.com (country sites)",
  "actor": "valig/indeed-jobs-scraper",
  "store_url": "https://apify.com/valig/indeed-jobs-scraper",
  "prices_checked": "2026-11-11",
  "start_fee_usd": 0.001,
  "per_result_usd": 0.0001,
  "max_items": 60,
  "per_keyword_runs": false,
  "input": {
    "title": "{{keywords_or}}",
    "datePosted": "{{days_enum}}",
    "limit": "{{max_items}}"
  },
  "days_map": {
    "1": "1",
    "3": "3",
    "7": "7",
    "14": "14"
  },
  "countries": {
    "singapore": {
      "country": "sg",
      "location": "Singapore"
    },
    "india": {
      "country": "in"
    },
    "uae": {
      "country": "ae"
    },
    "germany": {
      "country": "de"
    },
    "uk": {
      "country": "uk"
    },
    "usa": {
      "country": "us"
    },
    "canada": {
      "country": "ca"
    },
    "australia": {
      "country": "au"
    },
    "netherlands": {
      "country": "nl"
    },
    "ireland": {
      "country": "ie"
    },
    "sweden": {
      "country": "se"
    },
    "luxembourg": {
      "country": "lu"
    },
    "france": {
      "country": "fr"
    },
    "spain": {
      "country": "es"
    },
    "portugal": {
      "country": "pt"
    },
    "poland": {
      "country": "pl"
    },
    "italy": {
      "country": "it"
    },
    "switzerland": {
      "country": "ch"
    },
    "japan": {
      "country": "jp"
    },
    "saudi": {
      "country": "sa"
    }
  },
  "web_search_fallback": "site:indeed.com {{keywords_or}} <country>"
}
```
