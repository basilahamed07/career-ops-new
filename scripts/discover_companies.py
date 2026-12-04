#!/usr/bin/env python3
"""
discover_companies.py — find companies that are hiring RIGHT NOW in each country, with their direct
careers-board link, and write them into companies/<country>.md.

How: it searches Google (via the Apify "Google Search Results Scraper") only inside hiring-system sites —
Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Workable, Personio, Teamtailor, Recruitee — for your
target roles + the country's cities. Every result is a live job on a company's own board, so every company
found is hiring and comes with its board URL (which scripts/scan_careers.py can then read for free).

    python scripts/discover_companies.py --plan                        # show queries + cost, spend nothing
    python scripts/discover_companies.py --country germany --country uk  # run for some countries
    python scripts/discover_companies.py --all                          # run for every country file in companies/
    python scripts/discover_companies.py --from-json results.json       # parse a saved Apify dataset (no cost)
    python scripts/discover_companies.py --scope all --country germany  # EVERY company hiring (any role)
                                                                        #   → companies/all/<country>.md

Scopes:  ai  (default) — companies with AI / ML / LLM / GenAI roles → companies/<country>.md
         all            — every company hiring in the country, any role → companies/all/<country>.md
                          (4 queries per country; the scanner still keeps only jobs matching your roles)

Cost: about $0.0045 per Google results page (Apify free tier) → 2 queries × 2 pages per country ≈ $0.018.
Needs APIFY_TOKEN for live runs. Existing rows you added by hand are kept; new companies are appended.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apify_keys as AK
import common as C  # noqa: E402

ACTOR = "apify~google-search-scraper"
START, END = "<!-- companies:start -->", "<!-- companies:end -->"

ATS_A = "(site:job-boards.greenhouse.io OR site:boards.greenhouse.io OR site:jobs.lever.co OR site:jobs.ashbyhq.com)"
ATS_B = ("(site:myworkdayjobs.com OR site:jobs.smartrecruiters.com OR site:apply.workable.com OR "
         "site:jobs.personio.de OR site:teamtailor.com OR site:recruitee.com)")
DEFAULT_ROLES = '("AI Engineer" OR "Machine Learning" OR "LLM" OR "GenAI")'


# ── per-country search places (also used to judge "is this job in the country?") ──
def places_for(country):
    """Read `search_places` and `location_keywords` from companies/<country>.md's json block."""
    p = C.path("companies", f"{country}.md")
    if not os.path.exists(p):
        sys.exit(f"No companies/{country}.md")
    cfg = C.json_block(p)
    return cfg["search_places"], cfg.get("location_keywords", [])


def roles_query():
    roles = C.target_roles()
    if not roles:
        return DEFAULT_ROLES
    words = [f'"{r}"' for r in roles] + ['"Machine Learning"']
    return "(" + " OR ".join(dict.fromkeys(words)) + ")"


def queries_for(country, scope="ai"):
    places, _ = places_for(country)
    if scope == "all":
        return [f"site:job-boards.greenhouse.io {places}", f"site:jobs.lever.co {places}",
                f"site:jobs.ashbyhq.com {places}", f"{ATS_B} {places}"]
    rq = roles_query()
    return [f"{ATS_A} {rq} {places}", f"{ATS_B} {rq} {places}"]


