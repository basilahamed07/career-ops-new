"""
ats_more2.py — smaller hiring systems (ATS) for scan_careers.py.

Systems (18): join, applicantpro, homerun, hibob, hirehive, trakstar, taleez, keka, darwinbox,
turbohire, zoho-recruit, prevueaps, schoolspring, softgarden, rexx, factorial, comeet, dover.

Same shape as ats_extra.py: each system has a URL detector, a reader that yields the kit's job
dict, and a confidence label in CONFIDENCE:
    "api"   = public JSON/XML feed, checked live once and it worked
    "html"  = reads the public page's markup (works today, breaks if the page layout changes)
    "guess" = built from the reference code's feed shape, not checked live (no public tenant found)

Detect a URL:   python scripts/scan_careers.py --detect <careers url>
"""
# Ported from career-ops (MIT, github.com/career-ops-hq/career-ops)
import html as htmllib
import json
import re
import urllib.parse

import common as C
import ats_extra as X

FETCH = C.http  # tests (and scan_careers' pool) replace this

MAX_PAGES = 10  # hard page cap per company, keeps one big tenant from eating the time budget


def _job(title, company, location, url, posted, desc="", job_type="", source="", salary=""):
    j = X._job(title, company, location, url, posted, desc, job_type, source)
    if salary:
        j["salary_text"] = C.clean_text(salary, 200)
    return j


def _get_json(url, headers=None, data=None):
    return json.loads(FETCH(url, data=data, headers=headers) if (headers or data is not None) else FETCH(url))


def _html(url, headers=None):
    h = {"Accept": "text/html"}
    h.update(headers or {})
    return FETCH(url, headers=h)


def _s(v):
    return v.strip() if isinstance(v, str) else ""


def _join(*parts, sep=", "):
    out = []
    for p in parts:
        p = _s(p) if isinstance(p, str) else (str(p) if p not in (None, "") else "")
        if p and p not in out:
            out.append(p)
    return sep.join(out)


def _salary(lo, hi, cur="", period=""):
    if not lo and not hi:
        return ""
    rng = f"{lo or hi}-{hi or lo}" if lo != hi else f"{lo}"
    return _join(rng, (cur or "").upper(), period, sep=" ")


def _date(v):
    """ISO / RFC dates, plus 'Oct 19, 2026' style."""
    d = C.parse_date(v)
    if d or not isinstance(v, str):
        return d
    import datetime as dt
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y"):
        try:
            return dt.datetime.strptime(v.strip(), fmt).date()
        except ValueError:
            pass
    return None


def _tag(block, tag):
    """Text of <tag>…</tag> in an XML block, CDATA unwrapped, entities decoded."""
    m = re.search(rf"<{tag}\b[^>]*>([\s\S]*?)</{tag}>", block, re.I)
    if not m:
        return ""
    inner = m.group(1).strip()
    cd = re.match(r"^<!\[CDATA\[([\s\S]*?)\]\]>$", inner)
    return cd.group(1).strip() if cd else htmllib.unescape(inner).strip()


# ── join.com (Germany / Europe SMEs) ─────────────────────────────────────
JOIN_GQL = "https://join.com/candidate-api/graphql"
JOIN_QUERY = """query PublicJobsList($input: PublicJobsQueryInput!) {
  publicJobs(input: $input) {
    items { id title createdAt descriptionHtml workplaceType remoteType
            remoteRegion { name } city { cityName countryName } country { name } }
    pageInfo { pageCount }
  }
}"""


def _join_location(j):
    city = _s((j.get("city") or {}).get("cityName"))
    country = _s((j.get("country") or {}).get("name")) or _s((j.get("city") or {}).get("countryName"))
    if j.get("workplaceType") == "REMOTE":
        area = ("worldwide" if j.get("remoteType") == "ANYWHERE" else
                _s((j.get("remoteRegion") or {}).get("name")) if j.get("remoteType") == "REGION" else country)
        return f"Remote ({area})" if area else "Remote"
    place = _join(city, country)
    if j.get("workplaceType") == "HYBRID":
        return f"{place} (hybrid)" if place else "Hybrid"
    return place


def read_join(info, company, kw):
    slug = info["slug"]
    page_html = _html(f"https://join.com/companies/{slug}")
    m = re.search(r"<script[^>]+__NEXT_DATA__[^>]*>([\s\S]*?)</script>", page_html)
    if not m:
        raise ValueError("join: __NEXT_DATA__ not found")
    props = (json.loads(m.group(1)).get("props") or {}).get("pageProps") or {}
    comp = (props.get("pageData") or props.get("initialState") or {}).get("company") or {}
    cid = comp.get("id")
    if not isinstance(cid, int):
        raise ValueError("join: company id not found")
    page, pages = 1, 1
    while page <= min(pages, MAX_PAGES):
        data = _get_json(JOIN_GQL, data={
            "operationName": "PublicJobsList", "query": JOIN_QUERY,
            "variables": {"input": {"companyId": cid, "paginationPage": {"page": page, "pageSize": 100},
                                    "filters": {}}}})
        if data.get("errors"):
            raise ValueError("join: " + str(data["errors"][0].get("message", "graphql error")))
        pj = (data.get("data") or {}).get("publicJobs") or {}
        for j in pj.get("items") or []:
            if not isinstance(j.get("id"), int) or not _s(j.get("title")):
                continue
            yield _job(j["title"], company, _join_location(j), f"https://join.com/companies/{slug}/{j['id']}",
                       C.parse_date(j.get("createdAt")), j.get("descriptionHtml"), "", "careers:join")
        pages = int((pj.get("pageInfo") or {}).get("pageCount") or 0)
        page += 1


