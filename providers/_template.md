# Provider: <Board name>

What it reads, and anything special (login walls, apply restrictions).

```json
{
  "id": "board-id",
  "board": "example.com",
  "actor": "username/actor-name",
  "store_url": "https://apify.com/username/actor-name",
  "prices_checked": "YYYY-MM-DD",
  "start_fee_usd": 0.0,
  "per_result_usd": 0.0,
  "max_items": 40,
  "per_keyword_runs": false,
  "input": {
    "query": "{{keywords_csv}}",
    "maxResults": "{{max_items}}"
  },
  "days_map": {},
  "countries": {
    "countryname": { "location": "City or country value the actor expects" }
  },
  "web_search_fallback": "site:example.com {{keywords_or}} <country>"
}
```
