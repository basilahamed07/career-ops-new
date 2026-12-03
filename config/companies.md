# Company watchlist — career pages read directly (free)

`scripts/scan_careers.py` reads each company's own job board through its hiring system (ATS).

- **country**: a country file name (`singapore`, `india`, `uae`, `germany`, `uk`, `usa`) or `any`
- **careers_url**: the company's ATS board URL. Leave it empty and the agent fills it in
  (`modes/find-careers.md`), or run `python scripts/scan_careers.py --discover <careers page>`.

Supported URL shapes:

| ATS | Example URL |
|-----|-------------|
| Greenhouse | `https://job-boards.greenhouse.io/<slug>` |
| Lever | `https://jobs.lever.co/<slug>` (or `jobs.eu.lever.co`) |
| Ashby | `https://jobs.ashbyhq.com/<slug>` |
| Workday | `https://<tenant>.wd5.myworkdayjobs.com/<site>` |
| SmartRecruiters | `https://jobs.smartrecruiters.com/<slug>` |
| Workable | `https://apply.workable.com/<slug>` |
| Recruitee | `https://<slug>.recruitee.com` |
| Teamtailor | `https://<slug>.teamtailor.com` |
| Personio | `https://<slug>.jobs.personio.de` |
| BambooHR | `https://<slug>.bamboohr.com` |

## Companies

| company | country | careers_url |
|---------|---------|-------------|
| Sarvam AI | india | |
| Krutrim | india | |
| Fractal Analytics | india | |
| Juspay | india | |
| Postman | india | |
| Freshworks | india | |
| Grab | singapore | |
| Sea / Shopee | singapore | |
| DBS | singapore | |
| Careem | uae | |
| G42 | uae | |
| Talabat | uae | |
