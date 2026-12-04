#!/usr/bin/env python3
"""
scan_careers.py — read jobs DIRECTLY from company career pages (no Apify, no cost).

Most companies host their careers page on a hiring system (ATS) that has a free,
public job API. This script detects the ATS from the careers URL and reads it.

Supported (20 + generic): Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Workable, Recruitee,
                Teamtailor, Personio, BambooHR (scripts/scan_careers.py) and Breezy, Pinpoint, Rippling,
                Gem, Eightfold, Oracle Recruiting, Freshteam, Jobscore, JazzHR, Jobvite (scripts/ats_extra.py).
                Anything else: the generic reader finds schema.org JobPosting data on the page.

Company lists: config/companies.md (yours) + companies/<country>.md (AI-focused, discovered)
               + companies/all/<country>.md (every hiring company) with --include-all
               + the big sorted company list with --registry: data/registry/by-country/<country>.txt
                 and data/registry/by-country/_unknown.txt (companies whose country isn't known).

Companies are read in parallel (scripts/pool.py), with a limit per hiring-system host on every request.
Settings (all optional, read from the environment):
    CAREERS_SCAN_MINUTES=20   time budget per scan; when it's up, what was found is kept
    PARALLEL_SHARE=1          countries running at once (host limits are divided by it); --share N wins
    REGISTRY_WORKERS=24       threads
    SKIP_REGISTRY=1           ignore --registry
The _unknown list is read once per day: the first country saves data/runs/<date>-unknown-raw.json
(under a lock), the others reuse it and only filter by their own locations.

Examples:
    python scripts/scan_careers.py --country singapore            # watchlist for one country
    python scripts/scan_careers.py --country uae --days 7
    python scripts/scan_careers.py --company "Careem"             # one company, any country
    python scripts/scan_careers.py --detect https://jobs.lever.co/acme   # which ATS is this?
    python scripts/scan_careers.py --discover https://www.acme.com/careers  # find the ATS behind a page
    python scripts/scan_careers.py --country germany --registry --share 3   # daily run: + big company list

Output: data/runs/<date>-careers-<country>.json  (same job shape as run_apify.py)
"""
import argparse
import contextlib
import datetime as dt
import importlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import ats_extra as X  # noqa: E402
import pool as P  # noqa: E402

try:
    import fcntl  # file locks (Linux / macOS)
except ImportError:  # pragma: no cover - Windows
    fcntl = None

FETCH = C.http  # replaced in tests
REGISTRY_DIR = None  # None = data/registry/by-country (tests point it elsewhere)
RUNS_DIR = None  # None = data/runs (tests point it elsewhere)
OPTIONAL_MODULES = ("ats_more", "ats_more2")  # extra hiring systems, used when the file exists


def _load_optional(names=OPTIONAL_MODULES):
    """Import the optional reader modules that exist. A missing one is fine; a broken one is skipped with a note."""
    mods = []
    for name in names:
        try:
            mods.append(importlib.import_module(name))
        except ModuleNotFoundError as e:
            if e.name != name:
                print(f"note: {name} not loaded ({e})", file=sys.stderr)
        except Exception as e:  # noqa: BLE001 - an optional module must never stop the scan
            print(f"note: {name} not loaded ({type(e).__name__}: {e})", file=sys.stderr)
    return mods


MORE = _load_optional()
SLEEP = time.sleep  # replaced in tests
WORKDAY_PAUSE = 1.5  # seconds between Workday requests (it answers 429 when hit too fast)


def fetch_workday(url, body, retries=3):
    """POST to a Workday jobs API, pausing between calls and backing off on HTTP 429."""
    for attempt in range(retries + 1):
        SLEEP(WORKDAY_PAUSE)
        try:
            return FETCH(url, data=body)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == retries:
                raise
            wait = e.headers.get("Retry-After") if e.headers else None
            SLEEP(int(wait) if wait and wait.isdigit() else 10 * (attempt + 1))


# ── ATS detection ────────────────────────────────────────────────────────
DETECTORS = [
    ("greenhouse", re.compile(r"^https?://(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([\w-]+)", re.I)),
    ("greenhouse", re.compile(r"^https?://boards-api(?:\.eu)?\.greenhouse\.io/v1/boards/([\w-]+)", re.I)),
    ("lever", re.compile(r"^https?://jobs\.((?:eu\.)?lever\.co)/([\w.-]+)", re.I)),
    ("ashby", re.compile(r"^https?://jobs\.ashbyhq\.com/([\w.%-]+)", re.I)),
    ("workday", re.compile(r"^https://([\w-]+)\.(wd[\w-]*)\.myworkdayjobs\.com/(?:[a-z]{2}(?:-[A-Za-z]{2})?/)?([^/?#]+)")),
    ("workday_site", re.compile(r"^https://([\w-]+)\.myworkdaysite\.com/recruiting/([\w-]+)/([^/?#]+)", re.I)),
    ("smartrecruiters", re.compile(r"^https?://(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)", re.I)),
    ("workable", re.compile(r"^https?://apply\.workable\.com/([\w-]+)", re.I)),
    ("recruitee", re.compile(r"^https?://([\w-]+)\.recruitee\.com", re.I)),
    ("teamtailor", re.compile(r"^https?://([\w-]+\.teamtailor\.com)", re.I)),
    ("personio", re.compile(r"^https?://([\w-]+\.jobs\.personio\.(?:de|com))", re.I)),
    ("bamboohr", re.compile(r"^https?://([\w-]+)\.bamboohr\.com", re.I)),
]