# ── ApplicantPro / PrevueAPS (same platform: /core/jobs/<domainId>) ──────
def _domain_id(page_html):
    for rx in (r"(?<![A-Za-z0-9_])domainId[\"']?\s*[:=]\s*[\"']?(\d+)", r"/core/jobs/(\d+)",
               r"data-domain-id\s*=\s*[\"'](\d+)", r"[\"']?siteId[\"']?\s*[:=]\s*[\"']?(\d+)"):
        m = re.search(rx, page_html or "")
        if m:
            return m.group(1)
    return None


def _core_jobs(origin, params, company, source, url_of):
    did = _domain_id(_html(f"{origin}/jobs/"))
    if not did:
        raise ValueError(f"{source}: site id not found on {origin}/jobs/")
    data = _get_json(f"{origin}/core/jobs/{did}?getParams={urllib.parse.quote(json.dumps(params))}")
    rows = (data.get("data") or {}).get("jobs")
    if not isinstance(rows, list):
        raise ValueError(f"{source}: unexpected response (no data.jobs)")
    for r in rows:
        title, url = _s(r.get("title")), url_of(r)
        if not title or not url:
            continue
        loc = _s(r.get("jobLocation")) or _join(r.get("city"), _s(r.get("abbreviation")) or _s(r.get("stateName")))
        sal = _salary(_s(str(r.get("minSalary") or "")), _s(str(r.get("maxSalary") or "")), "",
                      _s(r.get("payTypeFrame")))
        yield _job(title, company, loc, url, _date(r.get("startDateRef")), "",
                   _s(r.get("employmentType")), source, sal)


def read_applicantpro(info, company, kw):
    origin = f"https://{info['tenant']}.applicantpro.com"
    yield from _core_jobs(origin, {}, company, "careers:applicantpro",
                          lambda r: f"{origin}/jobs/{r['id']}" if str(r.get("id") or "").isdigit() else "")


PREVUE_PARAMS = {"showDate": True, "showLocation": True, "showEmploymentType": True, "showCategory": True,
                 "showClassification": True, "showWorkplaceType": True, "customCategoryTitle": ""}


def read_prevueaps(info, company, kw):
    origin = f"https://{info['tenant']}.prevueaps.ca"

    def url_of(r):
        u = _s(r.get("jobUrl"))
        if u.startswith("https://"):
            return u
        return f"{origin}/jobs/{r['id']}" if str(r.get("id") or "").isdigit() else ""
    yield from _core_jobs(origin, PREVUE_PARAMS, company, "careers:prevueaps", url_of)


# ── Homerun (Netherlands) — public Atom feed ─────────────────────────────
def read_homerun(info, company, kw):
    xml = FETCH(f"https://feed.homerun.co/{info['slug']}", headers={"Accept": "application/atom+xml, */*"})
    if "<feed" not in xml:
        raise ValueError("homerun: not an Atom feed")
    for block in re.findall(r"<entry\b[^>]*>[\s\S]*?</entry>", xml, re.I):
        title = _tag(block, "title")
        links = re.findall(r"<link\b[^>]*>", block, re.I)
        href = ""
        for ln in links:
            h = re.search(r'href=["\']([^"\']+)', ln)
            if h and (not href or 'rel="alternate"' in ln or "rel='alternate'" in ln):
                href = htmllib.unescape(h.group(1)).strip()
        if not title or not href.startswith("https://"):
            continue
        loc_block = re.search(r"<location\b[^>]*>([\s\S]*?)</location>", block, re.I)
        loc = _tag(loc_block.group(1), "name") if loc_block else ""
        yield _job(title, company, loc, href, C.parse_date(_tag(block, "updated")), _tag(block, "description"),
                   "", "careers:homerun", sal if re.search(r"\d", sal := _tag(block, "salary_indication")) else "")


# ── HiBob ────────────────────────────────────────────────────────────────
def read_hibob(info, company, kw):
    t = info["tenant"]
    origin = f"https://{t}.careers.hibob.com"
    data = _get_json(f"{origin}/api/job-ad", headers={"Accept": "application/json", "companyidentifier": t})
    rows = data.get("jobAdDetails")
    if not isinstance(rows, list):
        raise ValueError("hibob: unexpected response (no jobAdDetails)")
    for r in rows:
        title, jid = _s(r.get("title")), _s(r.get("id"))
        if not title or not jid:
            continue
        site, country = _s(r.get("site")), _s(r.get("country"))
        parts = [site]
        if country and country.lower() not in site.lower():
            parts.append(country)
        if _s(r.get("workspaceTypeId")) == "remote" and "remote" not in site.lower():
            parts.append("Remote")
        desc = "<br>".join(r.get(k) for k in ("description", "responsibilities", "requirements", "benefits")
                           if isinstance(r.get(k), str))
        sal = ""
        if _s(r.get("payTransparencySalaryPayPeriod")).lower() == "annual":
            sal = _salary(r.get("payTransparencyMinSalary"), r.get("payTransparencyMaxSalary"),
                          _s(r.get("payTransparencySalaryCurrency")), "yearly")
        yield _job(title, company, _join(*parts), f"{origin}/jobs/{urllib.parse.quote(jid, safe='')}",
                   C.parse_date(r.get("publishedAt")), desc, _s(r.get("employmentType")), "careers:hibob", sal)


