# United States — where to find jobs

**Visa difficulty for a non-EU AI engineer:** C (Harder — lottery, strict quotas or local-language market)
**Why here:** Highest AI salaries but hardest entry from abroad (H-1B lottery). Best route is often joining a US company's India office, then transferring.
**Main work route:** H-1B (employer petition, annual lottery), L-1 (internal transfer), O-1 (extraordinary ability) — official: https://www.uscis.gov/working-in-the-united-states

```json
{
  "country": "usa",
  "search_places": "(\"San Francisco\" OR \"New York\" OR Seattle OR \"United States\")",
  "location_keywords": [
    "United States",
    "USA",
    "US",
    "San Francisco",
    "New York",
    "Seattle",
    "Austin",
    "Boston",
    "Mountain View",
    "Palo Alto"
  ]
}
```

## Job sites for United States

| Site | Link |
|---|---|
| LinkedIn Jobs | https://www.linkedin.com/jobs/search/?location=United%20States |
| Indeed | https://www.indeed.com |
| Wellfound (startups) | https://wellfound.com |
| Y Combinator — Work at a Startup | https://www.workatastartup.com |
| Built In | https://builtin.com/jobs |
| Dice (tech) | https://www.dice.com |

## Companies hiring now (direct career boards)

Found by `scripts/discover_companies.py` (search inside hiring-system sites for AI / ML / LLM roles posted in
the last month). `careers_url` is the company's own job board — `scripts/scan_careers.py --country usa` reads
all of them for free. Refresh the list any time with `python scripts/discover_companies.py --country usa`.

<!-- companies:start -->
_Last refresh: 2026-11-17 · 17 companies · ✅ = the job text names a place in this country · ❔ = mentioned the country but may be elsewhere (the scanner filters by location)._

| company | country | careers_url | system | in country? | open roles seen | found |
|---|---|---|---|---|---|---|
| Acjobsite | usa | https://hpe.wd5.myworkdayjobs.com/ACJobSite | Workday | ✅ | [AI and Machine Learning Engineer III](https://hpe.wd5.myworkdayjobs.com/en-US/ACJobSite/job/AI-and-Machine-Learning-Engineer-III_1217962) | 2026-11-17 |
| AssemblyAI | usa | https://job-boards.greenhouse.io/assemblyai | Greenhouse | ✅ | [Applied AI Engineer](https://job-boards.greenhouse.io/assemblyai/jobs/4752669005) | 2026-11-17 |
| Capitalone | usa | https://capitalone.wd12.myworkdayjobs.com/Capital_One | Workday | ✅ | [Machine Learning Engineer 5 (Senior Manager, IC)](https://capitalone.wd12.myworkdayjobs.com/en-US/Capital_One/job/Machine-Learning-Engineer-5--Senior-Manager--IC-_R1004465-1)<br>[AI Engineer 4 (AI Safety and Multimodal)](https://capitalone.wd12.myworkdayjobs.com/en-US/Capital_One/job/AI-Engineer-4--AI-Safety-and-Multimodal-_R1005218-1) | 2026-11-17 |
| Checkr | usa | https://job-boards.greenhouse.io/checkr | Greenhouse | ✅ | [Senior Machine Learning Engineer](https://job-boards.greenhouse.io/checkr/jobs/8369164) | 2026-11-17 |
| Clay Labs | usa | https://jobs.ashbyhq.com/claylabs | Ashby | ✅ | [Machine Learning Engineer](https://jobs.ashbyhq.com/claylabs/f8d2a754-8ac4-4ba8-9c36-ed56184132a7) | 2026-11-17 |
| Databricks | usa | https://job-boards.greenhouse.io/databricks | Greenhouse | ✅ | [Staff Machine Learning Engineer, CustomerLake (ML/LLM)](https://job-boards.greenhouse.io/databricks/jobs/8923831002) | 2026-11-17 |
| Fico | usa | https://fico.wd1.myworkdayjobs.com/External | Workday | ✅ | [Software Engineer - LLM Applications (Python, Java)](https://fico.wd1.myworkdayjobs.com/en-US/External/job/Applied-AI-Engineer_32367) | 2026-11-17 |
| Fieldwire | usa | https://job-boards.greenhouse.io/fieldwire | Greenhouse | ✅ | [Mid-Level AI & Machine Learning Engineer](https://job-boards.greenhouse.io/fieldwire/jobs/8886697002) | 2026-11-17 |
| Glean | usa | https://job-boards.greenhouse.io/gleanwork | Greenhouse | ✅ | [AI Engineer - Data and Evals](http://job-boards.greenhouse.io/gleanwork/jobs/4746908005)<br>[AI Engineer - Quality and Post-Training](http://job-boards.greenhouse.io/gleanwork/jobs/4746915005) | 2026-11-17 |
| Gskcareers | usa | https://gsk.wd5.myworkdayjobs.com/GSKCareers | Workday | ✅ | [AI/ML Engineer - this page](https://gsk.wd5.myworkdayjobs.com/en-US/GSKCareers/job/USA---California---San-Francisco/AI-ML-Engineer_450418) | 2026-11-17 |
| Guidehouse | usa | https://guidehouse.wd1.myworkdayjobs.com/External | Workday | ✅ | [AI Engineer](https://guidehouse.wd1.myworkdayjobs.com/en-US/External/job/AI-Engineer_45605) | 2026-11-17 |
| Guidewire | usa | https://guidewire.wd5.myworkdayjobs.com/external | Workday | ✅ | [Senior AI Machine learning Engineer](https://guidewire.wd5.myworkdayjobs.com/en-US/external/job/Senior-Machine-learning-Engineer_JR_15324) | 2026-11-17 |
| Gusto | usa | https://job-boards.greenhouse.io/gusto | Greenhouse | ✅ | [Staff Machine Learning Engineer - Risk](https://job-boards.greenhouse.io/gusto/jobs/7168696) | 2026-11-17 |
| Roche | usa | https://roche.wd3.myworkdayjobs.com/ROG-A2O-GENE | Workday | ✅ | [Senior AI Engineer](https://roche.wd3.myworkdayjobs.com/ROG-A2O-GENE/job/South-San-Francisco/Senior-AI-Engineer_202611-128780) | 2026-11-17 |
| Thomsonreuters | usa | https://thomsonreuters.wd5.myworkdayjobs.com/External_Career_Site | Workday | ✅ | [Senior Machine Learning Engineer – NLP/LLM](https://thomsonreuters.wd5.myworkdayjobs.com/en-US/External_Career_Site/job/Senior-Machine-Learning-Engineer---NLP-LLM_JREQ204148-2)<br>[Legal AI Engineer, Strategic Accounts - Mid Law](https://thomsonreuters.wd5.myworkdayjobs.com/en-US/External_Career_Site/job/United-States-of-America-Eagan-Minnesota/Legal-AI-Engineer--Strategic-Accounts---Mid-Law_JREQ205322) | 2026-11-17 |
| Toast | usa | https://job-boards.greenhouse.io/toast | Greenhouse | ✅ | [Principal Machine Learning Engineer, Vision AI](https://job-boards.greenhouse.io/toast/jobs/8368740) | 2026-11-17 |
| Unify | usa | https://jobs.ashbyhq.com/unify | Ashby | ✅ | [Applied AI Engineer](https://jobs.ashbyhq.com/unify/cf6a04a0-dd94-4345-aef2-168f38b50ae1) | 2026-11-17 |
<!-- companies:end -->
