# 7-day search window + "already checked" memory + ML title words — short design

Date: 2026-11-26 · Status: built (the user asked to pick the best option and implement it)

**Why:** the user wants every search to cover the past week, not only yesterday. The rule-based role filter
was also found to drop real AI-type titles ("Machine Learning Engineer", "ML Engineer", "MLOps Engineer").

**Goals:** one global setting for the look-back window; each job is deep-checked by the AI only once;
the backlog of good-but-unchecked jobs gets worked through instead of lost; ML titles kept.
**Non-goals:** no AI in the role filter yet; no change to scoring rules or sources.
**Anti-goals:** Claude re-checking the same jobs every day (cost); the Apify cost cap being exceeded.

## Approaches
| | Idea | Trade-off | Decision |
|---|---|---|---|
| **1** | **Global `search_window_days: 7` + memory of AI-checked jobs (30 days) + top 50** | More jobs read daily; each checked once; backlog drains | **Picked** |
| 2 | Keep 1 day, add a Sunday 7-day catch-up | Less load, but still misses jobs during the week | Not picked |
| 3 | 7 days without memory | Re-checks the same jobs daily (waste) | Dropped |

## What was built
- `config/profile.yml → search_window_days: 7`. `common.window_days()` uses it for every country and
  source (careers, boards, boards_more, Apify); blank → the country's 1-day / Monday 3-day window.
- `data/evaluated.jsonl`: one line per job the AI deep-checked (url, date, country, title, company).
  `prescore.py` drops those (reason `checked`) for 30 days. `run_daily.sh` runs
  `prescore.py --mark-checked` after a successful Claude step.
- `prescore.py --top` default 50 (env `PRESCORE_TOP`); `run_daily.sh` passes `${PRESCORE_TOP:-50}`.
- Title keywords added: Machine Learning, ML, MLOps, Deep Learning (not Data Scientist / Data Engineer).
- Tests: `tests/test_window_checked.py`.

## Calls made by Claude (the user can change them)
- 30 days of memory; top 50; the 4 ML words. Data Scientist / Data Engineer left out as further from the
  AI/LLM target roles.
- Apify uses the same 7-day window; the existing `cost_cap_usd_per_run` still caps spend.