def detect(url):
    """Return (ats, info dict) or (None, None)."""
    name, info = X.detect_extra(url)
    if name:
        return name, info
    for ats, rx in DETECTORS:
        m = rx.match(url.strip())
        if not m:
            continue
        g = m.groups()
        if ats == "greenhouse":
            return ats, {"slug": g[0]}
        if ats == "lever":
            return ats, {"host": g[0], "slug": g[1]}
        if ats == "workday":
            tenant, inst, site = g
            origin = f"https://{tenant}.{inst}.myworkdayjobs.com"
            return "workday", {"api": f"{origin}/wday/cxs/{tenant}/{site}/jobs", "job_base": f"{origin}/{site}"}
        if ats == "workday_site":
            inst, tenant, site = g
            origin = f"https://{inst}.myworkdaysite.com"
            return "workday", {"api": f"{origin}/wday/cxs/{tenant}/{site}/jobs",
                               "job_base": f"{origin}/recruiting/{tenant}/{site}"}
        if ats in ("teamtailor", "personio"):
            return ats, {"host": g[0]}
        return ats, {"slug": g[0]}
    for mod in MORE:  # optional modules last, so they never take over a system the kit already reads
        name, info = _detect_in(mod, url)
        if name and name in READERS:
            return name, info
    return None, None


def _detect_in(mod, url):
    """(ats, info) from an optional module: its detect_more(url), else its DETECTORS list."""
    try:
        if hasattr(mod, "detect_more"):
            return mod.detect_more(url) or (None, None)
        for d in getattr(mod, "DETECTORS", []):
            m = d[1].match(url.strip())
            if m:
                return d[0], d[2](m.groups())
    except Exception:  # noqa: BLE001 - a bad detector must not break detection of other systems
        pass
    return None, None


ATS_LINK_RE = re.compile(
    r"https?://(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/[\w-]+|"
    r"https?://boards\.greenhouse\.io/embed/job_board\?for=[\w-]+|"
    r"https?://jobs\.(?:eu\.)?lever\.co/[\w.-]+|"
    r"https?://jobs\.ashbyhq\.com/[\w.%-]+|"
    r"https://[\w-]+\.wd[\w-]*\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?[\w-]+|"
    r"https?://(?:jobs|careers)\.smartrecruiters\.com/[\w-]+|"
    r"https?://apply\.workable\.com/[\w-]+|"
    r"https?://[\w-]+\.recruitee\.com|"
    r"https?://[\w-]+\.teamtailor\.com|"
    r"https?://[\w-]+\.jobs\.personio\.(?:de|com)|"
    r"https?://[\w-]+\.bamboohr\.com",
    re.I,
)


def discover(page_url):
    """Fetch a company careers page and list the ATS boards it links or embeds."""
    html = FETCH(page_url, headers={"Accept": "text/html"})
    found = []
    links = ATS_LINK_RE.findall(html) + X.LINK_RE.findall(html)
    for mod in MORE:
        rx = getattr(mod, "LINK_RE", None)
        if rx is not None:
            links += rx.findall(html)
    for u in links:
        ats, _ = detect(u)
        if ats and (ats, u) not in found:
            found.append((ats, u))
    return found


# ── one reader per ATS: each returns raw job dicts in the kit's job shape ──
def job(title, company, location, url, posted, desc="", job_type="", source=""):
    return {
        "title": C.clean_text(title, 300), "company": company, "location": C.clean_text(location, 300),
        "url": url or "", "posted_at": posted.isoformat() if posted else "",
        "salary_text": "", "years_text": "", "job_type": C.clean_text(job_type, 80),
        "description": C.clean_text(desc, 4000), "source": source,
    }


def read_greenhouse(info, company, kw):
    data = json.loads(FETCH(f"https://boards-api.greenhouse.io/v1/boards/{info['slug']}/jobs?content=true"))
    for j in data.get("jobs", []):
        yield job(j.get("title"), company, (j.get("location") or {}).get("name"), j.get("absolute_url"),
                  C.parse_date(j.get("first_published") or j.get("updated_at")), j.get("content"),
                  source="careers:greenhouse")


