# Provider: Reed (UK)

The UK's largest job board. It has a built-in **visa sponsorship** filter — on by default here,
because an overseas applicant needs a sponsor. Set it to `false` for a wider (riskier) search.

```json
{
  "id": "reed",
  "board": "reed.co.uk",
  "actor": "scrapersdelight/reed-jobs-scraper",
  "store_url": "https://apify.com/scrapersdelight/reed-jobs-scraper",
  "prices_checked": "2026-11-17",
  "start_fee_usd": 0.0,
  "per_result_usd": 0.0005,
  "max_items": 60,
  "per_keyword_runs": true,
  "input": {
    "keywords": "{{keyword}}",
    "datePosted": "{{days_enum}}",
    "visaSponsorship": true,
    "hideTrainingJobs": true,
    "hideSurveyJobs": true,
    "fetchDetails": true,
    "maxItems": "{{max_items}}"
  },
  "days_map": { "1": "today", "3": "lastthreedays", "7": "lastweek", "14": "lasttwoweeks" },
  "countries": { "uk": {} },
  "web_search_fallback": "site:reed.co.uk/jobs {{keywords_or}} visa sponsorship"
}
```
