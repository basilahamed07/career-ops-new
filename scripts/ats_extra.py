"""
ats_extra.py — more hiring-system (ATS) readers for scan_careers.py, plus a generic reader.

Each system has: a URL detector, a reader (yields the kit's job shape), and a confidence label:
    "api"   = documented/known public JSON or XML feed
    "html"  = no public API; reads the public page's links (less reliable)
    "guess" = built from the system's usual public feed shape — verify once on your machine
              with:  python scripts/scan_careers.py --detect <url>   then a one-company scan

The generic reader (`jsonld`) works on ANY careers page that publishes schema.org JobPosting data
(most modern career sites do, because Google Jobs needs it) — so unknown systems still work.
"""
import datetime as dt
import json
import re
import urllib.parse

import common as C

# scan_careers sets these so tests can swap the network call
FETCH = C.http


def _job(title, company, location, url, posted, desc="", job_type="", source=""):
    return {
        "title": C.clean_text(title, 300), "company": company, "location": C.clean_text(location, 300),
        "url": url or "", "posted_at": posted.isoformat() if posted else "",
        "salary_text": "", "years_text": "", "job_type": C.clean_text(job_type, 80),
        "description": C.clean_text(desc, 4000), "source": source,
    }


def _epoch(v):
    """seconds or milliseconds since epoch → date, else normal parse."""
    try:
        n = float(v)
        if n > 1e11:
            n /= 1000
        return dt.date.fromtimestamp(n)
    except (TypeError, ValueError, OverflowError, OSError):
        return C.parse_date(v)


def _join(*parts):
    return ", ".join(str(p) for p in parts if p)


# ── readers ──────────────────────────────────────────────────────────────
def read_breezy(info, company, kw):
    for j in json.loads(FETCH(f"https://{info['slug']}.breezy.hr/json")):
        loc = j.get("location") or {}
        loc_text = loc.get("name") or _join(loc.get("city"), (loc.get("country") or {}).get("name"))
        if loc.get("is_remote"):
            loc_text += " / Remote"
        yield _job(j.get("name"), company, loc_text, j.get("url"), C.parse_date(j.get("published_date")),
                   j.get("description"), (j.get("type") or {}).get("name", ""), "careers:breezy")


def read_pinpoint(info, company, kw):
    data = json.loads(FETCH(f"https://{info['slug']}.pinpointhq.com/postings.json"))
    for j in data.get("data", []):
        loc = (j.get("location") or {})
        loc_text = loc.get("name") or _join(loc.get("city"), loc.get("province"))
        if (j.get("workplace_type_text") or "").lower() == "remote":
            loc_text += " / Remote"
        yield _job(j.get("title"), company, loc_text, j.get("url"), None,
                   j.get("description"), j.get("employment_type_text", ""), "careers:pinpoint")


def read_rippling(info, company, kw):
    data = json.loads(FETCH(f"https://api.rippling.com/platform/api/ats/v1/board/{info['slug']}/jobs"))
    for j in data if isinstance(data, list) else data.get("jobs", []):
        wl = j.get("workLocation") or {}
        loc = wl.get("label") if isinstance(wl, dict) else str(wl)
        yield _job(j.get("name"), company, loc or "", j.get("url"), None, "", "", "careers:rippling")


def read_gem(info, company, kw):
    data = json.loads(FETCH(f"https://api.gem.com/job_board/v0/{info['slug']}/job_posts/"))
    for j in data if isinstance(data, list) else []:
        loc = (j.get("location") or {}).get("name", "")
        yield _job(j.get("title"), company, loc, j.get("absolute_url"),
                   C.parse_date(j.get("first_published_at") or j.get("updated_at")),
                   j.get("content_plain") or j.get("content"), "", "careers:gem")


def read_eightfold(info, company, kw):
    host = info["host"]
    seen = set()
    for term in (kw or [""]):
        for start in range(0, 60, 10):
            q = urllib.parse.quote(term)
            data = json.loads(FETCH(
                f"https://{host}/api/apply/v2/jobs?domain={info['domain']}&start={start}&num=10&query={q}"))
            posts = data.get("positions") or []
            for j in posts:
                url = j.get("canonicalPositionUrl") or f"https://{host}/careers/job/{j.get('id')}"
                if url in seen:
                    continue
                seen.add(url)
                loc = j.get("location") or "; ".join(j.get("locations") or [])
                yield _job(j.get("name"), company, loc, url, _epoch(j.get("t_create") or j.get("t_update")),
                           j.get("job_description", ""), "", "careers:eightfold")
            if len(posts) < 10:
                break