# ── HireHive (Ireland / UK) ──────────────────────────────────────────────
def read_hirehive(info, company, kw):
    origin = f"https://{info['tenant']}.hirehive.com"
    seen = set()
    for page in range(1, MAX_PAGES + 1):
        data = _get_json(f"{origin}/api/v2/jobs?page={page}&page_size=100")
        rows = data.get("items")
        if not isinstance(rows, list):
            raise ValueError("hirehive: unexpected response (no items)")
        for r in rows:
            title, url = _s(r.get("title")), _s(r.get("hosted_url"))
            if not title or not url.startswith("https://") or url in seen:
                continue
            seen.add(url)
            text, country = _s(r.get("location")), _s((r.get("country") or {}).get("name"))
            loc = text if (not country or country.lower() in text.lower()) else _join(text, country)
            d = r.get("description") or {}
            sal = ""
            for tier in r.get("compensation_tiers") or []:
                if isinstance(tier, dict) and tier.get("interval") == "year" and (tier.get("min_value") or tier.get("max_value")):
                    sal = _salary(tier.get("min_value"), tier.get("max_value"), _s(tier.get("currency_code")), "yearly")
                    break
            yield _job(title, company, loc, url, C.parse_date(r.get("published_date")),
                       d.get("html") or d.get("text") if isinstance(d, dict) else "", "", "careers:hirehive", sal)
        if (data.get("meta") or {}).get("has_next_page") is False or len(rows) < 100:
            break


# ── Trakstar Hire (ex-Recruiterbox) ──────────────────────────────────────
def read_trakstar(info, company, kw):
    client = info["client"]
    offset, seen = 0, set()
    for _ in range(MAX_PAGES):
        data = _get_json(f"https://jsapi.recruiterbox.com/v1/openings?client_name={client}&limit=100&offset={offset}")
        rows = data.get("objects")
        if not isinstance(rows, list):
            raise ValueError("trakstar: unexpected response (no objects)")
        for r in rows:
            title = C.clean_text(r.get("title"))
            url = _s(r.get("hosted_url"))
            if not url.startswith("https://") and r.get("id") not in (None, ""):
                url = f"https://{client}.hire.trakstar.com/jobs/{urllib.parse.quote(str(r['id']), safe='')}/"
            if not title or not url or url in seen:
                continue
            seen.add(url)
            loc = r.get("location") if isinstance(r.get("location"), dict) else {}
            place = _join(loc.get("city"), loc.get("state"), loc.get("country"))
            if r.get("allows_remote") is True:
                place = f"Remote ({place})" if place else "Remote"
            yield _job(title, company, place, url, None, r.get("description"), _s(r.get("position_type")),
                       "careers:trakstar")
        if len(rows) < 100:
            break
        offset += len(rows)


# ── Taleez (France) ──────────────────────────────────────────────────────
def read_taleez(info, company, kw):
    data = _get_json(f"https://{info['tenant']}.taleez.com/api/careez")
    rows = data.get("jobs")
    if not isinstance(rows, list):
        raise ValueError("taleez: unexpected response (no jobs)")
    for r in rows:
        title, slug = _s(r.get("label")), _s(r.get("slug"))
        if not title or not slug:
            continue
        loc = r.get("location") if isinstance(r.get("location"), dict) else {}
        place = _join(loc.get("city"), loc.get("region"), loc.get("country"))
        if r.get("remote") is True and "remote" not in place.lower():
            place = _join(place, "Remote")
        yield _job(title, company, place, "https://taleez.com/apply/" + urllib.parse.quote(slug, safe=""),
                   X._epoch(r.get("creationDate") or r.get("publishDate")), "", _s(r.get("contract")),
                   "careers:taleez")


# ── Keka (India) ─────────────────────────────────────────────────────────
def read_keka(info, company, kw):
    origin = f"https://{info['tenant']}.keka.com"
    shell = _html(f"{origin}/careers")
    m = re.search(r"/ats/documents/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/careerportal/",
                  shell, re.I)
    if not m:
        raise ValueError("keka: embedjobs identifier not found on the careers page")
    rows = _get_json(f"{origin}/careers/api/embedjobs/default/active/{m.group(1).lower()}")
    if not isinstance(rows, list):
        raise ValueError("keka: unexpected response (not a list)")
    for r in rows:
        title = C.clean_text(r.get("title"))
        if not title or r.get("id") in (None, ""):
            continue
        locs = []
        for l in r.get("jobLocations") or []:
            if isinstance(l, dict):
                lab = _join(l.get("city"), l.get("countryName")) or _s(l.get("name"))
                if lab and lab not in locs:
                    locs.append(lab)
        yield _job(title, company, "; ".join(locs),
                   f"{origin}/careers/jobdetails/{urllib.parse.quote(str(r['id']), safe='')}",
                   C.parse_date(r.get("publishedOn")), r.get("description"), "", "careers:keka")


