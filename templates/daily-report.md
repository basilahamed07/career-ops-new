# Daily report format

```
## <Country> jobs — <Day, DD Mon YYYY>
Window: <posted since …> · Sources: <list> · Cost: $<x.xx> / $<cap>

Found <N> → after gates <N> → shown <N>
Dropped: seen <n> · too senior <n> · wrong role <n> · not in country <n> · no sponsorship <n> · other <n>

### ✅ Apply (score 4.0+)
<job cards, best first>

### 🤔 Maybe (3.0–3.9)
- <score> · <Title> — <Company> · <one reason> · <URL>

### 📉 Low match (below 3.0, only to reach 20 shown)
- <score> · <Title> — <Company> · <main gap> · <URL>

### 🚩 Suspicious (not shown above)
- <Company> — <reason>

### ⚠️ Source problems
- <source> — <what failed>   (omit section if none)

Next step: reply "check #<n>" for a deep check, or "tailor CV for #<n>".
```

## JSON file (saved next to the report as `reports/daily/<YYYY-MM-DD>-<country>.json`)

Same content as the report, machine-readable. Only jobs you show. `url` and `source` copied exactly from the
run/shortlist data. `bucket` is `apply` (4.0+), `maybe` (3.0–3.9) or `low` (below 3.0). Show 20–30 jobs in total. Unknown text fields: `""`; lists: `[]`.

```json
{"date": "YYYY-MM-DD", "country": "<country>", "found": 0, "shown": 0, "cost_usd": 0.0,
 "jobs": [{"rank": 1, "bucket": "apply", "score": 4.2, "title": "", "company": "", "location": "",
           "job_type": "", "salary": "", "visa": "", "match": "", "gaps": "", "flags": [],
           "url": "https://...", "source": ""}],
 "suspicious": [{"company": "", "reason": ""}],
 "problems": ["<source> — <what failed>"]}
```