def read_lever(info, company, kw):
    data = json.loads(FETCH(f"https://api.{info['host']}/v0/postings/{info['slug']}?mode=json"))
    for j in data if isinstance(data, list) else []:
        cat = j.get("categories") or {}
        locs = [cat.get("location") or ""] + [x for x in (cat.get("allLocations") or []) if x != cat.get("location")]
        loc = " / ".join(x for x in locs if x)
        if (j.get("workplaceType") or "").lower() == "remote" and "remote" not in loc.lower():
            loc = (loc + " / Remote").strip(" /")
        yield job(j.get("text"), company, loc, j.get("hostedUrl"), C.parse_date(j.get("createdAt")),
                  j.get("descriptionPlain") or j.get("description"), cat.get("commitment"), "careers:lever")


def read_ashby(info, company, kw):
    data = json.loads(FETCH(f"https://api.ashbyhq.com/posting-api/job-board/{info['slug']}?includeCompensation=true"))
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location") or ""] + [s.get("location", "") for s in (j.get("secondaryLocations") or [])]
        loc = " / ".join(x for x in locs if x)
        if j.get("isRemote") and "remote" not in loc.lower():
            loc = (loc + " / Remote").strip(" /")
        out = job(j.get("title"), company, loc, j.get("jobUrl") or j.get("applyUrl"),
                  C.parse_date(j.get("publishedAt")), j.get("descriptionPlain") or j.get("descriptionHtml"),
                  j.get("employmentType"), "careers:ashby")
        comp = (j.get("compensation") or {}).get("compensationTierSummary")
        if comp:
            out["salary_text"] = C.clean_text(comp, 200)
        yield out


def read_workday(info, company, kw, max_pages=3):
    seen = set()
    for term in (kw or [""]):
        for page in range(max_pages):
            body = {"appliedFacets": {}, "limit": 20, "offset": page * 20, "searchText": term}
            data = json.loads(fetch_workday(info["api"], body))
            posts = data.get("jobPostings") or []
            for j in posts:
                url = info["job_base"] + (j.get("externalPath") or "")
                if url in seen or not j.get("externalPath"):
                    continue
                seen.add(url)
                yield job(j.get("title"), company, j.get("locationsText"), url, C.parse_date(j.get("postedOn")),
                          "", "", "careers:workday")
            if len(posts) < 20:
                break


