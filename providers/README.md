# Providers — one file per job board

A provider file tells the agent (or `scripts/run_apify.py`) **which Apify scraper
to run for one job board, with what input, at what cost.**
It is the same idea as career-ops' `providers/*.mjs`, but as a config file
instead of code, so it works in any chat or IDE.

## File shape

Each `providers/<id>.md` has a short note plus ONE ```json block:

| Key | Meaning |
|-----|---------|
| `id` | short name used in country files |
| `board` | the website it reads |
| `actor` | Apify actor `username/name` |
| `start_fee_usd`, `per_result_usd` | free-tier prices (checked on the date in `prices_checked`) |
| `max_items` | default cap on results per run (total, across keywords) |
| `per_keyword_runs` | `true` → the actor takes ONE keyword, so it is run once per keyword (start fee × keywords) |
| `input` | input template — placeholders are filled at run time (table below) |
| `days_map` | if the board only accepts fixed day values: `{ "<days>": "<value>" }` — use the smallest key ≥ the run window |
| `countries` | per-country input values merged on top of `input` |
| `web_search_fallback` | query to use when Apify is not available |

## Placeholders

| Placeholder | Becomes |
|-------------|---------|
| `{{keyword}}` | one target role (per_keyword_runs) or the first role |
| `{{keywords_list}}` | JSON list of target roles |
| `{{keywords_or}}` | `"AI Engineer" OR "LLM Engineer" …` |
| `{{keywords_csv}}` | `AI Engineer, LLM Engineer, …` |
| `{{keywords_json_string}}` | the list encoded as a string: `"[\"AI Engineer\",\"LLM Engineer\"]"` |
| `{{days}}` | run window in days (integer) |
| `{{days_enum}}` | `days_map` value for the run window |
| `{{from_date}}` | today minus the window, `YYYY-MM-DD` |
| `{{max_items}}` | the result cap (integer) — divided by keyword count when `per_keyword_runs` |
| `{{my_years}}` | candidate years, computed from the resume at run time |

## Normalised job (what every provider's output is turned into)

```
title, company, location, url, posted_at, salary_text, years_text, job_type, description, source
```

`url` is required and is the dedupe key. Drop any row without it.

## Adding a board

1. Search the Apify Store for the board. Prefer: most monthly users, rating ≥ 4.5, pay-per-result, recently updated.
2. Open its input schema (`fetch-actor-details` → inputSchema). Copy only the fields you need.
3. Copy `_template.md` to `<id>.md`, fill it in, and add the id to a country file's `sources`.
4. Do one small test run (`max_items` 5) before scheduling.

Prices change. Re-check `start_fee_usd` / `per_result_usd` every couple of months.
