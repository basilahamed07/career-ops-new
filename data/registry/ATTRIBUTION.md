# Attribution

Employer list from career-ops (github.com/career-ops-hq/career-ops), CC BY 4.0.

- Source: the employer registry in the career-ops repository, `employers/boards/<ats>/*.ndjson`
- Commit: `0a5af57a4eef3e1cff5c0ea1df85f74c24f09717` (https://github.com/career-ops-hq/career-ops/tree/0a5af57a4eef3e1cff5c0ea1df85f74c24f09717/employers)
- Licence: Creative Commons Attribution 4.0 International (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/
- Licensor and database maker (as named in the registry's LICENSE): Santiago Fernández de Valderrama.
  Contributors are credited in the registry's CHANGELOG.md.
- Imported: 2026-11-25 · 42801 companies (34979 on hiring systems this kit can read today)

## Changes made to the data

- Only these fields are kept: `name`, `ats`, `careers_url`, `website`, `source`, `added`.
- Rows the registry marks as retired are left out.
- A `readable` field is added by this kit (true when the kit can read that hiring system).
- Countries are worked out by this kit from each company's open jobs (`scripts/sort_registry.py`);
  they are not part of the registry.

The career-ops name is used here only to credit the source. This kit is not affiliated with it.
