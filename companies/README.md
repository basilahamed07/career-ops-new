# Companies hiring now — 20 countries

Built on 2026-11-17 by scraping Google **inside company hiring systems** (Greenhouse, Lever, Ashby, Workday,
SmartRecruiters, Workable, Personio, Teamtailor, Recruitee) for AI / ML / LLM / GenAI roles posted in the last
month. Every company listed had a matching open role, and every `careers_url` is that company's own job board.

- ✅ = the job text named a place in that country · ❔ = it mentioned the country but may be based elsewhere
  (the scanner checks each job's real location when it runs).
- Each file also lists the **main local job sites** and the **official visa page** for that country.

## Two lists per country (kept separate)

- **AI/ML list** — `companies/<country>.md`: companies with AI / ML / LLM / GenAI roles open now.
- **All companies** — `companies/all/<country>.md`: every company found with **any** open job in that country
  (771 in total). Use it to spot employers who hire in that country at all; the scanner (`--include-all`)
  still shows you only jobs that match your target roles.

## The 20 countries, easiest visa route first

| Country | Visa route difficulty* | AI/ML companies | All companies (any role) | Main work route | Official page |
|---|---|---|---|---|---|
| Germany | 🟢 easier | [14 companies](./germany.md) (4 ✅) | [40 companies](./all/germany.md) (36 ✅) | EU Blue Card | https://www.make-it-in-germany.com/en/visa-residence/types/eu-blue-card |
| Ireland | 🟢 easier | [11 companies](./ireland.md) (4 ✅) | [40 companies](./all/ireland.md) (29 ✅) | Critical Skills Employment Permit (ICT/AI roles listed) | https://enterprise.gov.ie/en/what-we-do/workplace-and-skills/employment-permits/ |
| Netherlands | 🟢 easier | [16 companies](./netherlands.md) (4 ✅) | [35 companies](./all/netherlands.md) (34 ✅) | Highly Skilled Migrant permit | https://ind.nl/en/public-register-recognised-sponsors |
| Poland | 🟢 easier | [16 companies](./poland.md) (7 ✅) | [36 companies](./all/poland.md) (34 ✅) | Work permit or EU Blue Card (Office for Foreigners) | https://www.gov.pl/web/udsc-en |
| Saudi Arabia | 🟢 easier | [13 companies](./saudi.md) (13 ✅) | [41 companies](./all/saudi.md) (24 ✅) | Employer-sponsored work visa (Qiwa / MHRSD) | https://qiwa.sa/en |
| Singapore | 🟢 easier | [12 companies](./singapore.md) (10 ✅) | [47 companies](./all/singapore.md) (37 ✅) | Employment Pass (EP) | https://www.mom.gov.sg/passes-and-permits/employment-pass |
| UAE | 🟢 easier | [15 companies](./uae.md) (10 ✅) | [32 companies](./all/uae.md) (31 ✅) | Employer-sponsored work permit + residence visa (MOHRE) | https://www.mohre.gov.ae |
| Australia | 🟡 medium | [15 companies](./australia.md) (6 ✅) | [43 companies](./all/australia.md) (38 ✅) | Employer-sponsored Skills in Demand visa (subclass 482) | https://immi.homeaffairs.gov.au |
| Canada | 🟡 medium | [19 companies](./canada.md) (6 ✅) | [36 companies](./all/canada.md) (34 ✅) | Express Entry (points-based PR) or employer work permit | https://www.canada.ca/en/immigration-refugees-citizenship/services/immigrate-canada/express-entry.html |
| France | 🟡 medium | [16 companies](./france.md) (11 ✅) | [48 companies](./all/france.md) (35 ✅) | Talent Passport (passeport talent) | https://france-visas.gouv.fr |
| Japan | 🟡 medium | [13 companies](./japan.md) (0 ✅) | [45 companies](./all/japan.md) (38 ✅) | Engineer/Specialist in Humanities visa (employer sponsors) | https://www.isa.go.jp/en/index.html |
| Luxembourg | 🟡 medium | [12 companies](./luxembourg.md) (12 ✅) | [26 companies](./all/luxembourg.md) (22 ✅) | EU Blue Card / highly qualified worker | https://guichet.public.lu/en/citoyens/immigration/plus-3-mois/ressortissant-tiers/salarie-hautement-qualifie.html |
| Portugal | 🟡 medium | [18 companies](./portugal.md) (4 ✅) | [36 companies](./all/portugal.md) (30 ✅) | Tech Visa (certified companies), highly qualified activity visa or EU Blue Card (AIMA) | https://aima.gov.pt |
| Spain | 🟡 medium | [18 companies](./spain.md) (6 ✅) | [42 companies](./all/spain.md) (34 ✅) | Highly qualified professional visa (Startup/Entrepreneurs Law) or EU Blue Card | https://www.inclusion.gob.es |
| Sweden | 🟡 medium | [12 companies](./sweden.md) (2 ✅) | [30 companies](./all/sweden.md) (22 ✅) | Work permit or EU Blue Card via Migrationsverket | https://www.migrationsverket.se/English/Private-individuals/Working-in-Sweden.html |
| United Kingdom | 🟡 medium | [19 companies](./uk.md) (13 ✅) | [42 companies](./all/uk.md) (35 ✅) | Skilled Worker visa | https://www.gov.uk/skilled-worker-visa |
| India | 🏠 home | [19 companies](./india.md) (11 ✅) | [41 companies](./all/india.md) (29 ✅) | No visa needed for Indian citizens | https://www.india.gov.in |
| Italy | 🔴 harder | [15 companies](./italy.md) (2 ✅) | [39 companies](./all/italy.md) (31 ✅) | EU Blue Card (outside the annual quota system) | https://integrazionemigranti.gov.it |
| Switzerland | 🔴 harder | [14 companies](./switzerland.md) (4 ✅) | [36 companies](./all/switzerland.md) (26 ✅) | Non-EU permits are quota-limited | https://www.sem.admin.ch/sem/en/home/themen/arbeit/nicht-eu_efta-angehoerige.html |
| United States | 🔴 harder | [17 companies](./usa.md) (17 ✅) | [36 companies](./all/usa.md) (36 ✅) | H-1B (employer petition, annual lottery), L-1 (internal transfer), O-1 (extraordinary ability) | https://www.uscis.gov/working-in-the-united-states |

\* For a non-EU AI engineer with ~2–3 years of experience. A rough guide, not legal advice — rules change; always check the official page.

## Use it

```bash
python scripts/scan_careers.py --country germany        # read every board in companies/germany.md (free)
python scripts/discover_companies.py --country germany  # refresh the list (≈ $0.02 Apify)
python scripts/discover_companies.py --plan             # see all queries + cost, no spend
python scripts/discover_companies.py --scope all --country germany   # refresh the all-companies list (≈ $0.04)
python scripts/scan_careers.py --country germany --include-all        # scan both lists
```

Or ask your agent: **"Scan career pages for Netherlands"** · **"Refresh the company list for Canada"**.

Add your own companies in `config/companies.md` — they're scanned too. Aggregators/agencies (e.g. job re-posters)
can appear in the lists; skip them if you see them.