# ── Darwinbox (India) ────────────────────────────────────────────────────
def read_darwinbox(info, company, kw):
    origin, cid = f"https://{info['host']}", info["company_id"]
    seen = set()
    for page in range(1, MAX_PAGES + 1):
        data = _get_json(f"{origin}/ms/candidateapi/job/alljobs?companyId={cid}",
                         headers={"Accept": "application/json"},
                         data={"companyId": cid, "page": page, "sort_option": "new", "limit": 50})
        if data.get("status") != "success" or not isinstance(data.get("data"), list):
            raise ValueError("darwinbox: unexpected response")
        for r in data["data"]:
            title = C.clean_text(htmllib.unescape(str(r.get("title") or "")))
            if not title or r.get("id") in (None, ""):
                continue
            url = f"{origin}/ms/candidatev2/{cid}/careers/jobDetails/{urllib.parse.quote(str(r['id']), safe='')}"
            if url in seen:
                continue
            seen.add(url)
            tips = r.get("tool_tip_locations") if isinstance(r.get("tool_tip_locations"), list) else []
            locs = []
            for l in (tips or [r.get("locations")]):
                if isinstance(l, str):
                    lab = re.sub(r"\s+", " ", htmllib.unescape(l)).replace(" ,", ",").strip()
                    if lab and lab not in locs:
                        locs.append(lab)
            posted = X._epoch(r["posted_on"]) if isinstance(r.get("posted_on"), (int, float)) and r["posted_on"] > 0 \
                else C.parse_date(r.get("created_on"))
            sal = ""
            if str(r.get("salary_timeframe") or "").strip().lower() == "annual":
                sal = _salary(r.get("salary_min"), r.get("salary_max"), _s(r.get("salary_currency")), "yearly")
            yield _job(title, company, "; ".join(locs), url, posted, r.get("jd"), "", "careers:darwinbox", sal)
        if len(data["data"]) < 50:
            break


# ── TurboHire (India) ────────────────────────────────────────────────────
TH_API = "https://thapi.azurewebsites.net"


def read_turbohire(info, company, kw):
    t = info["tenant"]
    origin = f"https://{t}.turbohire.co"
    tok = _get_json(f"{TH_API}/api/token/noauth",
                    headers={"Accept": "application/json", "Origin": origin, "Referer": origin + "/"})
    token = _s(tok.get("access_token"))
    if not token:
        raise ValueError("turbohire: no anonymous token")
    auth = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    org = _s(_get_json(f"{TH_API}/api/publicorganizations?accountName={t}", headers=auth).get("OrgID"))
    if not re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", org, re.I) or set(org) <= {"0", "-"}:
        raise ValueError(f"turbohire: no organisation id for '{t}'")
    data = _get_json(f"{TH_API}/api/careerpagev2/filteredjobs?orgId={org}&pageType=0", headers=auth, data={})
    if not isinstance(data.get("Result"), list):
        raise ValueError("turbohire: unexpected response (no Result)")
    seen = set()
    for r in data["Result"]:
        title = C.clean_text(htmllib.unescape(str(r.get("JobTitle") or "")))
        jid = r.get("JobIdObfuscated")
        if not title or jid in (None, ""):
            continue
        url = f"{origin}/job/publicjobs/{urllib.parse.quote(urllib.parse.unquote(str(jid)), safe='')}"
        if url in seen:
            continue
        seen.add(url)
        sites, locs = r.get("Location"), []
        if isinstance(sites, str):
            try:
                sites = json.loads(sites)
            except ValueError:
                sites = [] if sites.strip()[:1] in "[{" else [{"Address": sites}]
        for s in sites if isinstance(sites, list) else []:
            a = C.clean_text(htmllib.unescape(s.get("Address"))) if isinstance(s, dict) and isinstance(s.get("Address"), str) else ""
            if a and a not in locs:
                locs.append(a)
        name = company
        if r.get("ShowClientName") is True and _s(r.get("ClientName")) and _s(r.get("ClientName")) != "[REDACTED]":
            name = _s(r.get("ClientName"))
        yield _job(title, name, "; ".join(locs), url, C.parse_date(r.get("PublishedDate")), r.get("JobDescV2"), "",
                   "careers:turbohire")