def read_oracle(info, company, kw):
    """Oracle Recruiting Cloud (many large employers). One search per role keyword."""
    seen = set()
    for term in (kw or [""]):
        finder = (f"findReqs;siteNumber={info['site']},limit=25,offset=0,"
                  f"keyword={urllib.parse.quote(term)},sortBy=POSTING_DATES_DESC")
        url = (f"https://{info['host']}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
               f"?onlyData=true&expand=requisitionList.secondaryLocations&finder={finder}")
        data = json.loads(FETCH(url))
        for block in data.get("items", []):
            for j in block.get("requisitionList", []):
                jid = j.get("Id")
                link = f"https://{info['host']}/hcmUI/CandidateExperience/en/sites/{info['site']}/job/{jid}"
                if link in seen:
                    continue
                seen.add(link)
                yield _job(j.get("Title"), company, j.get("PrimaryLocation"), link,
                           C.parse_date(j.get("PostedDate")), j.get("ShortDescriptionStr", ""), "",
                           "careers:oracle")


def read_freshteam(info, company, kw):
    data = json.loads(FETCH(f"https://{info['slug']}.freshteam.com/hire/widgets/jobs.json"))
    for j in data if isinstance(data, list) else data.get("jobs", []):
        loc = j.get("branch") or _join(j.get("city"), j.get("country_name"))
        if j.get("remote"):
            loc += " / Remote"
        yield _job(j.get("title"), company, loc, j.get("applicant_apply_link") or j.get("url"),
                   C.parse_date(j.get("created_at")), j.get("description"), j.get("type", ""),
                   "careers:freshteam")


def read_jobscore(info, company, kw):
    data = json.loads(FETCH(f"https://careers.jobscore.com/jobs/{info['slug']}/feed.json"))
    for j in data if isinstance(data, list) else data.get("jobs", []):
        yield _job(j.get("title"), company, j.get("location") or "", j.get("detail_url"),
                   C.parse_date(j.get("date_published") or j.get("posted_at")), j.get("description"),
                   j.get("job_type", ""), "careers:jobscore")


def _html_links(page_url, link_re, company, source):
    html = FETCH(page_url, headers={"Accept": "text/html"})
    seen = set()
    for m in re.finditer(link_re, html, re.I | re.S):
        href, title = m.group(1), C.clean_text(m.group(2), 200)
        url = urllib.parse.urljoin(page_url, href)
        if title and url not in seen:
            seen.add(url)
            yield _job(title, company, "", url, None, "", "", source)


def read_jazzhr(info, company, kw):
    yield from _html_links(f"https://{info['slug']}.applytojob.com/apply/jobs/",
                           r'<a[^>]+href="([^"]*applytojob\.com/apply/[^"]+)"[^>]*>(.*?)</a>', company,
                           "careers:jazzhr")


def read_jobvite(info, company, kw):
    yield from _html_links(f"https://jobs.jobvite.com/{info['slug']}/jobs",
                           r'<a[^>]+href="(/%s/job/[^"]+)"[^>]*>(.*?)</a>' % re.escape(info["slug"]), company,
                           "careers:jobvite")


# ── generic: schema.org JobPosting on any careers page ───────────────────
def _jobposting_nodes(obj):
    if isinstance(obj, list):
        for x in obj:
            yield from _jobposting_nodes(x)
    elif isinstance(obj, dict):
        t = obj.get("@type")
        if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
            yield obj
        for v in obj.values():
            if isinstance(v, (list, dict)):
                yield from _jobposting_nodes(v)


def _jp_location(j):
    locs = j.get("jobLocation") or []
    if isinstance(locs, dict):
        locs = [locs]
    out = []
    for l in locs:
        a = l.get("address") if isinstance(l, dict) else None
        if isinstance(a, dict):
            out.append(_join(a.get("addressLocality"), a.get("addressRegion"), a.get("addressCountry")
                             if isinstance(a.get("addressCountry"), str) else (a.get("addressCountry") or {}).get("name")))
        elif isinstance(a, str):
            out.append(a)
    loc = " / ".join(x for x in out if x)
    if (j.get("jobLocationType") or "").upper() == "TELECOMMUTE":
        loc += " / Remote"
    return loc