# ── parsing search results → companies ─────────────────────────────────
BOARD_RES = [
    ("Greenhouse", re.compile(r"^https?://(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/([\w-]+)(?:/jobs/\d+)?", re.I),
     lambda m: f"https://job-boards.greenhouse.io/{m.group(1)}"),
    ("Lever", re.compile(r"^https?://jobs\.((?:eu\.)?lever\.co)/([\w.-]+)", re.I),
     lambda m: f"https://jobs.{m.group(1)}/{m.group(2)}"),
    ("Ashby", re.compile(r"^https?://jobs\.ashbyhq\.com/([\w.%-]+)", re.I),
     lambda m: f"https://jobs.ashbyhq.com/{m.group(1)}"),
    ("Workday", re.compile(r"^https://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}(?:-[A-Za-z]{2})?/)?([\w-]+)"),
     lambda m: f"https://{m.group(1)}.{m.group(2)}.myworkdayjobs.com/{m.group(3)}"),
    ("SmartRecruiters", re.compile(r"^https?://(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)", re.I),
     lambda m: f"https://jobs.smartrecruiters.com/{m.group(1)}"),
    ("Workable", re.compile(r"^https?://apply\.workable\.com/([\w-]+)", re.I),
     lambda m: f"https://apply.workable.com/{m.group(1)}"),
    ("Personio", re.compile(r"^https?://([\w-]+)\.jobs\.personio\.(de|com)", re.I),
     lambda m: f"https://{m.group(1)}.jobs.personio.{m.group(2)}"),
    ("Teamtailor", re.compile(r"^https?://([\w-]+)\.teamtailor\.com", re.I),
     lambda m: f"https://{m.group(1)}.teamtailor.com"),
    ("Recruitee", re.compile(r"^https?://([\w-]+)\.recruitee\.com", re.I),
     lambda m: f"https://{m.group(1)}.recruitee.com"),
]
SKIP_SLUGS = {"embed", "jobs", "careers", "www", "api", "boards", "job-boards", "external", "en-us", "search",
              "support", "help", "app", "docs", "status", "blog", "career", "go", "info"}
GENERIC_SITE = re.compile(r"(external|career|jobs?|search|recruit|opportunit|global|^en$|^site)", re.I)


def board_of(url):
    for system, rx, make in BOARD_RES:
        m = rx.match(url or "")
        if m:
            slug = m.group(2) if system == "Lever" else m.group(1)   # Workday: the tenant name
            if system == "Workday" and len(slug) <= 3 and not GENERIC_SITE.search(m.group(3)):
                slug = m.group(3)                                      # "ag" + site "Airbus" → Airbus
            if slug.lower() in SKIP_SLUGS:
                return None
            return system, make(m), slug
    return None


def pretty_slug(slug):
    if len(slug) <= 4 and slug.isalpha():
        return slug.upper()                              # jci → JCI, amat → AMAT
    s = urllib.parse.unquote(slug)
    s = re.sub(r"\d+$", "", s)                      # addepar1 → addepar
    s = re.sub(r"[-_.]+", " ", s).strip()
    return " ".join(w.upper() if len(w) <= 3 and w.isalpha() and w.lower() in {"ai", "io", "hq"} else w.capitalize()
                    for w in s.split()) or slug


def company_and_role(system, title, slug):
    t = re.sub(r"\s+", " ", title or "").strip()
    m = re.match(r"^Job Application for (.+?) at (.+)$", t)            # Greenhouse
    if m:
        return m.group(2).strip(), m.group(1).strip()
    m = re.match(r"^(.+?) @ (.+)$", t)                                  # Ashby
    if m:
        return m.group(2).strip(), m.group(1).strip()
    if system in ("Lever", "Workable", "SmartRecruiters"):
        m = re.match(r"^(.+?) [-–|] (.+)$", t)                          # "Company - Role"
        if m and pretty_slug(slug).split()[0].lower() in m.group(1).lower():
            return m.group(1).strip(), m.group(2).strip()
    return pretty_slug(slug), re.sub(r"\s*[-–|]\s*(Careers?|Jobs?)\b.*$", "", t)


RELEVANT = re.compile(r"(?<![A-Za-z])(AI|ML|LLMs?|GenAI|Gen AI|NLP|MLOps|RAG|agentic|machine learning|deep learning|"
                      r"data scien\w*|computer vision|artificial intelligence|applied scientist|research engineer|"
                      r"prompt|inference|python|automation)(?![A-Za-z])", re.I)
GENERIC_TITLE = re.compile(r"^(careers?|jobs?|search for jobs|current openings|open positions|job search|"
                           r"working at .*|join us|home)\b", re.I)