# ── Zoho Recruit ─────────────────────────────────────────────────────────
def read_zoho(info, company, kw):
    origin = f"https://{info['host']}"
    page = _html(f"{origin}/jobs/Careers")
    value = None
    for tag in re.findall(r"<input\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>", page, re.I):
        if re.search(r"\sid\s*=\s*[\"']?jobs[\"'\s/>]", tag, re.I):
            v = re.search(r"\svalue\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag, re.I)
            value = (v.group(1) if v.group(1) is not None else v.group(2)) if v else ""
            break
    if value is None:
        raise ValueError("zoho-recruit: no id=\"jobs\" data on the careers page (legacy site?)")
    records = json.loads(htmllib.unescape(value))
    seen = set()
    for r in records if isinstance(records, list) else []:
        if not isinstance(r, dict) or r.get("Is_Locked") is True or r.get("Publish") is False:
            continue
        title = _s(r.get("Posting_Title")) or _s(r.get("Job_Opening_Name"))
        rid = str(r.get("id") or "").strip()
        if not title or not rid:
            continue
        url = f"{origin}/jobs/Careers/{urllib.parse.quote(rid, safe='')}"
        if url in seen:
            continue
        seen.add(url)
        parts = [r.get("City"), r.get("State"), r.get("Country")] + (["Remote"] if r.get("Remote_Job") is True else [])
        yield _job(title, company, _join(*parts), url, C.parse_date(r.get("Date_Opened")), r.get("Job_Description"),
                   _s(r.get("Job_Type")), "careers:zoho-recruit")


# ── SchoolSpring (US school districts) ───────────────────────────────────
def read_schoolspring(info, company, kw):
    host = info["host"]
    seen = set()
    for page in range(1, MAX_PAGES + 1):
        q = urllib.parse.urlencode({"domainName": host, "keyword": "", "location": "", "category": "",
                                    "gradelevel": "", "jobtype": "", "organization": "", "swLat": "", "swLon": "",
                                    "neLat": "", "neLon": "", "page": page, "size": 100,
                                    "sortDateAscending": "false"})
        data = _get_json(f"https://api.schoolspring.com/api/Jobs/GetPagedJobsWithSearch?{q}")
        if not data:
            break
        if data.get("success") is not True:
            raise ValueError("schoolspring: API error " + str(data.get("message", "")))
        rows = (data.get("value") or {}).get("jobsList")
        if not isinstance(rows, list):
            raise ValueError("schoolspring: unexpected response (no jobsList)")
        fresh = 0
        for r in rows:
            jid, title = str(r.get("jobId") or "").strip(), C.clean_text(r.get("title"))
            if not jid.isdigit() or not title:
                continue
            url = f"https://{host}/?jobid={jid}"
            if url in seen:
                continue
            seen.add(url)
            fresh += 1
            yield _job(title, company, _join(C.clean_text(r.get("location")), C.clean_text(r.get("employer")), sep=" - "),
                       url, C.parse_date(r.get("displayDate")), "", "", "careers:schoolspring")
        if len(rows) < 100 or not fresh:
            break


# ── softgarden (Germany) — public widget page ────────────────────────────
def _sg_date(s):
    s = (s or "").strip()
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$", s)   # M/D/Y
    d = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{2,4})$", s)  # D.M.Y
    if m:
        mo, da, y = m.groups()
    elif d:
        da, mo, y = d.groups()
    else:
        return None
    y = int(y) + (2000 if int(y) < 100 else 0)
    try:
        import datetime as dt
        return dt.date(y, int(mo), int(da))
    except ValueError:
        return None


def read_softgarden(info, company, kw):
    widget = info["widget"]
    page = _html(widget)
    seen = set()
    for block in re.split(r'<div class="matchElement" id="job_id_', page)[1:]:
        jid = re.match(r'^(\d+)"', block)
        link = re.search(r'<a href="([^"]*/job/[^"]+)"[^>]*>([\s\S]*?)</a>', block)
        if not jid or not link or jid.group(1) in seen:
            continue
        title = C.clean_text(link.group(2))
        if not title:
            continue
        seen.add(jid.group(1))
        cities = []
        for c in re.findall(r'class="location-view-item"[^>]*>([\s\S]*?)</span>', block):
            c = C.clean_text(c)
            if c and c not in cities:
                cities.append(c)
        dm = re.search(r'class="matchValue date"[^>]*>([\s\S]*?)</div>', block)
        yield _job(title, company, " / ".join(cities), urllib.parse.urljoin(widget, htmllib.unescape(link.group(1))),
                   _sg_date(C.clean_text(dm.group(1)) if dm else ""), "", "", "careers:softgarden")