def parse_jsonld(html, company, page_url="", source="careers:jsonld"):
    """Every <script type=application/ld+json> JobPosting on a page → jobs."""
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.I | re.S):
        try:
            data = json.loads(m.group(1).strip())
        except ValueError:
            continue
        for j in _jobposting_nodes(data):
            url = j.get("url") or (j.get("hiringOrganization") or {}).get("sameAs") or page_url
            out = _job(j.get("title"), company, _jp_location(j), url, C.parse_date(j.get("datePosted")),
                       j.get("description"), j.get("employmentType") if isinstance(j.get("employmentType"), str)
                       else ", ".join(j.get("employmentType") or []), source)
            sal = (j.get("baseSalary") or {}).get("value") if isinstance(j.get("baseSalary"), dict) else None
            if isinstance(sal, dict):
                out["salary_text"] = C.clean_text(
                    f"{sal.get('minValue', '')}-{sal.get('maxValue', '')} {sal.get('unitText', '')}", 120)
            yield out


def read_jsonld(info, company, kw):
    """A single job page, or a listing page that embeds JobPosting data."""
    yield from parse_jsonld(FETCH(info["url"], headers={"Accept": "text/html"}), company, info["url"])


# ── registry ─────────────────────────────────────────────────────────────
# (name, regex, info builder, confidence)
DETECTORS = [
    ("breezy", re.compile(r"^https?://([\w-]+)\.breezy\.hr", re.I), lambda g: {"slug": g[0]}, "api"),
    ("pinpoint", re.compile(r"^https?://([\w-]+)\.pinpointhq\.com", re.I), lambda g: {"slug": g[0]}, "guess"),
    ("rippling", re.compile(r"^https?://ats\.rippling\.com/([\w-]+)", re.I), lambda g: {"slug": g[0]}, "guess"),
    ("gem", re.compile(r"^https?://jobs\.gem\.com/([\w-]+)", re.I), lambda g: {"slug": g[0]}, "guess"),
    ("eightfold", re.compile(r"^https?://(([\w-]+)\.eightfold\.ai)", re.I),
     lambda g: {"host": g[0], "domain": g[1] + ".com"}, "guess"),
    ("oracle", re.compile(r"^https?://([\w.-]+\.oraclecloud\.com)/hcmUI/CandidateExperience/[\w-]+/sites/([\w-]+)", re.I),
     lambda g: {"host": g[0], "site": g[1]}, "guess"),
    ("freshteam", re.compile(r"^https?://([\w-]+)\.freshteam\.com", re.I), lambda g: {"slug": g[0]}, "guess"),
    ("jobscore", re.compile(r"^https?://careers\.jobscore\.com/(?:careers|jobs)/([\w-]+)", re.I),
     lambda g: {"slug": g[0]}, "guess"),
    ("jazzhr", re.compile(r"^https?://([\w-]+)\.applytojob\.com", re.I), lambda g: {"slug": g[0]}, "html"),
    ("jobvite", re.compile(r"^https?://jobs\.jobvite\.com/([\w-]+)", re.I), lambda g: {"slug": g[0]}, "html"),
]

READERS = {
    "breezy": read_breezy, "pinpoint": read_pinpoint, "rippling": read_rippling, "gem": read_gem,
    "eightfold": read_eightfold, "oracle": read_oracle, "freshteam": read_freshteam,
    "jobscore": read_jobscore, "jazzhr": read_jazzhr, "jobvite": read_jobvite, "jsonld": read_jsonld,
}

CONFIDENCE = {d[0]: d[3] for d in DETECTORS}
CONFIDENCE["jsonld"] = "api"

LINK_RE = re.compile(
    r"https?://[\w-]+\.breezy\.hr|https?://[\w-]+\.pinpointhq\.com|https?://ats\.rippling\.com/[\w-]+|"
    r"https?://jobs\.gem\.com/[\w-]+|https?://[\w-]+\.eightfold\.ai|"
    r"https?://[\w.-]+\.oraclecloud\.com/hcmUI/CandidateExperience/[\w-]+/sites/[\w-]+|"
    r"https?://[\w-]+\.freshteam\.com|https?://careers\.jobscore\.com/(?:careers|jobs)/[\w-]+|"
    r"https?://[\w-]+\.applytojob\.com|https?://jobs\.jobvite\.com/[\w-]+", re.I)


def detect_extra(url):
    for name, rx, build, _ in DETECTORS:
        m = rx.match(url.strip())
        if m:
            return name, build(m.groups())
    return None, None