TITLE_NOISE = re.compile(r"\s*[-–|]\s*(Myworkdayjobs\.com|Workday|Application|Careernet|Greenhouse|Lever|Ashby|"
                         r"Jobs?|Careers?)\s*$", re.I)


def clean_role(role, company):
    r = TITLE_NOISE.sub("", role or "").strip(" -–|")
    r = re.sub(rf"\s*[-–|]\s*{re.escape(company)}\s*$", "", r, flags=re.I).strip()
    if not r or r.lower() == company.lower() or GENERIC_TITLE.match(r):
        return ""
    return r


def url_words(url):
    return re.sub(r"[-_/+.%]+", " ", urllib.parse.unquote(url or ""))


def parse_results(items, loc_words, scope="ai"):
    """items: Apify dataset rows (each with organicResults). Returns {board_url: company dict}.
    Keeps a company only if the result is an AI/ML/automation-type role (title or snippet)."""
    found = {}
    for it in items:
        for r in it.get("organicResults") or []:
            b = board_of(r.get("url", ""))
            if not b:
                continue
            system, board, slug = b
            title, desc, url = r.get("title", ""), r.get("description", ""), r.get("url", "")
            company, role = company_and_role(system, title, slug)
            role = clean_role(role, company)
            if scope == "ai" and not RELEVANT.search(f"{role} {desc if not role else ''}") and not RELEVANT.search(role):
                continue
            in_country = C.location_matches(f"{title} {desc} {url_words(url)}", loc_words, allow_remote=False)
            c = found.setdefault(board.lower(), {"company": company, "system": system, "board": board,
                                         "roles": [], "in_country": False})
            c["in_country"] = c["in_country"] or in_country
            if role and len(c["roles"]) < 3 and role not in [x[0] for x in c["roles"]]:
                c["roles"].append((role[:70], url))
    if scope == "all":
        return {k: v for k, v in found.items() if v["roles"] or v["in_country"]}
    return {k: v for k, v in found.items() if v["roles"]}


def prune_global(per_country, threshold=6):
    """Boards that show up in many countries are usually global/remote listings. Keep them only where the
    job text confirms the country."""
    from collections import Counter
    counts = Counter(b for found in per_country.values() for b in found)
    for found in per_country.values():
        for b in [b for b, c in found.items() if counts[b] >= threshold and not c["in_country"]]:
            del found[b]
    return per_country


# ── writing companies/<country>.md ───────────────────────────────────────
def existing_rows(text):
    rows = {}
    block = text.split(START, 1)[1].split(END, 1)[0] if START in text else ""
    for line in block.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[2].startswith("http"):
            rows[cells[2]] = line.rstrip()
    return rows


ALL_HEADER = """# {name} — all companies hiring now (any role)

Every company found with an open job in this country on a hiring system (Greenhouse, Lever, Ashby, Workday,
SmartRecruiters, Workable, Personio, Teamtailor, Recruitee), whatever the role. The AI-focused list, local job
sites and visa page are in [`../{country}.md`](../{country}.md).

`scripts/scan_careers.py --country {country} --include-all` reads these boards too and keeps only jobs that match
your target roles. Refresh: `python scripts/discover_companies.py --scope all --country {country}`.

"""