def read_smartrecruiters(info, company, kw, max_pages=5):
    slug = info["slug"]
    for page in range(max_pages):
        data = json.loads(FETCH(
            f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100&offset={page * 100}&status=PUBLIC"))
        items = data.get("content") or []
        for j in items:
            loc = j.get("location") or {}
            loc_text = ", ".join(x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x)
            if loc.get("remote"):
                loc_text += " / Remote"
            yield job(j.get("name"), company, loc_text, f"https://jobs.smartrecruiters.com/{slug}/{j.get('id')}",
                      C.parse_date(j.get("releasedDate")), "", (j.get("typeOfEmployment") or {}).get("label", ""),
                      "careers:smartrecruiters")
        if len(items) < 100:
            break


def read_workable(info, company, kw):
    data = json.loads(FETCH(f"https://apply.workable.com/api/v1/widget/accounts/{info['slug']}?details=true"))
    for j in data.get("jobs", []):
        loc = ", ".join(x for x in (j.get("city"), j.get("state"), j.get("country")) if x)
        if j.get("telecommuting"):
            loc += " / Remote"
        yield job(j.get("title"), company, loc, j.get("url") or j.get("shortlink"),
                  C.parse_date(j.get("published_on") or j.get("created_at")), j.get("description"),
                  j.get("employment_type", ""), "careers:workable")


def read_recruitee(info, company, kw):
    data = json.loads(FETCH(f"https://{info['slug']}.recruitee.com/api/offers/"))
    for j in data.get("offers", []):
        loc = j.get("location") or ", ".join(x for x in (j.get("city"), j.get("country")) if x)
        if j.get("remote"):
            loc += " / Remote"
        yield job(j.get("title"), company, loc, j.get("careers_url") or j.get("url"),
                  C.parse_date(j.get("published_at") or j.get("created_at")), j.get("description"),
                  j.get("employment_type_code", ""), "careers:recruitee")


def read_teamtailor(info, company, kw):
    root = ET.fromstring(FETCH(f"https://{info['host']}/jobs.rss", headers={"Accept": "application/rss+xml"}))
    for item in root.iter("item"):
        loc = ""
        for child in item:
            if child.tag.lower().endswith("location") or child.tag.lower().endswith("city"):
                loc = ", ".join(t for t in (x.text for x in child.iter()) if t and t.strip()) or (child.text or "")
        yield job(item.findtext("title"), company, loc, item.findtext("link"),
                  C.parse_date(item.findtext("pubDate")), item.findtext("description"), "", "careers:teamtailor")


_PZ_ANCHOR = re.compile(r"<a\b([^>]*)>([\s\S]*?)</a>")
_PZ_ID = re.compile(r'\bhref="/job/(\d+)(?:\?[^"]*)?"')
_PZ_TITLE = re.compile(r"<h3\b[^>]*>([\s\S]*?)</h3>")
_PZ_LOC = re.compile(r'<span\b[^>]*class="[^"]*jobMetaText[^"]*"[^>]*>([\s\S]*?)</span>')


def _personio_page(info, company):
    """Fallback when a company switched off its /xml feed (404): the careers page lists each job as
    <a class="…job-box…" href="/job/<id>"> with an <h3> title and a jobMetaText location.
    Ported from career-ops (MIT, github.com/career-ops-hq/career-ops)."""
    html_text = FETCH(f"https://{info['host']}/", headers={"Accept": "text/html"})
    seen = set()
    for m in _PZ_ANCHOR.finditer(html_text):
        if not re.search(r'\bclass="[^"]*\bjob-box\b', m.group(1)):
            continue
        idm, tm = _PZ_ID.search(m.group(1)), _PZ_TITLE.search(m.group(2))
        if not idm or not tm or idm.group(1) in seen:
            continue
        seen.add(idm.group(1))
        lm = _PZ_LOC.search(m.group(2))
        yield job(C.clean_text(tm.group(1)), company, C.clean_text(lm.group(1)) if lm else "",
                  f"https://{info['host']}/job/{idm.group(1)}", None, "", "", "careers:personio")


def read_personio(info, company, kw):
    try:
        body = FETCH(f"https://{info['host']}/xml", headers={"Accept": "application/xml"})
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        yield from _personio_page(info, company)
        return
    root = ET.fromstring(body)
    for p in root.iter("position"):
        offices = [p.findtext("office") or ""] + [o.text or "" for o in p.findall("additionalOffices/office")]
        desc = " ".join(C.clean_text(v.text) for v in p.iter("value") if v.text)
        yield job(p.findtext("name"), company, " / ".join(x for x in offices if x),
                  f"https://{info['host']}/job/{p.findtext('id')}", C.parse_date(p.findtext("createdAt")),
                  desc, p.findtext("employmentType") or p.findtext("schedule") or "", "careers:personio")


def read_bamboohr(info, company, kw):
    data = json.loads(FETCH(f"https://{info['slug']}.bamboohr.com/careers/list"))
    for j in data.get("result", []):
        loc = j.get("location") or {}
        loc_text = ", ".join(x for x in (loc.get("city"), loc.get("state"), loc.get("country")) if x) \
            if isinstance(loc, dict) else str(loc)
        if j.get("isRemote"):
            loc_text += " / Remote"
        yield job(j.get("jobOpeningName"), company, loc_text,
                  f"https://{info['slug']}.bamboohr.com/careers/{j.get('id')}", None, "", "", "careers:bamboohr")


READERS = {
    "greenhouse": read_greenhouse, "lever": read_lever, "ashby": read_ashby, "workday": read_workday,
    "smartrecruiters": read_smartrecruiters, "workable": read_workable, "recruitee": read_recruitee,
    "teamtailor": read_teamtailor, "personio": read_personio, "bamboohr": read_bamboohr,
    **X.READERS,
}
CONFIDENCE = {**{k: "api" for k in ("greenhouse", "lever", "ashby", "workday", "smartrecruiters", "workable",
                                    "recruitee", "teamtailor", "personio", "bamboohr")}, **X.CONFIDENCE}


def register_module(mod):
    """Add an optional module's readers and confidence labels (never replacing ones the kit already has)."""
    for k, v in (getattr(mod, "READERS", None) or {}).items():
        READERS.setdefault(k, v)
    for k, v in (getattr(mod, "CONFIDENCE", None) or {}).items():
        CONFIDENCE.setdefault(k, v)
    for d in getattr(mod, "DETECTORS", None) or []:
        if len(d) > 3:
            CONFIDENCE.setdefault(d[0], d[3])


for _mod in MORE:
    register_module(_mod)


# ── company list ─────────────────────────────────────────────────────────
def load_companies(include_all=False):
    """Company rows from config/companies.md (your own list) + companies/<country>.md (AI-focused discovered
    lists) + companies/all/<country>.md (every hiring company) when include_all is set.
    Table rows start:  | company | country | careers_url | …"""
    rows, seen = [], set()
    files = ["config/companies.md"]
    if os.path.isdir(C.path("companies")):
        files += [f"companies/{f}" for f in sorted(os.listdir(C.path("companies")))
                  if f.endswith(".md") and not f.startswith(("_", "README"))]
    if include_all and os.path.isdir(C.path("companies", "all")):
        files += [f"companies/all/{f}" for f in sorted(os.listdir(C.path("companies", "all")))
                  if f.endswith(".md") and not f.startswith(("_", "README"))]
    for rel in files:
        for r in _table_rows(rel):
            key = (r["country"], r["careers_url"] or r["company"].lower())
            if key not in seen:
                seen.add(key)
                rows.append(r)
    return rows


def _table_rows(rel):
    rows = []
    for line in C.read_text(rel).splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or cells[0].lower() == "company" or set(cells[0]) <= set("-: "):
            continue
        rows.append({"company": cells[0], "country": cells[1].lower(), "careers_url": cells[2]})
    return rows


# ── big company list (data/registry, written by scripts/sort_registry.py) ──
COUNTRY_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def registry_dir():
    return REGISTRY_DIR or C.path("data", "registry", "by-country")


def runs_dir():
    return RUNS_DIR or os.environ.get("RUNS_DIR") or C.path("data", "runs")


def registry_enabled(flag, env=None):
    """--registry turns it on, --no-registry (flag False) or env SKIP_REGISTRY turns it off. Default off."""
    env = os.environ if env is None else env
    return bool(flag) and not (env.get("SKIP_REGISTRY") or "").strip()


def read_registry_list(name):
    """Rows of one list file (`careers_url<TAB>name` per line, # = comment). A missing file gives []."""
    p = os.path.join(registry_dir(), f"{name}.txt")
    if not os.path.exists(p):
        return []
    rows = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            url = parts[0].strip()
            if not url.startswith(("http://", "https://")):
                continue
            comp = parts[1].strip() if len(parts) > 1 and parts[1].strip() else \
                (urllib.parse.urlparse(url).hostname or url)
            rows.append({"company": comp, "country": name, "careers_url": url, "registry": True})
    return rows


def load_registry(country):
    """(country rows, unknown rows) from data/registry/by-country/. Missing files → empty lists."""
    country = (country or "").lower()
    if not COUNTRY_NAME_RE.match(country) or country.startswith("_"):
        return [], []
    return read_registry_list(country), read_registry_list("_unknown")


def url_key(url):
    u = (url or "").strip().lower()
    u = re.sub(r"^https?://(www\.)?", "", u).split("#")[0]
    return u.rstrip("/")


def merge_rows(base, *extra):
    """base rows + extra lists, dropping rows whose careers URL is already there (base wins).
    Returns (base rows deduped, one deduped list per extra)."""
    seen, out = set(), []
    for r in base:
        k = url_key(r["careers_url"]) if r["careers_url"].startswith("http") else None
        if k and k in seen:
            continue
        if k:
            seen.add(k)
        out.append(r)
    lists = []
    for rows in extra:
        kept = []
        for r in rows:
            k = url_key(r["careers_url"])
            if k in seen:
                continue
            seen.add(k)
            kept.append(r)
        lists.append(kept)
    return out, lists


# ── reading (parallel) ───────────────────────────────────────────────────
@contextlib.contextmanager
def _routed(fetch, gate=None):
    """While scanning, every reader's HTTP call goes through the pool (per-host limit + back-off).
    gate(url): the per-host limit for modules that make their own session calls (ats_more.GATE)."""
    global FETCH
    mods = [m for m in [X] + list(MORE) if hasattr(m, "FETCH")]
    gated = [m for m in MORE if hasattr(m, "GATE")] if gate else []
    old = FETCH, [m.FETCH for m in mods], [m.GATE for m in gated]
    FETCH = fetch
    for m in mods:
        m.FETCH = fetch
    for m in gated:
        m.GATE = gate
    try:
        yield
    finally:
        FETCH = old[0]
        for m, f in zip(mods, old[1]):
            m.FETCH = f
        for m, g in zip(gated, old[2]):
            m.GATE = g


KNOWN_ERRORS = (urllib.error.URLError, TimeoutError, ValueError, ET.ParseError)


def _error_text(e):
    return str(e) if isinstance(e, KNOWN_ERRORS) else f"{type(e).__name__}: {e}"


class _NotStarted(Exception):
    """A company queued in the pool when the time budget ran out."""


def read_rows(pool, rows, roles, deadline=None):
    """Read each company's feed in parallel. Yields (index, row, ats, jobs, kind, note) with kind one of
    ok / failed / skipped / no_url / not_read. jobs is a list for 'ok', else None."""
    tasks = []
    for i, row in enumerate(rows):
        url = (row.get("careers_url") or "").strip()
        if not url.startswith("http"):
            yield i, row, None, None, "no_url", "no careers URL yet — use modes/find-careers.md or --discover"
            continue
        ats, info = detect(url)
        if not ats:
            if row.get("registry"):  # registry rows: only systems the kit knows (no slow generic reader)
                yield i, row, None, None, "skipped", "skipped (system not supported yet)"
                continue
            ats, info = "jsonld", {"url": url}  # unknown system: try schema.org JobPosting data on the page
        if ats not in READERS:
            yield i, row, ats, None, "skipped", f"{ats}: skipped (no reader yet)"
            continue
        tasks.append((i, row, ats, info))

    def work(t):
        if deadline is not None and time.monotonic() >= deadline:
            raise _NotStarted()  # queued before the budget ran out, but not begun: don't start it now
        return list(READERS[t[2]](t[3], t[1]["company"], roles))

    pool.budget_s = None if deadline is None else max(0.0, deadline - time.monotonic())
    by_i = {t[0]: t for t in tasks}
    done = set()
    for i, result, err in pool.run(tasks, work, key=lambda t: t[0]):
        if isinstance(err, _NotStarted):
            continue  # reported as not_read below
        done.add(i)
        _, row, ats, _ = by_i[i]
        if err is None:
            yield i, row, ats, result, "ok", ""
        else:
            yield i, row, ats, None, "failed", f"{ats}: failed ({_error_text(err)})"
    for i, row, ats, _ in tasks:
        if i not in done:
            yield i, row, ats, None, "not_read", f"{ats}: not read (time budget reached)"


def _status_key(status, row):
    k = row["company"]
    if k in status:
        k = f"{row['company']} ({urllib.parse.urlparse(row['careers_url']).hostname or row['careers_url']})"
    n = 2
    base = k
    while k in status:
        k, n = f"{base} #{n}", n + 1
    return k


def _ok_text(ats, read, n):
    note = "" if CONFIDENCE.get(ats) == "api" else f" [{CONFIDENCE.get(ats, 'generic')} — verify once]"
    return f"{ats}: ok ({n} matching){note}" if read else \
        f"{ats}: 0 jobs read{note} — page may need JavaScript; try --discover"


class _Filter:
    """The kit's filters, applied in the main thread (no locking needed)."""

    def __init__(self, days, roles, keywords, loc_words, today):
        self.cutoff = today - dt.timedelta(days=days) if days else None
        self.roles, self.keywords, self.loc_words = roles, keywords, loc_words
        self.seen = C.tracker_urls()
        self.counts = {"fetched": 0, "wrong_role": 0, "wrong_location": 0, "too_old": 0, "seen": 0}

    def keep(self, j, check_role=True):
        c = self.counts
        if check_role and not C.title_matches(j["title"], self.roles, self.keywords):
            c["wrong_role"] += 1
            return False
        if not C.location_matches(j["location"], self.loc_words):
            c["wrong_location"] += 1
            return False
        d = C.parse_date(j["posted_at"]) if j["posted_at"] and j["posted_at"] != "unknown" else None
        if self.cutoff and d and d < self.cutoff:
            c["too_old"] += 1
            return False
        if j["url"] in self.seen:
            c["seen"] += 1
            return False
        if not j["posted_at"]:
            j["posted_at"] = "unknown"
        return True


def _tally():
    return {"read": 0, "failed": 0, "skipped": 0, "no_url": 0, "not_read": 0}


# ── _unknown: read once per day, shared by every country run ─────────────
@contextlib.contextmanager
def _file_lock(path, deadline=None):
    """Exclusive lock on `path`. Yields True when held, False if not got before the deadline."""
    if fcntl is None:
        yield True
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f = open(path, "a+")
    got = False
    try:
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                got = True
                break
            except OSError:
                if deadline is not None and time.monotonic() >= deadline:
                    break
                time.sleep(0.5)
        yield got
    finally:
        if got:
            fcntl.flock(f, fcntl.LOCK_UN)
        f.close()


def unknown_cache_path(day):
    override = os.environ.get("SHARED_UNKNOWN_CACHE")
    if override:
        return override
    return os.path.join(runs_dir(), f"{day.isoformat()}-unknown-raw.json")


def _load_unknown_cache(path, roles, keywords):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    meta = data.get("meta") or {}
    if meta.get("roles") != list(roles) or meta.get("keywords") != list(keywords):
        return None  # read with other role words — read again
    return data


def _save_json_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def unknown_jobs(pool, rows, roles, keywords, today, deadline=None):
    """Today's raw _unknown jobs (title-matching only; locations are filtered per country).
    Returns (data dict or None, reused: bool). Only one process reads; the others wait for it, then reuse."""
    path = unknown_cache_path(today)
    data = _load_unknown_cache(path, roles, keywords)
    if data:
        return data, True
    with _file_lock(path + ".lock", deadline) as got:
        if not got:
            return None, False
        data = _load_unknown_cache(path, roles, keywords)  # another country finished it while we waited
        if data:
            return data, True
        tally, status, jobs = _tally(), {}, []
        fetched = wrong_role = 0
        for _, row, _, result, kind, note in read_rows(pool, rows, roles, deadline):
            tally["read" if kind == "ok" else kind] += 1
            if kind != "ok":
                status[_status_key(status, row)] = note
                continue
            n = 0
            for j in result:
                fetched += 1
                if C.title_matches(j["title"], roles, keywords):
                    jobs.append(j)
                    n += 1
                else:
                    wrong_role += 1
            status[_status_key(status, row)] = f"ok ({len(result)} read, {n} matching roles)"
        data = {"meta": {"date": today.isoformat(), "roles": list(roles), "keywords": list(keywords),
                         "companies": len(rows), **tally, "complete": tally["not_read"] == 0,
                         "fetched": fetched, "wrong_role": wrong_role, "status": status}, "jobs": jobs}
        # save only when something was read, or nothing was left to read: all failed (likely no network) or
        # none started (this country's time budget was already used up) → let the next country read it
        if tally["read"] or not (tally["failed"] or tally["not_read"]):
            _save_json_atomic(path, data)
        return data, False


# ── main scan ────────────────────────────────────────────────────────────
def scan(companies, country, days, roles, keywords, loc_words, unknown=None, budget_s=None, share=1,
         workers=None, today=None, quiet_registry=True, unknown_roles=None, unknown_keywords=None):
    """Read every company (in parallel), keep jobs that pass the filters. Returns (jobs, status, counts).
    unknown: rows of the _unknown registry list (read once per day, see unknown_jobs)."""
    today = today or dt.date.today()
    deadline = time.monotonic() + budget_s if budget_s is not None else None
    flt = _Filter(days, roles, keywords, loc_words, today)
    pool = P.Pool(workers=workers, share=share, fetch=FETCH)
    status, tally = {}, _tally()
    kept_at = {}
    unk = None
    with _routed(pool.fetch, lambda url: pool.gate(P.host_key(url))):
        for i, row, ats, result, kind, note in read_rows(pool, companies, roles, deadline):
            tally["read" if kind == "ok" else kind] += 1
            n = 0
            if kind == "ok":
                mine = []
                for j in result:
                    flt.counts["fetched"] += 1
                    if flt.keep(j):
                        mine.append(j)
                kept_at[i] = mine
                n = len(mine)
                note = _ok_text(ats, bool(result), n)
            key = _status_key(status, row)
            status[key] = note
            if not (quiet_registry and row.get("registry")) or n:
                print(f"  {key:<28} {note}")
        if unknown:
            unk_r = list(unknown_roles) if unknown_roles is not None else roles
            unk_k = list(unknown_keywords) if unknown_keywords is not None else keywords
            unk = _scan_unknown(pool, unknown, flt, status, roles, keywords, today, deadline,
                                unk_roles=unk_r, unk_keywords=unk_k)
    jobs = [j for i in sorted(kept_at) for j in kept_at[i]]
    if unk:
        jobs += unk.pop("jobs")
    counts = dict(flt.counts)
    counts["companies_read"] = tally
    counts["budget_hit"] = tally["not_read"] > 0 or bool(unk and unk["not_read"])
    if unk is not None:
        counts["unknown"] = unk
    return jobs, status, counts


def _scan_unknown(pool, rows, flt, status, roles, keywords, today, deadline, unk_roles=None, unk_keywords=None):
    ur = list(unk_roles) if unk_roles is not None else roles
    uk = list(unk_keywords) if unk_keywords is not None else keywords
    data, reused = unknown_jobs(pool, rows, ur, uk, today, deadline)
    if data is None:
        status["_unknown (registry)"] = "not read — another country run held the lock until the time budget ran out"
        print(f"  {'_unknown (registry)':<28} {status['_unknown (registry)']}")
        return {"companies": len(rows), "read": 0, "failed": 0, "skipped": 0, "not_read": len(rows),
                "reused": False, "kept": 0, "jobs": []}
    meta = data["meta"]
    flt.counts["fetched"] += meta.get("fetched", 0)
    flt.counts["wrong_role"] += meta.get("wrong_role", 0)
    check_role = (list(ur) != list(roles)) or (list(uk) != list(keywords))
    kept = []
    for j in data.get("jobs", []):
        j = dict(j)
        if flt.keep(j, check_role=check_role):
            kept.append(j)
    summary = {k: meta.get(k, 0) for k in ("companies", "read", "failed", "skipped", "not_read")}
    summary.update(reused=reused, kept=len(kept), jobs=kept)
    how = "reused today's read" if reused else "read now, saved for the other countries"
    note = (f"{how}: {summary['companies']} companies · read {summary['read']} · failed {summary['failed']} · "
            f"skipped {summary['skipped']} · not read {summary['not_read']} · {len(kept)} matching here")
    status["_unknown (registry)"] = note
    print(f"  {'_unknown (registry)':<28} {note}")
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--country", help="scan watchlist companies for this country")
    ap.add_argument("--company", help="scan one company from config/companies.md")
    ap.add_argument("--days", type=int, help="only jobs posted in the last N days (default: the country window)")
    ap.add_argument("--all-locations", action="store_true", help="don't filter by the country's locations")
    ap.add_argument("--include-all", action="store_true",
                    help="also scan companies/all/<country>.md (every hiring company, any role) — slower, still free")
    ap.add_argument("--detect", metavar="URL", help="print which ATS a careers URL uses")
    ap.add_argument("--discover", metavar="URL", help="find ATS boards linked from a careers page")
    reg = ap.add_mutually_exclusive_group()
    reg.add_argument("--registry", dest="registry", action="store_true", default=None,
                     help="also read the big company list for this country + its _unknown list "
                          "(data/registry/by-country/); ignored when SKIP_REGISTRY is set")
    reg.add_argument("--no-registry", dest="registry", action="store_false", help="don't read the big company list")
    ap.add_argument("--share", type=int, default=None,
                    help="countries scanning at the same time; each hiring-system limit is divided by it "
                         "(default: env PARALLEL_SHARE or 1)")
    ap.add_argument("--minutes", type=float, default=None,
                    help="time budget for the scan (default: env CAREERS_SCAN_MINUTES or 20; 0 = no limit)")
    ap.add_argument("--roles-file", help="JSON file with {roles, keywords} union for shared multi-user collection")
    ap.add_argument("--unknown-roles-file", help="JSON file with global {roles, keywords} for shared _unknown cache")
    ap.add_argument("--out-dir", help="output directory for run JSON (default: data/runs or RUNS_DIR)")
    a = ap.parse_args()
    if a.out_dir:
        global RUNS_DIR
        RUNS_DIR = a.out_dir
        os.environ["RUNS_DIR"] = a.out_dir

    if a.detect:
        ats, info = detect(a.detect)
        print(f"{ats}: {info}" if ats else "Not a supported ATS URL. Try --discover on the company's careers page.")
        return
    if a.discover:
        found = discover(a.discover)
        if not found:
            print("No supported ATS link found on that page. It may use another system or load jobs with JavaScript.")
        for ats, u in found:
            print(f"{ats:<16} {u}")
        if found:
            print("Add the URL to config/companies.md.")
        return

    companies = load_companies(a.include_all)
    if a.company:
        companies = [c for c in companies if c["company"].lower() == a.company.lower()]
        country = companies[0]["country"] if companies else ""
    elif a.country:
        country = a.country.lower()
        companies = [c for c in companies if c["country"] in (country, "any", "global")]
    else:
        sys.exit("Pass --country <name> or --company <name> (or --detect / --discover).")

    reg_rows, unknown = [], []
    if a.registry and not registry_enabled(a.registry):
        print("Big company list off (SKIP_REGISTRY is set).")
    elif a.registry and a.country:
        reg_rows, unknown = load_registry(country)
        if not reg_rows and not unknown:
            print(f"Big company list: nothing for {country} yet in {os.path.relpath(registry_dir(), C.ROOT)} "
                  "(run scripts/sort_registry.py) — reading the usual lists only.")
    companies, (reg_rows, unknown) = merge_rows(companies, reg_rows, unknown)
    companies += reg_rows
    if not companies and not unknown:
        sys.exit("No matching companies in config/companies.md.")

    cfg = {}
    for folder in ("countries", "companies"):
        if country and os.path.exists(C.path(folder, f"{country}.md")):
            cfg = C.json_block(C.path(folder, f"{country}.md"))
            break
    days = a.days if a.days is not None else (C.window_days(cfg) if cfg else 7)
    loc_words = [] if a.all_locations else cfg.get("location_keywords", [])
    roles, keywords = C.target_roles(), C.title_keywords()
    if a.roles_file and os.path.exists(a.roles_file):
        with open(a.roles_file, encoding="utf-8") as f:
            rf = json.load(f)
        roles = rf.get("roles") or roles
        keywords = rf.get("keywords") if rf.get("keywords") is not None else keywords
    unk_roles, unk_keywords = roles, keywords
    if a.unknown_roles_file and os.path.exists(a.unknown_roles_file):
        with open(a.unknown_roles_file, encoding="utf-8") as f:
            urf = json.load(f)
        unk_roles = urf.get("roles") or unk_roles
        unk_keywords = urf.get("keywords") if urf.get("keywords") is not None else unk_keywords

    share = a.share if a.share is not None else _env_number("PARALLEL_SHARE", 1, int)
    minutes = a.minutes if a.minutes is not None else _env_number("CAREERS_SCAN_MINUTES", 20, float)
    budget_s = minutes * 60 if minutes and minutes > 0 else None

    extra = f" (+{len(reg_rows)} from the big list, +{len(unknown)} unknown-country)" if reg_rows or unknown else ""
    print(f"Career pages · {country or 'one company'} · last {days} day(s) · {len(companies)} companies{extra}"
          f" · budget {f'{minutes:g} min' if budget_s else 'none'} · share {max(1, share)}")
    jobs, status, counts = scan(companies, country, days, roles, keywords, loc_words, unknown=unknown,
                                budget_s=budget_s, share=share,
                                unknown_roles=unk_roles, unknown_keywords=unk_keywords)
    t = counts["companies_read"]
    summary = (f"Companies: read {t['read']} · failed {t['failed']} · skipped (system not supported yet) "
               f"{t['skipped']} · no careers URL {t['no_url']}")
    if t["not_read"]:
        summary += f" · time budget reached, {t['not_read']} companies not read"
    counts["summary"] = summary
    out = C.save_run(f"{C.run_date().isoformat()}-careers-{country or 'company'}.json",
                     {"country": country, "date": C.run_date().isoformat(), "window_days": days,
                      "companies": status, **counts, "kept": len(jobs), "cost_usd": 0}, jobs)
    print(summary)
    print(f"Kept {len(jobs)} of {counts['fetched']} → {out}")
    unk = counts.get("unknown") or {}
    if t["failed"] and not t["read"] and not unk.get("read") and not unk.get("reused"):
        sys.exit(3)  # every company failed → likely no network; lets run_daily.sh flag it


def _env_number(name, default, kind):
    try:
        return kind(os.environ.get(name) or default)
    except ValueError:
        return default


if __name__ == "__main__":
    main()