# ── rexx systems (Germany) — public job list page, own domains ───────────
def read_rexx(info, company, kw):
    list_url, host = info["list_url"], urllib.parse.urlparse(info["list_url"]).hostname
    seen, ids, jobs, start, page_size = set(), [], [], 0, 0
    first_html = ""
    for page in range(MAX_PAGES):
        url = f"{list_url}?start={start}" if start else list_url
        try:
            page_html = _html(url)
        except (ValueError, OSError):
            if page == 0:
                raise
            break  # later page failed: keep what was read
        if page == 0:
            first_html = page_html
        starts = [m.start() for m in re.finditer(
            r"<(?:article|div)\b[^>]*\bclass=[\"'][^\"']*\bjoboffer_container\b[^\"']*[\"'][^>]*>", page_html, re.I)]
        if page == 0:
            page_size = len(starts)
            if not starts and not re.search(r"\bid=[\"']joboffers[\"']", page_html, re.I):
                raise ValueError("rexx: not a rexx job list page (no #joboffers)")
        fresh = 0
        for i, s in enumerate(starts):
            card = page_html[s: starts[i + 1] if i + 1 < len(starts) else None]
            for a in re.finditer(r"<a\b[^>]*\bhref=[\"']([^\"']+)[\"'][^>]*>([\s\S]*?)</a>", card, re.I):
                link = urllib.parse.urljoin(url, htmllib.unescape(a.group(1)).strip()).split("#")[0]
                m = re.search(r"-j(\d+)\.html$", urllib.parse.urlparse(link).path, re.I)
                if not m or urllib.parse.urlparse(link).hostname != host:
                    continue
                title = C.clean_text(a.group(2))
                if not title or m.group(1) in seen:
                    break
                seen.add(m.group(1))
                st = re.search(r"<span\b[^>]*\bclass=[\"'][^\"']*\bjob_standort\b[^\"']*[\"'][^>]*>([\s\S]*?)</span>", card, re.I)
                loc = C.clean_text(st.group(1)) if st else ""
                if not loc:
                    boxes = [C.clean_text(b) for b in re.findall(
                        r"<div\b[^>]*\bclass=[\"'][^\"']*\bjoboffer_informations\b[^\"']*[\"'][^>]*>([^<]*)</div>", card, re.I)]
                    boxes = [b for b in boxes if b]
                    loc = boxes[-1] if boxes else ""
                jobs.append(_job(title, company, loc, link, None, "", "", "careers:rexx"))
                ids.append(m.group(1))
                fresh += 1
                break
        start += len(starts)
        if not starts or len(starts) < page_size or not fresh:
            break
    # dates come from the page's RSS/Atom feed, if it has one
    feed = None
    for tag in re.findall(r"<link\b[^>]*>", first_html, re.I):
        if re.search(r"rel=[\"']alternate[\"']", tag, re.I) and re.search(r"application/(?:atom|rss)\+xml", tag, re.I):
            h = re.search(r"href=[\"']([^\"']+)", tag)
            if h:
                f = urllib.parse.urljoin(list_url, htmllib.unescape(h.group(1)).strip())
                if urllib.parse.urlparse(f).hostname == host:
                    feed = f
                    break
    if feed and jobs:
        try:
            xml = FETCH(feed, headers={"Accept": "application/atom+xml, application/rss+xml, application/xml"})
            dates = {}
            for block in re.findall(r"<(entry|item)\b[^>]*>([\s\S]*?)</\1>", xml, re.I):
                b = block[1]
                for href in re.findall(r"<link\b[^>]*\bhref=[\"']([^\"']+)", b) + re.findall(r"<link\b[^>]*>([^<]+)</link>", b):
                    m = re.search(r"-j(\d+)\.html", href)
                    if m:
                        d = C.parse_date(_tag(b, "updated") or _tag(b, "published") or _tag(b, "pubDate"))
                        if d and m.group(1) not in dates:
                            dates[m.group(1)] = d
                        break
            for j, i in zip(jobs, ids):
                if i in dates:
                    j["posted_at"] = dates[i].isoformat()
        except (ValueError, OSError):
            pass
    yield from jobs


# ── Factorial (Spain / Europe) — public board page ───────────────────────
FACTORIAL_DOMAINS = ("factorial.ae", "factorial.be", "factorial.ch", "factorial.co", "factorial.com", "factorial.es",
                     "factorial.fr", "factorial.it", "factorial.ke", "factorial.mx", "factorial.pl", "factorial.rs",
                     "factorialhr.ar", "factorialhr.cl", "factorialhr.co", "factorialhr.co.uk", "factorialhr.com",
                     "factorialhr.com.ar", "factorialhr.com.br", "factorialhr.com.de", "factorialhr.de",
                     "factorialhr.pt")


def _attr(tag, name):
    m = re.search(rf"\s{name}=(?:'([^']*)'|\"([^\"]*)\")", tag)
    return htmllib.unescape(m.group(1) if m.group(1) is not None else m.group(2)) if m else ""


def read_factorial(info, company, kw):
    origin = info["origin"]
    tenant_host = urllib.parse.urlparse(origin).hostname
    page = _html(origin + "/")
    by_url = {}
    parts = re.split(r"data-target=['\"]job-filters\.officeGroup['\"]", page)
    for i, part in enumerate(parts):
        h3 = re.search(r"<h3[^>]*>([\s\S]*?)</h3>", part) if i else None
        heading = C.clean_text(h3.group(1)) if h3 else ""
        for card in re.split(r"<li\s+class=['\"]job-offer-item\b", part)[1:]:
            tag = card[: card.find(">") + 1]
            url = _attr(tag, "data-job-postings-url")
            pu = urllib.parse.urlparse(url)
            if pu.scheme != "https" or "/job_posting/" not in pu.path:
                continue
            if pu.hostname and pu.hostname.split(".")[0] != tenant_host.split(".")[0]:
                continue
            tm = re.search(r"factorial__headingFontFamily[^>]*>([\s\S]*?)</", card)
            title = C.clean_text(tm.group(1)) if tm else ""
            if not title:
                continue
            office = heading or re.sub(r"^city:", "", _attr(tag, "data-location-key"))
            e = by_url.setdefault(url, {"title": title, "offices": [], "remote": False})
            if office and office not in e["offices"]:
                e["offices"].append(office)
            e["remote"] = e["remote"] or _attr(tag, "data-is-remote") == "true"
    if not by_url and "/job_posting/" in page:
        raise ValueError("factorial: page links to job postings but none parsed (markup changed)")
    for url, e in by_url.items():
        loc = " / ".join(e["offices"])
        if e["remote"] and "remote" not in loc.lower():
            loc = _join(loc, "Remote", sep=" · ")
        yield _job(e["title"], company, loc, url, None, "", "", "careers:factorial")