def write_country(country, found, today, folder="companies"):
    p = C.path(folder, f"{country}.md")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        first = open(C.path("companies", f"{country}.md"), encoding="utf-8").readline()
        name = first.lstrip("# ").split(" — ")[0].strip() or country.title()
        with open(p, "w", encoding="utf-8") as f:
            f.write(ALL_HEADER.format(name=name, country=country))
    text = open(p, encoding="utf-8").read()
    old = existing_rows(text)
    ranked = sorted(found.values(), key=lambda c: (not c["in_country"], c["company"].lower()))
    new_lines = []
    for c in ranked:
        if c["board"] in old:
            continue
        roles = "<br>".join(f"[{r.replace('|', '/').replace('[', '(').replace(']', ')')}]({u})" for r, u in c["roles"])
        where = "✅" if c["in_country"] else "❔"
        new_lines.append(f"| {c['company'].replace('|', '/')} | {country} | {c['board']} | {c['system']} | {where} | {roles} | {today} |")
    header = ("| company | country | careers_url | system | in country? | open roles seen | found |\n"
              "|---|---|---|---|---|---|---|")
    body = "\n".join([header] + list(old.values()) + new_lines)
    note = (f"_Last refresh: {today} · {len(old) + len(new_lines)} companies · ✅ = the job text names a place in "
            f"this country · ❔ = mentioned the country but may be elsewhere (the scanner filters by location)._")
    section = f"{START}\n{note}\n\n{body}\n{END}"
    if START in text:
        text = text.split(START, 1)[0] + section + text.split(END, 1)[1]
    else:
        text = text.rstrip() + "\n\n## Companies hiring now (direct career boards)\n\n" + section + "\n"
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return len(new_lines), len(old)


# ── Apify run ────────────────────────────────────────────────────────────
def run_search(queries, token, pages=2):
    payload = {"queries": "\n".join(queries), "maxPagesPerQuery": pages, "quickDateRange": "m1",
               "saveHtmlToKeyValueStore": False}
    url = (f"https://api.apify.com/v2/acts/{ACTOR}/run-sync-get-dataset-items?"
           + urllib.parse.urlencode({"token": token, "timeout": 290, "maxTotalChargeUsd": "0.5"}))
    return json.loads(C.http(url, data=payload, timeout=300))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--country", action="append", default=[])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--plan", action="store_true", help="print queries and cost only")
    ap.add_argument("--from-json", help="parse a saved Apify dataset JSON instead of running a search")
    ap.add_argument("--pages", type=int, default=2)
    ap.add_argument("--scope", choices=["ai", "all"], default="ai")
    a = ap.parse_args()

    countries = a.country or sorted(f[:-3] for f in os.listdir(C.path("companies"))
                                    if f.endswith(".md") and not f.startswith(("_", "README")))
    if not (a.country or a.all or a.from_json or a.plan):
        sys.exit("Pass --country X (repeatable), --all, --plan or --from-json FILE.")
    today = dt.date.today().isoformat()
    folder = "companies" if a.scope == "ai" else os.path.join("companies", "all")

    if a.from_json:
        with open(a.from_json, encoding="utf-8") as f:
            items = json.load(f)
        by_country = {}
        for it in items:
            term = (it.get("searchQuery") or {}).get("term", "")
            for c in countries:
                places, _ = places_for(c)
                if places in term:
                    by_country.setdefault(c, []).append(it)
        per = {c: parse_results(rows, places_for(c)[1], a.scope) for c, rows in by_country.items()}
        for c, found in sorted(prune_global(per).items()):
            added, kept = write_country(c, found, today, folder)
            print(f"  {c:<12} +{added} new · {kept} kept")
        return

    queries = {c: queries_for(c, a.scope) for c in countries}
    n_pages = sum(len(q) for q in queries.values()) * a.pages
    print(f"{len(countries)} countries · {n_pages} result pages · ≈ ${n_pages * 0.0045:.2f}")
    if a.plan:
        for c, qs in queries.items():
            print(f"\n[{c}]\n  " + "\n  ".join(qs))
        return
    tokens = AK.load_tokens()
    if not tokens:
        sys.exit("Set APIFY_TOKENS or APIFY_TOKEN first.")
    items, _ = AK.call_with_rotation(
        lambda tok: run_search([q for qs in queries.values() for q in qs], tok, a.pages),
        tokens=tokens,
        on_log=print,
    )
    per = {}
    for c in countries:
        places, loc = places_for(c)
        rows = [it for it in items if places in (it.get("searchQuery") or {}).get("term", "")]
        per[c] = parse_results(rows, loc, a.scope)
    for c, found in sorted(prune_global(per).items()):
        added, kept = write_country(c, found, today, folder)
        print(f"  {c:<12} +{added} new · {kept} kept")


if __name__ == "__main__":
    main()
