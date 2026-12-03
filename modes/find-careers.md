# Mode: find-careers — fill in company career-page URLs

> Don't know which companies to add? `companies/<country>.md` already lists companies hiring AI/ML roles
> now, with their boards. Refresh it with `python scripts/discover_companies.py --country <country>`.

Use when `config/companies.md` has a company with an empty `careers_url`, or the user says
"add <company> to my watchlist".

For each company:

1. Web-search: `<company> careers jobs`. Open the company's own careers page (not a job board).
2. Look for the hiring system behind it. The page or its "View jobs" / "Open roles" link usually goes to one of:
   `job-boards.greenhouse.io/…`, `jobs.lever.co/…`, `jobs.ashbyhq.com/…`, `….myworkdayjobs.com/…`,
   `jobs.smartrecruiters.com/…`, `apply.workable.com/…`, `….recruitee.com`, `….teamtailor.com`,
   `….jobs.personio.de`, `….bamboohr.com`.
   - With a terminal: `python scripts/scan_careers.py --discover <careers page URL>` finds it automatically.
   - Also try a web search: `site:job-boards.greenhouse.io <company>` (repeat for lever.co, ashbyhq.com, myworkdayjobs.com).
3. Confirm the board belongs to THIS company (same name/logo, not a namesake), then write the board URL into the table.
4. If the company uses a system not listed (for example its own site, Oracle, SuccessFactors, iCIMS, Taleo),
   write the careers page URL anyway and add `(manual)` after the company name. The daily search then checks it
   by web search instead of the scanner.
5. Show the user the rows you changed.

Never guess a URL. A wrong slug returns another company's jobs.