# ── Comeet (Israel / global) ─────────────────────────────────────────────
def _comeet_rows(rows, company):
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        url = next((u for u in (r.get("url_active_page"), r.get("url_comeet_hosted_page"))
                    if isinstance(u, str) and u.startswith("https://")), "")
        title = _s(r.get("name"))
        if not title or not url:
            continue
        loc = r.get("location") if isinstance(r.get("location"), dict) else {}
        place = _s(loc.get("name"))
        if loc.get("is_remote") and "remote" not in place.lower():
            place = _join(place, "Remote")
        yield _job(title, company, place, url, C.parse_date(r.get("time_updated")), "",
                   _s(r.get("employment_type")), "careers:comeet")


def read_comeet(info, company, kw):
    if info.get("api"):  # a full careers-api URL with its token
        yield from _comeet_rows(_get_json(info["api"]), company)
        return
    page = _html(f"https://www.comeet.com/jobs/{info['slug']}/{info['uid']}")
    m = re.search(r"COMPANY_POSITIONS_DATA\s*=\s*(\[[\s\S]*?\]);\s*\n", page)
    if not m:
        raise ValueError("comeet: positions data not found on the careers page")
    yield from _comeet_rows(json.loads(m.group(1)), company)


# ── Dover (US startups) ──────────────────────────────────────────────────
def _dover_loc(l):
    if not isinstance(l, dict):
        return ""
    opt = l.get("location_option") if isinstance(l.get("location_option"), dict) else {}
    place = _s(opt.get("display_name")) or _s(l.get("name"))
    t = str(l.get("location_type") or "").upper()
    if t == "REMOTE":
        return f"Remote ({place})" if place else "Remote"
    if t == "HYBRID":
        return f"{place} (Hybrid)" if place else "Hybrid"
    return place


def read_dover(info, company, kw):
    board, comp = info.get("board"), info.get("company") or company
    if info.get("slug"):
        look = _get_json(f"https://app.dover.com/api/v1/careers-page-slug/{urllib.parse.quote(info['slug'])}")
        board = _s(look.get("id")).lower()
        comp = _s(look.get("name")) or comp
        if not re.match(r"^[0-9a-f-]{36}$", board):
            raise ValueError("dover: slug lookup returned no board id")
    seg = urllib.parse.quote(comp, safe="")
    for page in range(5):
        data = _get_json(f"https://app.dover.com/api/v1/careers-page/{board}/jobs?limit=300&offset={page * 300}")
        rows = data.get("results")
        if not isinstance(rows, list):
            raise ValueError("dover: unexpected response (no results)")
        for r in rows:
            if r.get("is_published") is False or r.get("is_sample") is True:
                continue
            title, jid = _s(r.get("title")), _s(r.get("id"))
            if not title or not jid:
                continue
            locs = sorted(r.get("locations") or [], key=lambda l: not (isinstance(l, dict) and l.get("is_primary")))
            loc = " · ".join(dict.fromkeys(x for x in map(_dover_loc, locs) if x))
            if not loc and str(r.get("workplace_type") or "").upper() == "REMOTE":
                loc = "Remote"
            yield _job(title, company, loc, f"https://app.dover.com/apply/{seg}/{urllib.parse.quote(jid, safe='')}",
                       None, "", "", "careers:dover")
        if len(rows) < 300 or not data.get("next"):
            break


# ── registry ─────────────────────────────────────────────────────────────
_VENDOR = {"www", "app", "api", "help", "blog", "static", "cdn", "status", "support", "docs", "mail", "feed",
           "feeds", "accounts", "apply", "jsapi", "files", "aide", "developers", "404"}


def _tenant(name, label):
    return None if label.lower() in _VENDOR else {name: label.lower()}


def _sg_widget(g):
    origin, path = g[0], g[1] or ""
    if re.search(r"/widgets/jobs/?$", path):
        return {"widget": "https://" + origin + path.rstrip("/")}
    lang = re.match(r"^/([a-z]{2})(/|$)", path)
    return {"widget": f"https://{origin}/{lang.group(1) if lang else 'de'}/widgets/jobs"}


def _factorial_origin(g):
    host, tenant, domain = g[0].lower(), g[1].lower(), g[2].lower()
    if tenant in _VENDOR or domain not in FACTORIAL_DOMAINS:
        return None
    return {"origin": f"https://{tenant}.{'factorial.com' if domain == 'factorialhr.com' else domain}"}


def _rexx_list(g):
    host, path = g[0], g[1] or "/"
    if path.endswith("/"):
        path += "stellenangebote.html"
    return {"list_url": f"https://{host}{path}"}


