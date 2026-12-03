# Mode: interview-prep — get ready for one interview

Input: company + role (+ the interview type if known: recruiter screen, technical, system design, behavioural,
hiring manager). Reuse the deep-check report in `reports/` if one exists.

1. **Company brief (≤ 5 lookups):** what they sell, size, recent news, tech stack clues, interview process
   (Glassdoor / Blind / company blog). Label anything unverified.
2. **Role map:** the job's top 5 requirements → which resume line proves each (from Block B).
3. **Stories:** pick 6–8 STAR+R stories from `data/story-bank.md` that cover those requirements; add missing
   ones from the resume (mark `source: resume`). Write each in ≤ 6 lines.
4. **Likely questions** for this interview type:
   - recruiter: salary expectation (from `salary_floor`, as a range in the country format), visa route,
     notice period, why this country, why now
   - technical (AI/LLM roles): RAG design, evaluation of LLM output, agents and tool calling, prompt injection
     and safety, cost/latency trade-offs, Python and API design — tailored to the job's stack
   - behavioural: conflict, failure, ownership, learning fast
5. **Your weak spots:** the ❌ / ⚠️ gaps from Block B, each with an honest 2-sentence answer.
6. **Questions to ask them:** 5, specific to the team and role (not answerable from their website).
7. **Logistics for overseas roles:** time-zone check for the interview slot, visa sponsorship confirmation
   question, relocation support question.

Save to `reports/interview-<company>-<role>.md`. After the interview, add what was asked to the same file
(it helps the next one) and update the tracker: `python scripts/tracker.py set <url> --status interview`.