# (name, regex, info builder, confidence) — order matters: first match wins
DETECTORS = [
    ("join", re.compile(r"^https?://(?:www\.)?join\.com/companies/([\w.-]+)", re.I),
     lambda g: {"slug": g[0]}, "api"),
    ("applicantpro", re.compile(r"^https?://([a-z0-9][a-z0-9-]*)\.applicantpro\.com", re.I),
     lambda g: _tenant("tenant", g[0]), "api"),
    ("applicantpro", re.compile(r"^https?://www\.applicantpro\.com/openings/([a-z0-9][a-z0-9-]*)", re.I),
     lambda g: _tenant("tenant", g[0]), "api"),
    ("homerun", re.compile(r"^https?://feed\.homerun\.co/([a-z0-9][a-z0-9-]*)", re.I),
     lambda g: {"slug": g[0].lower()}, "api"),
    ("homerun", re.compile(r"^https?://([a-z0-9][a-z0-9-]*)\.homerun\.co(?:[/?#]|$)", re.I),
     lambda g: _tenant("slug", g[0]), "api"),
    ("hibob", re.compile(r"^https?://([a-z0-9][a-z0-9-]*)\.careers\.hibob\.com", re.I),
     lambda g: _tenant("tenant", g[0]), "api"),
    ("hirehive", re.compile(r"^https?://([a-z0-9][a-z0-9-]*)\.hirehive\.com", re.I),
     lambda g: _tenant("tenant", g[0]), "api"),
    ("trakstar", re.compile(r"^https?://([a-z0-9][a-z0-9-]*)\.(?:hire\.trakstar|recruiterbox)\.com", re.I),
     lambda g: _tenant("client", g[0]), "api"),
    ("taleez", re.compile(r"^https?://([a-z0-9][a-z0-9-]*)\.taleez\.com", re.I),
     lambda g: _tenant("tenant", g[0]), "api"),
    ("keka", re.compile(r"^https?://([a-z0-9][a-z0-9-]*)\.keka\.com", re.I),
     lambda g: _tenant("tenant", g[0]), "api"),
    ("darwinbox", re.compile(r"^https?://([a-z0-9][a-z0-9-]*\.darwinbox\.(?:in|com))/ms/candidatev2/([a-z0-9_-]+)/careers", re.I),
     lambda g: {"host": g[0].lower(), "company_id": g[1]}, "guess"),
    ("turbohire", re.compile(r"^https?://([a-z0-9][a-z0-9-]*)\.turbohire\.co(?:[/?#]|$)", re.I),
     lambda g: _tenant("tenant", g[0]), "guess"),
    ("zoho-recruit", re.compile(r"^https?://([a-z0-9][a-z0-9-]*\.zohorecruit\.(?:com\.au|com\.cn|com|ca|eu|in|jp|sa))(?:[/?#]|$)", re.I),
     lambda g: {"host": g[0].lower()}, "html"),
    ("prevueaps", re.compile(r"^https?://([a-z0-9][a-z0-9-]*)\.prevueaps\.ca", re.I),
     lambda g: _tenant("tenant", g[0]), "api"),
    ("schoolspring", re.compile(r"^https?://([a-z0-9][a-z0-9-]*\.schoolspring\.com)", re.I),
     lambda g: None if g[0].lower().split(".")[0] in ("www", "api") else {"host": g[0].lower()}, "api"),
    ("softgarden", re.compile(r"^https?://((?:[\w-]+\.)?softgarden\.io)(/[^?#]*)?", re.I), _sg_widget, "html"),
    ("factorial", re.compile(r"^https?://(([a-z0-9][a-z0-9-]*)\.(factorial(?:hr)?\.[a-z.]+?))(?:[/?#:]|$)", re.I),
     _factorial_origin, "html"),
    ("comeet", re.compile(r"^(https://www\.comeet\.co/careers-api/[^\s#]+)", re.I), lambda g: {"api": g[0]}, "html"),
    ("comeet", re.compile(r"^https?://(?:www\.)?comeet\.(?:com|co)/jobs/([\w-]+)/([0-9A-F]{2}\.[0-9A-F]{3})", re.I),
     lambda g: {"slug": g[0], "uid": g[1].upper()}, "html"),
    ("dover", re.compile(r"^https?://app\.dover\.com/([^/?#]+)/careers/([0-9a-f-]{36})", re.I),
     lambda g: {"company": urllib.parse.unquote(g[0]), "board": g[1].lower()}, "api"),
    ("dover", re.compile(r"^https?://app\.dover\.com/jobs/([A-Za-z0-9][\w-]*)", re.I),
     lambda g: {"slug": g[0]}, "api"),
    # rexx runs on the employer's own domain; detect the hosted subdomain and the list page name
    ("rexx", re.compile(r"^https?://([\w.-]+\.rexx-systems\.com)(/[^?#]*)?", re.I), _rexx_list, "html"),
    ("rexx", re.compile(r"^https?://([\w.-]+)(/(?:[\w-]+/)*stellenangebote\.html)", re.I), _rexx_list, "html"),
]

READERS = {
    "join": read_join, "applicantpro": read_applicantpro, "homerun": read_homerun, "hibob": read_hibob,
    "hirehive": read_hirehive, "trakstar": read_trakstar, "taleez": read_taleez, "keka": read_keka,
    "darwinbox": read_darwinbox, "turbohire": read_turbohire, "zoho-recruit": read_zoho,
    "prevueaps": read_prevueaps, "schoolspring": read_schoolspring, "softgarden": read_softgarden,
    "rexx": read_rexx, "factorial": read_factorial, "comeet": read_comeet, "dover": read_dover,
}

CONFIDENCE = {}
for _d in DETECTORS:
    CONFIDENCE.setdefault(_d[0], _d[3])


def detect_more(url):
    """(ats, info) for a careers URL this module can read, else (None, None)."""
    u = (url or "").strip()
    for name, rx, build, _ in DETECTORS:
        m = rx.match(u)
        if m:
            info = build(m.groups())
            if info:
                return name, info
    return None, None
