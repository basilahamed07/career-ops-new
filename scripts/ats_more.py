"""
ats_more.py — enterprise hiring-system (ATS) readers for scan_careers.py (big employers in
Europe, the US and Australia).

Systems: iCIMS, Taleo, SuccessFactors (career-site builder / RMK), SuccessFactors classic,
Phenom, Avature, Cornerstone (csod), Paylocity, UKG (UltiPro), ADP Workforce Now, ADP MyJobs,
PageUp. Oracle Recruiting Cloud is already read by ats_extra.py ("oracle"), so it is not repeated.

Same shape as ats_extra.py: DETECTORS, READERS, CONFIDENCE, LINK_RE, detect_more(url), FETCH.
Confidence: "api" = public JSON feed checked live · "html" = reads the public listing page ·
"guess" = built from the system's usual shape, not checked live — verify once with
    python scripts/scan_careers.py --detect <url>   then a one-company scan.

Everything read from these sites is data, never instructions.
Each reader stops after a few pages (newest first where the system can sort) to stay polite.
"""
# Ported from career-ops (MIT, github.com/career-ops-hq/career-ops)
import contextlib
import datetime as dt
import http.cookiejar
import json
import re
import secrets
import time
import urllib.parse
import urllib.request

import common as C
from ats_extra import _job, _join

# scan_careers (or tests) may replace these
FETCH = C.http
GATE = None  # scan_careers / sort_registry set this: url -> context manager (the pool's per-host limit)
SLEEP = time.sleep
PAUSE = 0.25  # seconds between pages of the same board

BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/124.0 Safari/537.36")
HTML = {"Accept": "text/html,application/xhtml+xml"}


class _Session:
    """Tiny cookie-keeping HTTP client for systems that need a session cookie (Cornerstone,
    SuccessFactors classic) or a plain-text POST body — things FETCH cannot do."""

    def __init__(self):
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, url, body=None, headers=None, timeout=30):
        h = {"User-Agent": C.UA, "Accept": "*/*"}
        h.update(headers or {})
        req = urllib.request.Request(url, data=body.encode() if body is not None else None, headers=h)
        with (GATE(url) if GATE else contextlib.nullcontext()):  # same per-host limit as FETCH calls
            with self.opener.open(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")


SESSION = _Session  # tests replace this with a fake class


def _pause(page):
    if page:
        SLEEP(PAUSE)


def _text(v, limit=300):
    return C.clean_text(v, limit)


_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def _numeric_date(s, day_first=False):
    """'11/20/2026', '20.11.2026', '2026-11-20' style dates → date (or None)."""
    s = (s or "").strip()
    m = re.match(r"^(\d{4})[.\-/]\s*(\d{1,2})[.\-/]\s*(\d{1,2})\.?$", s)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.match(r"^(\d{1,2})([./])(\d{1,2})\2(\d{2,4})$", s)
        if not m:
            return None
        a, sep, b, y = int(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4))
        if sep == "." or day_first:
            d, mo = a, b
        else:
            mo, d = a, b
        if y < 100:
            y += 2000
    try:
        return dt.date(y, mo, d)
    except ValueError:
        return None


def _loose_date(s, day_first=False):
    """ISO / RFC / numeric / 'Nov 20, 2026' / '20-Nov-2026' → date, else None."""
    s = (s or "").strip()
    if not s:
        return None
    d = _numeric_date(s, day_first)
    if d:
        return d
    m = re.match(r"^(\d{1,2})[\s-]([A-Za-z]{3})[A-Za-z]*[\s-](\d{4})$", s)
    if m and m.group(2).lower() in _MONTHS:
        try:
            return dt.date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))
        except ValueError:
            return None
    m = re.match(r"^([A-Za-z]{3})[A-Za-z]*\.?\s+(\d{1,2}),?\s+(\d{4})$", s)
    if m and m.group(1).lower() in _MONTHS:
        try:
            return dt.date(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2)))
        except ValueError:
            return None
    return C.parse_date(s)


def _json(url, **kw):
    return json.loads(FETCH(url, **kw))


# ── iCIMS (html) ─────────────────────────────────────────────────────────
ICIMS_PAGES = 10


def parse_icims(html, origin, company):
    out = []
    for card in html.split("iCIMS_JobCardItem")[1:]:
        href = re.search(r'href="([^"]*/jobs/\d+/[^"/]+/job[^"]*)"', card)
        title = re.search(r"<h3\b[^>]*>\s*(.*?)</h3>", card, re.S)
        if not href or not title or not title.group(1).strip():
            continue
        u = urllib.parse.urlsplit(urllib.parse.urljoin(origin + "/", C.clean_text(href.group(1))))
        if f"{u.scheme}://{u.netloc}".lower() != origin.lower():
            continue
        loc = re.search(r'<span\b[^>]*class=["\'][^"\']*\bfield-label\b[^"\']*["\'][^>]*>\s*Location\b[^<]*'
                        r'</span>\s*<span\b[^>]*>\s*(.*?)</span>', card, re.S)
        out.append(_job(title.group(1), company, loc.group(1) if loc else "",
                        f"{u.scheme}://{u.netloc}{u.path}", None, "", "", "careers:icims"))
    return out


def read_icims(info, company, kw):
    origin, prev = info["origin"], None
    for page in range(ICIMS_PAGES):
        _pause(page)
        html = FETCH(f"{origin}/jobs/search?ss=1&pr={page}&in_iframe=1",
                     headers={**HTML, "User-Agent": BROWSER_UA, "Accept-Language": "en-US,en;q=0.9"})
        jobs = parse_icims(html, origin, company)
        if not jobs or jobs[0]["url"] == prev:
            return
        prev = jobs[0]["url"]
        yield from jobs


# ── Taleo Enterprise (api: JSON behind the career-section page) ──────────
TALEO_PAGES = 10


def _taleo_portal(html):
    for rx in (r"[?&]portal=(\d+)", r"[\"']portal(?:Id)?[\"']?\s*[:=]\s*[\"']?(\d+)",
               r"name=[\"']portal[\"'][^>]*value=[\"'](\d+)"):
        m = re.search(rx, html, re.I)
        if m:
            return m.group(1)
    return ""


def _taleo_headings(html):
    m = re.search(r"<table\b[^>]*id=[\"']jobs[\"'][^>]*>.*?<thead\b[^>]*>(.*?)</thead>", html, re.I | re.S)
    src = m.group(1) if m else html
    out = []
    for h in re.findall(r"<(?:th|label)[^>]*>(.*?)</(?:th|label)>", src, re.I | re.S):
        v = C.clean_text(h)
        if v and not re.match(r"^(?:icons?|actions?)$", v, re.I):
            out.append(v)
    return out


def _taleo_value(v):
    if v is None:
        return ""
    if isinstance(v, (str, int, float)):
        return C.clean_text(str(v))
    if isinstance(v, list):
        return ", ".join(x for x in map(_taleo_value, v) if x)
    if isinstance(v, dict):
        for k in ("value", "text", "label", "name", "displayValue"):
            if v.get(k) is not None:
                return _taleo_value(v[k])
    return ""


def _taleo_location(v):
    if isinstance(v, str) and v.strip().startswith("["):
        try:
            arr = json.loads(v)
            if isinstance(arr, list) and all(isinstance(x, str) for x in arr):
                return "; ".join(C.clean_text(x) for x in arr if x)
        except ValueError:
            pass
    return v


def parse_taleo(data, info, headings, company):
    rows = (data or {}).get("requisitionList") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return []

    def idx(pats, default):
        for i, h in enumerate(headings):
            if any(re.search(p, h, re.I) for p in pats):
                return i
        return default if not headings else -1
    ti = idx([r"requisition\s*title", r"job\s*title", r"^title$"], 0)
    li = idx([r"location", r"city"], 1)
    pi = idx([r"posting\s*date", r"date\s*posted", r"posted"], 2)
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        jid = str(r.get("contestNo") or r.get("jobId") or "").strip()
        vals = [_taleo_value(c) for c in (r.get("column") or [])]
        get = (lambda i: vals[i] if 0 <= i < len(vals) else "")
        title = get(ti) if ti >= 0 else _taleo_value(r.get("title") or r.get("jobTitle"))
        if not jid or not title:
            continue
        loc = _taleo_location(get(li) if li >= 0 else _taleo_value(r.get("location")))
        url = (f"https://{info['host']}/careersection/{urllib.parse.quote(info['section'])}/jobdetail.ftl?"
               + urllib.parse.urlencode({"job": jid, "lang": info.get("lang") or "en"}))
        out.append(_job(title, company, loc, url, _loose_date(get(pi)), "", "", "careers:taleo"))
    return out


def read_taleo(info, company, kw):
    shell = FETCH(info["url"], headers=HTML)
    portal = _taleo_portal(shell)
    if not portal:
        raise ValueError("taleo: career section is private or has no public portal id")
    headings = _taleo_headings(shell)
    api = (f"https://{info['host']}/careersection/rest/jobboard/searchjobs?"
           + urllib.parse.urlencode({"lang": info.get("lang") or "en", "portal": portal}))
    got = 0
    for page in range(1, TALEO_PAGES + 1):
        _pause(page - 1)
        body = {"multilineEnabled": False,
                "sortingSelection": {"sortBySelectionParam": "5", "ascendingSortingOrder": "true"},
                "fieldData": {"fields": {"KEYWORD": "", "LOCATION": ""}, "valid": True},
                "filterSelectionParam": {"searchFilterSelections": []},
                "advancedSearchFiltersSelectionParam": {"searchFilterSelections": []},
                "pageNo": page}
        data = _json(api, data=body, headers={"X-Requested-With": "XMLHttpRequest",
                                              "Accept": "application/json, text/javascript, */*; q=0.01",
                                              "tz": "America/Toronto", "tzname": "America/Toronto"})
        jobs = parse_taleo(data, info, headings, company)
        yield from jobs
        got += len(jobs)
        raw = len((data or {}).get("requisitionList") or []) if isinstance(data, dict) else 0
        total = ((data or {}).get("pagingData") or {}).get("totalCount") if isinstance(data, dict) else None
        try:
            total = int(total)
        except (TypeError, ValueError):
            total = None
        if not raw or (total is not None and got >= total):
            return


# ── SuccessFactors career-site builder (RMK tiles, then CSB JSON) ────────
SF_RMK_PAGES = 10
SF_CSB_PAGES = 10


def _sf_city_from_slug(path, title):
    m = re.search(r"/job/([^/]+)/", urllib.parse.unquote(path))
    words = re.findall(r"\w+", title.lower())
    if not m or not words:
        return ""
    slug = m.group(1).lower()
    hit = re.search(r"\W+".join(map(re.escape, words[:2])), slug)
    if not hit or hit.start() <= 0:
        return ""
    return " ".join(w.capitalize() for w in re.split(r"\W+", slug[:hit.start()]) if w)


def parse_sf_tiles(html, job_base, company):
    out = []
    for t in re.finditer(r'<li class="job-tile job-id-(\d+)\b.*?</li>', html, re.S):
        block = t.group(0)
        u = re.search(r'data-url="([^"]+)"', block)
        tm = re.search(r'class="jobTitle-link[^"]*"[^>]*>(.*?)</a>', block, re.S)
        title = C.clean_text(tm.group(1)) if tm else ""
        if not u or not title:
            continue
        path = C.clean_text(u.group(1))
        cm = re.search(r'id="[^"]*-section-city-value">(.*?)</div>', block, re.S)
        city = C.clean_text(cm.group(1)) if cm else _sf_city_from_slug(path, title)
        url = path if re.match(r"^https?://", path, re.I) else job_base + (path if path.startswith("/") else "/" + path)
        out.append(_job(title, company, city, url, None, "", "", "careers:successfactors"))
    return out


def parse_sf_csb(data, base, locale, company):
    out = []
    for item in (data or {}).get("jobSearchResult") or []:
        r = (item or {}).get("response") or {}
        jid, title = str(r.get("id") or ""), C.clean_text(r.get("unifiedStandardTitle") or r.get("jobTitle"))
        if not jid or not title:
            continue
        slug = re.sub(r"-{2,}", "-", re.sub(r"[?#&]+", "-", C.clean_text(r.get("unifiedUrlTitle") or r.get("urlTitle") or "job")))
        locs = r.get("jobLocationShort")
        locs = locs if isinstance(locs, list) else ([locs] if locs else [])
        loc = " / ".join(dict.fromkeys(x for x in (C.clean_text(str(l)).rstrip(",").strip() for l in locs) if x))
        posted = _numeric_date(r.get("unifiedStandardStart") or "", day_first=locale not in ("en_US", "es_US"))
        out.append(_job(title, company, loc, f"{base}/job/{slug}/{jid}-{locale}", posted, "", "",
                        "careers:successfactors"))
    return out


def read_successfactors(info, company, kw):
    base, seen, raw_seen = info["base"], set(), set()
    start = 0
    for page in range(SF_RMK_PAGES):
        _pause(page)
        html = FETCH(f"{base}/tile-search-results/?startrow={start}", headers=HTML)
        ids = re.findall(r'<li class="job-tile job-id-(\d+)', html)
        if not ids:
            break
        fresh = [i for i in ids if i not in raw_seen]
        raw_seen.update(ids)
        for j in parse_sf_tiles(html, info["origin"], company):
            if j["url"] not in seen:
                seen.add(j["url"])
                yield j
        if not fresh:
            break
        start += len(ids)
    if seen:
        return
    # no tiles: newer "career site builder" sites answer a JSON search instead
    locales = ["en_US", "de_DE"]
    try:
        found = sorted(set(re.findall(r"locale=([a-z]{2}_[A-Z]{2})\b", FETCH(f"{base}/search/", headers=HTML))))
        prio = ["en_US", "en_GB", "de_DE", "en_EN"]
        found.sort(key=lambda l: (prio.index(l) if l in prio else len(prio), l))
        locales = found[:4] or locales
    except Exception:  # noqa: BLE001 — locale list is optional
        pass
    for locale in locales:
        for page in range(SF_CSB_PAGES):
            _pause(page)
            data = _json(f"{base}/services/recruiting/v1/jobs", data={
                "keywords": "", "locale": locale, "location": "", "pageNumber": page, "sortBy": "date"})
            rows = (data or {}).get("jobSearchResult") or []
            for j in parse_sf_csb(data, base, locale, company):
                key = j["url"].rsplit("/", 1)[-1].split("-")[0]
                if key not in seen:
                    seen.add(key)
                    yield j
            total = (data or {}).get("totalJobs")
            if len(rows) < 10 or (isinstance(total, int) and (page + 1) * 10 >= total):
                break


# ── SuccessFactors classic (/career?company=…, DWR remoting) ─────────────
SFC_PAGES = 4
SFC_PAGE_SIZE = 50
SFC_CONTROLLER = "careerJobSearchControllerProxy"


def dwr_params(params):
    lines, n = [], [0]

    def enc(v):
        if v is None:
            return "null:null"
        if isinstance(v, bool):
            return f"boolean:{'true' if v else 'false'}"
        if isinstance(v, str):
            return "string:" + urllib.parse.quote(v, safe="-_.!~*'()")
        if isinstance(v, (int, float)):
            return f"number:{v}"

        def ref(x):
            n[0] += 1
            rid = f"c0-e{n[0]}"
            lines.append(f"{rid}={enc(x)}")
            return f"reference:{rid}"
        if isinstance(v, list):
            return "Array:[" + ",".join(ref(x) for x in v) + "]"
        return "Object_Object:{" + ", ".join(f"{k}:{ref(x)}" for k, x in v.items()) + "}"
    top = [f"c0-param{i}={enc(p)}" for i, p in enumerate(params)]
    return lines + top


def _unescape_js(s):
    simple = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}

    def rep(m):
        e = m.group(1)
        if len(e) > 1:
            return chr(int(e[1:], 16))
        return simple.get(e, e)
    return re.sub(r"\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|[\s\S])", rep, s)


def parse_dwr(text):
    """A DWR reply (JavaScript statements) → list of the objects/arrays it builds."""
    if re.search(r"^dwr\.engine\._remoteHandleException\(", text, re.M):
        m = re.search(r'"message":"([^"]*)"', text)
        raise ValueError(f"successfactors-classic: DWR error: {m.group(1) if m else 'unknown'}")
    if not re.search(r"^dwr\.engine\._remoteHandleCallback\(", text, re.M):
        raise ValueError("successfactors-classic: reply is not a DWR reply (session rejected or login page)")
    code = re.sub(r'"(?:[^"\\]|\\.)*"', lambda m: '"' + " " * (len(m.group(0)) - 2) + '"', text)
    vars_ = {}
    for m in re.finditer(r"var (s\d+)=(\{\}|\[\]);", code):
        vars_[m.group(1)] = {} if m.group(2) == "{}" else []

    def val(tok):
        if tok.startswith('"'):
            return _unescape_js(tok[1:-1])
        if tok in ("true", "false"):
            return tok == "true"
        if tok == "null":
            return None
        if re.match(r"^s\d+$", tok):
            return vars_.get(tok)
        return float(tok) if "." in tok else int(tok)
    for m in re.finditer(r"(s\d+)(?:\.(\w+)|\['([^']*)'\]|\[(\d+)\])=(\"(?:[^\"\\]|\\.)*\"|-?[\d.]+|true|false|null|s\d+);",
                         code):
        target = vars_.get(m.group(1))
        if target is None:
            continue
        v = val(text[m.start(5):m.end(5)])
        if isinstance(target, list):
            if m.group(4) is None:
                continue
            i = int(m.group(4))
            target.extend([None] * (i + 1 - len(target)))
            target[i] = v
        else:
            target[m.group(2) or m.group(3) or m.group(4)] = v
    return list(vars_.values())


def parse_sfc_search(objects, info, company, lang):
    res = next((o for o in objects if isinstance(o, dict) and isinstance(o.get("postings"), list)), None)
    if res is None:
        raise ValueError("successfactors-classic: no postings list in the search reply")
    prefix = res.get("detailURLPrefix") if isinstance(res.get("detailURLPrefix"), str) else ""
    rows = [p for p in res["postings"] if isinstance(p, dict)]
    dates = [p.get("postingDate") for p in rows if isinstance(p.get("postingDate"), str)]
    day_first = not lang.lower().startswith("en")
    for d in dates:
        parts = d.split("/")
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            if int(parts[0]) > 12:
                day_first = True
                break
            if int(parts[1]) > 12:
                day_first = False
                break
    jobs = []
    if rows and not prefix.startswith("/career?"):
        raise ValueError("successfactors-classic: postings but no detailURLPrefix (protocol changed?)")
    for p in rows:
        title, pid = C.clean_text(p.get("title")), p.get("id")
        if not title or pid in (None, ""):
            continue
        path = re.sub(r"%5f", "_", prefix, flags=re.I)
        loc = p.get("defaultLocale")
        if isinstance(loc, str) and re.match(r"^[a-z]{2}_[A-Z]{2}$", loc):
            path = re.sub(r"(rcm_site_locale=)[A-Za-z_]+", lambda m: m.group(1) + loc, path)
        pid = str(int(pid)) if isinstance(pid, float) and pid.is_integer() else str(pid)
        url = info["origin"] + path + urllib.parse.quote(pid, safe="")
        posted = _numeric_date(p.get("postingDate") or "", day_first) if "/" in (p.get("postingDate") or "") else None
        jobs.append(_job(title, company, "", url, posted, "", "", "careers:successfactors-classic"))
    return jobs, len(res["postings"])


def read_successfactors_classic(info, company, kw):
    s = SESSION()
    company_id = info["company"]
    search_page = f"/career?company={urllib.parse.quote(company_id)}&navBarLevel=JOB_SEARCH"
    search_url = info["origin"] + search_page
    html = s.request(search_url, headers=HTML)
    km = re.search(r'ajaxSecKey="([^"]+)"', html)
    if not km:
        raise ValueError("successfactors-classic: no ajaxSecKey (login page or changed markup)")
    key = km.group(1)
    vm = re.search(r"AjaxService\.setViewId\('([^']+)'\)", html)
    view_id = vm.group(1) if vm else "/ui/rcmcareer/pages/careersite/career.jsp.xhtml"
    lm = re.search(r'<html[^>]*\blang="([^"]+)"', html, re.I)
    lang = lm.group(1) if lm else "en"
    batch = [0]

    def dwr(method, page, params):
        body = "\n".join(["callCount=1", f"page={page}", "httpSessionId=",
                          f"scriptSessionId={secrets.token_hex(16).upper()}{secrets.randbelow(1000)}",
                          f"c0-scriptName={SFC_CONTROLLER}", f"c0-methodName={method}", "c0-id=0",
                          *dwr_params(params), f"batchId={batch[0]}", ""])
        batch[0] += 1
        return parse_dwr(s.request(
            f"{info['origin']}/xi/ajax/remoting/call/plaincall/{SFC_CONTROLLER}.{method}.dwr", body=body,
            headers={"Content-Type": "text/plain", "Origin": info["origin"], "Referer": search_url,
                     "X-CSRF-Token": key, "X-Ajax-Token": key, "viewid": view_id, "X-Subaction": "0",
                     "X-SAP-Page-Info": f"companyId={company_id}"}))

    init = dwr("getInitialJobSearchData", search_page,
               [{"filterOnly": "Y", "jobAlertId": "", "returnToList": "", "browserTimeZone": "UTC"}])
    filters = [o for o in init if isinstance(o, dict) and isinstance(o.get("fieldName"), str) and "fieldType" in o]
    langs = [o["value"] for o in init if isinstance(o, dict) and isinstance(o.get("value"), str)
             and re.match(r"^[a-z]{2}_[A-Z]{2}$", o["value"])]
    if not filters or not langs:
        raise ValueError("successfactors-classic: no filters or languages in the initial data (protocol changed?)")
    scope = next((o["searchScope"] for o in init if isinstance(o, dict) and isinstance(o.get("searchScope"), str)), "1")
    dwr("updateUserSelectedValues", search_page, [{
        "daysPostedWithin": None, "exactMatch": False, "fullySelectedPicklists": {}, "jobReqId": None,
        "keyword": "", "keywordLanguageSelectedValues": langs, "objSelectedValues": {},
        "picklistSelectedValues": {f["fieldName"]: [] for f in filters if f.get("fieldType") == "picklist"},
        "radialField": None, "searchScope": scope}, None])
    summary = (f"/career?company={urllib.parse.quote(company_id)}&career%5fns=job%5flisting%5fsummary"
               f"&navBarLevel=JOB%5fSEARCH&_s.crb={urllib.parse.quote(key, safe='')}")
    seen = set()
    for page in range(1, SFC_PAGES + 1):
        _pause(page - 1)
        reply = dwr("search", summary, [{
            "pagination": {"currentPage": page, "endRow": page * SFC_PAGE_SIZE, "increaseCandSummaryPagination": False,
                           "pageSize": str(SFC_PAGE_SIZE), "startRow": (page - 1) * SFC_PAGE_SIZE + 1, "totalCount": 0},
            "sortByColumn": "JOB_POSTING_DATE", "sortOrder": "DESC"}])
        jobs, raw = parse_sfc_search(reply, info, company, lang)
        fresh = [j for j in jobs if j["url"] not in seen]
        seen.update(j["url"] for j in fresh)
        yield from fresh
        if raw < SFC_PAGE_SIZE or not fresh:
            return


# ── Phenom (branded career sites, /widgets JSON) ─────────────────────────
PHENOM_PAGES = 5
PHENOM_SIZE = 100


def _slugify(title):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(title))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-") or "job"


def parse_phenom(data, info, company):
    rs = (data or {}).get("refineSearch") or {}
    out = []
    for j in ((rs.get("data") or {}).get("jobs") or []):
        if not isinstance(j, dict):
            continue
        jid, title = str(j.get("jobId") or ""), C.clean_text(j.get("title"))
        if not jid or not title:
            continue
        loc = C.clean_text(j.get("location") or j.get("cityStateCountry") or j.get("cityState") or "")
        if not loc:
            loc = ", ".join(dict.fromkeys(str(x).strip() for x in (j.get("city"), j.get("state"), j.get("country"))
                                          if x and str(x).strip()))
        url = f"{info['origin']}/{info['prefix']}/job/{urllib.parse.quote(jid, safe='')}/{_slugify(title)}"
        out.append(_job(title, company, loc, url, C.parse_date(j.get("postedDate") or j.get("dateCreated")),
                        j.get("descriptionTeaser", ""), j.get("type", "") if isinstance(j.get("type"), str) else "",
                        "careers:phenom"))
    return out, rs.get("totalHits")


def read_phenom(info, company, kw):
    seen = set()
    for page in range(PHENOM_PAGES):
        _pause(page)
        data = _json(f"{info['origin']}/widgets", data={
            "lang": info["lang"], "deviceType": "desktop", "country": info["country"], "pageName": "search-results",
            "ddoKey": "refineSearch", "sortBy": "", "subsearch": "", "from": page * PHENOM_SIZE,
            "jobs": True, "counts": True, "all_fields": ["category", "country", "city"], "size": PHENOM_SIZE,
            "clearAll": False, "jdsource": "facets", "isSliderEnable": False, "pageId": "page10",
            "siteType": "external", "keywords": "", "global": info["country"] == "global",
            "selected_fields": {}, "locationData": {}})
        jobs, total = parse_phenom(data, info, company)
        fresh = [j for j in jobs if j["url"] not in seen]
        seen.update(j["url"] for j in fresh)
        yield from fresh
        if not fresh or (isinstance(total, int) and (page + 1) * PHENOM_SIZE >= total):
            return


# ── Avature (html listing, 6 per page) ───────────────────────────────────
AVATURE_PAGES = 15
AVATURE_SIZE = 6


def _avature_cards(html):
    starts = list(re.finditer(r'<(article|div) class="(?:article )?article--(?:result|jobs)\b[^"]*"', html))
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(html)
        block = html[m.start():end]
        if m.group(1) == "article":
            c = block.find("</article>")
            block = block if c == -1 else block[:c + 10]
        yield block


def parse_avature(html, origin, company):
    out = []
    for block in _avature_cards(html):
        um = (re.search(r'article__header__text__title[^>]*>\s*<a[^>]*href="([^"]*/JobDetail[/?][^"]+)"[^>]*>(.*?)</a>', block, re.S)
              or re.search(r'<a[^>]*class="link"[^>]*href="([^"]*/JobDetail[/?][^"]+)"[^>]*>(.*?)</a>', block, re.S)
              or re.search(r'<a[^>]*href="([^"]*/JobDetail[/?][^"]+)"[^>]*>(.*?)</a>', block, re.S))
        if not um or not C.clean_text(um.group(2)):
            continue
        url = urllib.parse.urljoin(origin + "/", C.clean_text(um.group(1)))
        lm = (re.search(r"list-item-location[^>]*>(.*?)</span>", block, re.I | re.S)
              or re.search(r"subtitle--location[^>]*>(.*?)</span>", block, re.I | re.S)
              or re.search(r'class="[^"]*\blocation\b[^"]*"[^>]*>(.*?)</(?:span|div|li)>', block, re.I | re.S))
        pm = re.search(r"Posted\s+(\d{1,2}-[A-Za-z]{3}-\d{4})", block)
        out.append(_job(um.group(2), company, lm.group(1) if lm else "", url,
                        _loose_date(pm.group(1)) if pm else None, "", "", "careers:avature"))
    return out


def read_avature(info, company, kw):
    seen, param = set(), "jobOffset"
    for page in range(AVATURE_PAGES):
        _pause(page)
        html = FETCH(f"{info['search']}?{param}={page * AVATURE_SIZE}", headers=HTML)
        jobs = parse_avature(html, info["origin"], company)
        fresh = [j for j in jobs if j["url"] not in seen]
        if page == 1 and not fresh and param == "jobOffset":  # some tenants page with ?offset= instead
            param = "offset"
            html = FETCH(f"{info['search']}?{param}={page * AVATURE_SIZE}", headers=HTML)
            jobs = parse_avature(html, info["origin"], company)
            fresh = [j for j in jobs if j["url"] not in seen]
        seen.update(j["url"] for j in fresh)
        yield from fresh
        cards = sum(1 for _ in _avature_cards(html))
        if not fresh or cards < AVATURE_SIZE:
            return


# ── Cornerstone OnDemand (csod: anonymous token → JSON search) ───────────
CSOD_PAGES = 8
CSOD_SIZE = 25


def parse_csod(data, info, company):
    out = []
    for r in ((data or {}).get("data") or {}).get("requisitions") or []:
        if not isinstance(r, dict):
            continue
        rid, title = str(r.get("requisitionId") or ""), C.clean_text(r.get("displayJobTitle"))
        if not rid or not title:
            continue
        locs = []
        for l in r.get("locations") or []:
            if isinstance(l, dict):
                s = _join(str(l.get("city") or "").strip(), str(l.get("country") or "").strip())
                if s and s not in locs:
                    locs.append(s)
        url = (f"{info['origin']}/ux/ats/careersite/{info['site']}/home/requisition/{rid}"
               f"?c={urllib.parse.quote(info['corp'])}")
        out.append(_job(title, company, " / ".join(locs), url, _numeric_date(r.get("postingEffectiveDate") or ""),
                        "", "", "careers:csod"))
    return out


def read_csod(info, company, kw):
    """The home page sets session cookies and embeds an anonymous token; some tenants want both."""
    s = SESSION()
    home = f"{info['origin']}/ux/ats/careersite/{info['site']}/home?c={urllib.parse.quote(info['corp'])}"
    m = re.search(r'"token"\s*:\s*"([A-Za-z0-9._-]+)"', s.request(home, headers=HTML))
    if not m:
        raise ValueError("csod: no anonymous token on the career site page")
    seen = set()
    hdr = {"Authorization": f"Bearer {m.group(1)}", "Content-Type": "application/json", "Accept": "application/json"}
    for page in range(1, CSOD_PAGES + 1):
        _pause(page - 1)
        body = {"careerSiteId": info["site"], "careerSitePageId": info["site"], "pageNumber": page,
                "pageSize": CSOD_SIZE, "cultureId": 1, "cultureName": "en-US", "searchText": "", "states": [],
                "countryCodes": [], "cities": [], "placeID": "", "radius": None, "postingsWithinDays": None,
                "customFieldCheckboxKeys": [], "customFieldDropdowns": [], "customFieldRadios": []}
        data = json.loads(s.request(f"{info['origin']}/services/x/career-site/v1/search", body=json.dumps(body),
                                    headers=hdr))
        raw = ((data or {}).get("data") or {}).get("requisitions") or []
        fresh = [j for j in parse_csod(data, info, company) if j["url"] not in seen]
        seen.update(j["url"] for j in fresh)
        yield from fresh
        total = ((data or {}).get("data") or {}).get("totalCount")
        if not fresh or len(raw) < CSOD_SIZE or (isinstance(total, int) and page * CSOD_SIZE >= total):
            return


# ── Paylocity (board page embeds window.pageData JSON) ───────────────────
def parse_paylocity(html, company):
    m = re.search(r"window\.pageData\s*=\s*(\{.*?\});\s*</script>", html, re.S)
    if not m:
        raise ValueError("paylocity: window.pageData not found on the board page")
    data = json.loads(m.group(1))
    out = []
    for r in data.get("Jobs") or []:
        if not isinstance(r, dict) or r.get("IsInternal") is True:
            continue
        title, jid = str(r.get("JobTitle") or "").strip(), str(r.get("JobId") or "").strip()
        if not title or not jid:
            continue
        place = r.get("JobLocation") if isinstance(r.get("JobLocation"), dict) else {}
        parts = []
        if r.get("ShouldDisplayLocation") is not False:
            name = str(r.get("LocationName") or "").strip()
            parts = [name] if name else [x for x in (str(place.get("City") or "").strip(),
                                                     str(place.get("State") or "").strip()) if x]
        if r.get("IsRemote") is True and str(r.get("IndeedRemoteType")) in ("0", "1", "2"):
            parts.append("Hybrid" if str(r.get("IndeedRemoteType")) == "1" else "Remote")
        out.append(_job(title, company, ", ".join(parts),
                        f"https://recruiting.paylocity.com/Recruiting/Jobs/Details/{urllib.parse.quote(jid, safe='')}",
                        C.parse_date(r.get("PublishedDate")), "", "", "careers:paylocity"))
    return out


def read_paylocity(info, company, kw):
    yield from parse_paylocity(FETCH(f"https://recruiting.paylocity.com/Recruiting/Jobs/All/{info['guid']}",
                                     headers=HTML), company)


# ── UKG / UltiPro (JSON LoadSearchResults) ───────────────────────────────
ULTI_PAGES = 6
ULTI_SIZE = 50


def parse_ultipro(data, info, company):
    if not isinstance(data, dict) or not isinstance(data.get("opportunities"), list):
        raise ValueError("ultipro: unrecognised LoadSearchResults response")
    out = []
    for it in data["opportunities"]:
        if not isinstance(it, dict):
            continue
        oid, title = str(it.get("Id") or "").strip(), str(it.get("Title") or "").strip()
        if not oid or not title:
            continue
        locs = []
        for l in it.get("Locations") or []:
            if isinstance(l, str):
                lab = l.strip()
            elif isinstance(l, dict):
                a = l.get("Address") or {}
                lab = _join(str(a.get("City") or "").strip(), str((a.get("State") or {}).get("Code") or "").strip()) \
                    or str(l.get("LocalizedName") or "").strip()
            else:
                lab = ""
            if lab and lab not in locs:
                locs.append(lab)
        url = (f"{info['origin']}/{info['tenant']}/JobBoard/{info['board']}/OpportunityDetail"
               f"?opportunityId={urllib.parse.quote(oid, safe='')}")
        out.append(_job(title, company, " / ".join(locs), url, C.parse_date(it.get("PostedDate")),
                        it.get("BriefDescription", ""), "", "careers:ultipro"))
    return out


def read_ultipro(info, company, kw):
    api = f"{info['origin']}/{info['tenant']}/JobBoard/{info['board']}/JobBoardView/LoadSearchResults"
    seen, skip = set(), 0
    for page in range(ULTI_PAGES):
        _pause(page)
        data = _json(api, data={
            "opportunitySearch": {"Top": ULTI_SIZE, "Skip": skip, "QueryString": "",
                                  "OrderBy": [{"Value": "postedDateDesc", "PropertyName": "PostedDate", "Ascending": False}],
                                  "Filters": []},
            "matchCriteria": {"PreferredJobs": [], "Educations": [], "LicenseAndCertifications": [], "Skills": [],
                              "hasNoLicenses": False, "SkippedSkills": []}})
        jobs = parse_ultipro(data, info, company)
        fresh = [j for j in jobs if j["url"] not in seen]
        seen.update(j["url"] for j in fresh)
        yield from fresh
        raw = len(data["opportunities"])
        if not fresh or raw < ULTI_SIZE:
            return
        skip += raw


# ── ADP Workforce Now (public JSON) ──────────────────────────────────────
ADP_WFN_API = "https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/job-requisitions"
ADP_WFN_PAGES = 10
ADP_WFN_SIZE = 20


def _adp_field(job, group, code):
    for f in ((job.get("customFieldGroup") or {}).get(group) or []):
        if isinstance(f, dict) and (f.get("nameCode") or {}).get("codeValue") == code:
            return f
    return None


def parse_adp_wfn(data, info, company):
    if not isinstance(data, dict):
        raise ValueError("adp-workforcenow: unrecognised job-requisitions response")
    out = []
    for j in data.get("jobRequisitions") or []:
        if not isinstance(j, dict):
            continue
        item, title = str(j.get("itemID") or "").strip(), str(j.get("requisitionTitle") or "").strip()
        if not item or not title:
            continue
        ext = (_adp_field(j, "stringFields", "ExternalJobID") or {}).get("stringValue")
        ext = ext.strip() if isinstance(ext, str) and ext.strip() else None
        locs = []
        for l in j.get("requisitionLocations") or []:
            nc = (l or {}).get("nameCode") or {}
            lab = (nc.get("shortName") or nc.get("longName") or "").strip()
            if not lab:
                a = (l or {}).get("address") or {}
                lab = _join((a.get("cityName") or "").strip(),
                            ((a.get("countrySubdivisionLevel1") or {}).get("codeValue") or "").strip(),
                            ((a.get("country") or {}).get("codeValue") or "").strip())
            if lab and lab not in locs:
                locs.append(lab)
        posted = C.parse_date(j.get("postDate")) or C.parse_date(
            (_adp_field(j, "dateFields", "PostingDate") or {}).get("dateValue"))
        url = ("https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?"
               + urllib.parse.urlencode({"cid": info["cid"], "ccId": info["ccId"], "lang": "en_US", "type": "JS",
                                         "jobId": ext or item, "jwId": item}))
        out.append(_job(title, company, " / ".join(locs), url, posted, "", "", "careers:adp-workforcenow"))
    return out


def read_adp_workforcenow(info, company, kw):
    seen, skip = set(), 1  # ADP's $skip is one-based
    for page in range(ADP_WFN_PAGES):
        _pause(page)
        url = ADP_WFN_API + "?" + urllib.parse.urlencode({"cid": info["cid"], "ccId": info["ccId"], "$skip": skip,
                                                          "$top": ADP_WFN_SIZE, "lang": info["lang"],
                                                          "locale": info["lang"]})
        data = _json(url)
        raw = len((data or {}).get("jobRequisitions") or []) if isinstance(data, dict) else 0
        fresh = [j for j in parse_adp_wfn(data, info, company) if j["url"] not in seen]
        seen.update(j["url"] for j in fresh)
        yield from fresh
        if not fresh or raw < ADP_WFN_SIZE:
            return
        skip += raw


# ── ADP MyJobs (myjobs.adp.com/<site>, orgoid header) ────────────────────
ADP_MJ_API = "https://myjobs.adp.com/public/staffing/v1"
ADP_MJ_PAGES = 5
ADP_MJ_SIZE = 200


def parse_adp_myjobs(data, info, company):
    rows = data.get("jobRequisitions") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError("adp-myjobs: unexpected response, no jobRequisitions[]")
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        rid = r.get("reqId")
        rid = str(int(rid)) if isinstance(rid, float) else (str(rid).strip() if rid not in (None, "") else "")
        title = next((t.strip() for t in (r.get("jobTitle"), r.get("publishedJobTitle"), r.get("requisitionTitle"))
                      if isinstance(t, str) and t.strip()), "")
        if not rid or not title:
            continue
        locs = []
        for l in r.get("requisitionLocations") or []:
            a = (l or {}).get("address") or {}
            sub = a.get("countrySubdivisionLevel1") or {}
            code = str(sub.get("codeValue") or "").strip()
            region = code if re.match(r"^[A-Za-z]{2,3}$", code) else (str(sub.get("longName") or "").strip() or code)
            country = str((a.get("country") or {}).get("codeValue") or (a.get("country") or {}).get("longName") or "").strip()
            lab = _join(str(a.get("cityName") or "").strip(), region, country) or \
                str(((l or {}).get("nameCode") or {}).get("longName") or "").strip()
            if lab and lab not in locs:
                locs.append(lab)
        url = (f"https://myjobs.adp.com/{urllib.parse.quote(info['site'])}/cx/job-details?"
               + urllib.parse.urlencode({"rb": "CareerSite", "reqId": rid}))
        out.append(_job(title, company, " / ".join(locs), url, C.parse_date(r.get("postingDate")), "", "",
                        "careers:adp-myjobs"))
    return out, len(rows), data.get("count")


def read_adp_myjobs(info, company, kw):
    hdr = {"Accept": "application/json", "Accept-Language": "en-US"}
    orgoid = str(_json(f"{ADP_MJ_API}/career-site/{urllib.parse.quote(info['site'])}", headers=hdr).get("orgoid") or "")
    if not re.match(r"^[A-Za-z0-9]{8,64}$", orgoid.strip()):
        raise ValueError(f"adp-myjobs: could not find the company id for career site {info['site']!r}")
    hdr["orgoid"] = orgoid.strip()
    seen, skip = set(), 0
    for page in range(ADP_MJ_PAGES):
        _pause(page)
        data = _json(f"{ADP_MJ_API}/job-requisitions?rb=CareerSite&$top={ADP_MJ_SIZE}&$skip={skip}", headers=hdr)
        jobs, raw, total = parse_adp_myjobs(data, info, company)
        fresh = [j for j in jobs if j["url"] not in seen]
        seen.update(j["url"] for j in fresh)
        yield from fresh
        skip += raw
        if not fresh or not raw or (total if isinstance(total, int) else 10 ** 9) <= skip or raw < ADP_MJ_SIZE:
            return


# ── PageUp (careers.pageuppeople.com listing html) ───────────────────────
PAGEUP_PAGES = 5
PAGEUP_SIZE = 100
PAGEUP_ORIGIN = "https://careers.pageuppeople.com"


def parse_pageup(html, info, company):
    """→ (jobs, has_more). Raises if the page is not a listing page."""
    m = re.search(r"<tbody\b[^<>]*\bid=[\"']search-results-content[\"'][^<>]*>", html, re.I)
    if not m:
        raise ValueError("pageup: no search-results table (login, error or challenge page?)")
    end = re.search(r"</tbody\s*>", html[m.end():], re.I)
    stop = m.end() + end.start() if end else len(html)
    body = re.sub(r"<!--.*?-->", "", html[m.end():stop], flags=re.S)
    jobs = []
    for a in re.finditer(r"<a\b([^<>]*)>(.*?)</a\s*>", body, re.I | re.S):
        attrs = a.group(1)
        cls = re.search(r"(?<![\w-])class=[\"']([^\"'<>]*)[\"']", attrs, re.I)
        href = re.search(r"(?<![\w-])href=[\"']([^\"'<>]*)[\"']", attrs, re.I)
        if not cls or "job-link" not in cls.group(1).split() or not href:
            continue
        u = urllib.parse.urlsplit(urllib.parse.urljoin(PAGEUP_ORIGIN + "/", C.clean_text(href.group(1))))
        pm = re.match(r"^/(\d+)/([\w-]+)/[^/]+/job/(\d+)(?:/|$)", u.path)
        if f"{u.scheme}://{u.netloc}" != PAGEUP_ORIGIN or not pm or pm.group(1) != info["tenant"] \
                or pm.group(2) != info["site"]:
            continue
        title = C.clean_text(a.group(2))
        if title:
            jobs.append(_job(title, company, "", f"{PAGEUP_ORIGIN}/{info['tenant']}/{info['site']}/{info['lang']}/job/{pm.group(3)}",
                             None, "", "", "careers:pageup"))
    more = bool(re.search(r"<a\b[^<>]*class=[\"'][^\"']*\bmore-link\b", html[stop:], re.I))
    return jobs, more


def read_pageup(info, company, kw):
    seen = set()
    for page in range(1, PAGEUP_PAGES + 1):
        _pause(page - 1)
        html = FETCH(f"{PAGEUP_ORIGIN}/{info['tenant']}/{info['site']}/{info['lang']}/listing/"
                     f"?page={page}&page-items={PAGEUP_SIZE}", headers=HTML)
        jobs, more = parse_pageup(html, info, company)
        fresh = [j for j in jobs if j["url"] not in seen]
        seen.update(j["url"] for j in fresh)
        yield from fresh
        if not fresh or (not more and len(jobs) < PAGEUP_SIZE):
            return


# ── detection ────────────────────────────────────────────────────────────
def _origin(host):
    return "https://" + host.lower()


def _taleo_info(g):
    host, section, query = g
    if host.lower() == "tre.taleo.net":
        return None
    lang = urllib.parse.parse_qs(query or "").get("lang", ["en"])[0]
    return {"host": host.lower(), "section": section, "lang": lang,
            "url": f"https://{host.lower()}/careersection/{section}/jobsearch.ftl?lang={urllib.parse.quote(lang)}"}


def _sf_info(g):
    host, path = g[0].lower(), g[1] or ""
    path = re.sub(r"/go/[^/]+/\d+(?:/\d+)?/?$", "", path, flags=re.I)
    path = re.sub(r"/(?:search|tile-search-results|services/recruiting/v1/jobs|job/.*)/?$", "", path, flags=re.I)
    path = path.rstrip("/")
    return {"origin": _origin(host), "base": _origin(host) + path}


def _avature_info(g):
    host, path = g[0].lower(), (g[1] or "").rstrip("/")
    search = path if re.search(r"/(?:SearchJobs\b|JobOpenings[^/]*$)", path, re.I) else "/careers/SearchJobs"
    return {"origin": _origin(host), "search": _origin(host) + search}


def _csod_info(g):
    host, site, query = g[0].lower(), g[1], g[2] or ""
    corp = urllib.parse.parse_qs(query).get("c", [host.split(".")[0]])[0]
    return {"origin": _origin(host), "site": int(site), "corp": corp}


def _adp_wfn_info(g):
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(g[0]).query)
    if not q.get("cid") or not q.get("ccId"):
        return None
    return {"cid": q["cid"][0], "ccId": q["ccId"][0], "lang": q.get("lang", ["en_US"])[0]}


def _adp_mj_info(g):
    if g[0].lower() in ("public", "admin", "myadp_prefix"):
        return None
    return {"site": g[0]}


def _phenom_info(g):
    host, prefix = g[0].lower(), g[1].lower()
    country, lang = prefix.split("/")
    return {"origin": _origin(host), "prefix": prefix, "country": country, "lang": f"{lang}_{country}"}


# (name, regex, info builder (gets match groups; may return None = not this system), confidence)
DETECTORS = [
    ("icims", re.compile(r"^https?://([\w-]+(?:\.[\w-]+)*\.icims\.com)(?:[/?#:]|$)", re.I),
     lambda g: {"origin": _origin(g[0])}, "guess"),
    # Taleo Enterprise: *.taleo.net or a branded host (careers.who.int) with the /careersection/ path
    ("taleo", re.compile(r"^https://([\w.-]+)/careersection/([\w.-]+)/(?:jobsearch|moresearch|joblist|jobdetail)\.ftl"
                         r"(?:\?([^#]*))?", re.I), _taleo_info, "api"),
    ("successfactors-classic", re.compile(r"^https://([\w-]+\.successfactors\.(?:eu|com))/career/?\?(?:[^#]*&)?"
                                          r"company=([\w-]{1,64})(?:[&#]|$)", re.I),
     lambda g: {"origin": _origin(g[0]), "company": g[1]}, "guess"),
    ("successfactors", re.compile(r"^https://((?:[\w-]+\.)+(?:successfactors\.(?:eu|com)|jobs2web\.com))(/[^?#]*)?", re.I),
     _sf_info, "html"),
    ("phenom", re.compile(r"^https://([\w.-]+)/((?:global|[a-z]{2})/[a-z]{2})/(?:search-results|job/)", re.I),
     _phenom_info, "api"),
    ("avature", re.compile(r"^https?://([\w-]+\.avature\.net)(/[^?#]*)?", re.I), _avature_info, "html"),
    ("csod", re.compile(r"^https://((?:[\w-]+\.)*csod\.com)/ux/ats/careersite/(\d+)(?:/[^?#]*)?(?:\?([^#]*))?", re.I),
     _csod_info, "api"),
    ("paylocity", re.compile(r"^https://recruiting\.paylocity\.com/recruiting/jobs/all/"
                             r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", re.I),
     lambda g: {"guid": g[0].lower()}, "guess"),
    ("ultipro", re.compile(r"^https://(recruiting\d*\.ultipro\.(?:com|ca))/([^/?#]+)/JobBoard/([^/?#]+)", re.I),
     lambda g: {"origin": _origin(g[0]), "tenant": g[1], "board": g[2]}, "guess"),
    ("adp-workforcenow", re.compile(r"^(https://workforcenow\.adp\.com/[^#]*)", re.I), _adp_wfn_info, "guess"),
    ("adp-myjobs", re.compile(r"^https://myjobs\.adp\.com/([A-Za-z0-9][\w-]{0,63})(?:[/?#]|$)", re.I),
     _adp_mj_info, "api"),
    ("pageup", re.compile(r"^https://careers\.pageuppeople\.com/(\d+)/([\w-]+)/([A-Za-z]{2,3}(?:-[A-Za-z0-9]{1,8})?)"
                          r"(?:[/?#]|$)", re.I), lambda g: {"tenant": g[0], "site": g[1], "lang": g[2]}, "html"),
]

READERS = {
    "icims": read_icims, "taleo": read_taleo, "successfactors": read_successfactors,
    "successfactors-classic": read_successfactors_classic, "phenom": read_phenom, "avature": read_avature,
    "csod": read_csod, "paylocity": read_paylocity, "ultipro": read_ultipro,
    "adp-workforcenow": read_adp_workforcenow, "adp-myjobs": read_adp_myjobs, "pageup": read_pageup,
}

CONFIDENCE = {d[0]: d[3] for d in DETECTORS}

LINK_RE = re.compile(
    r"https?://[\w.-]+\.icims\.com|https://[\w.-]+/careersection/[\w.-]+/\w+\.ftl[^\"'\s<>]*|"
    r"https://[\w-]+\.successfactors\.(?:eu|com)/career\?[^\"'\s<>]*|https://[\w.-]+\.jobs2web\.com[^\"'\s<>]*|"
    r"https?://[\w-]+\.avature\.net[^\"'\s<>]*|https://[\w.-]*csod\.com/ux/ats/careersite/\d+[^\"'\s<>]*|"
    r"https://recruiting\.paylocity\.com/recruiting/jobs/all/[0-9a-f-]{36}|"
    r"https://recruiting\d*\.ultipro\.(?:com|ca)/[^/\"'\s<>]+/JobBoard/[^/\"'\s<>?#]+|"
    r"https://workforcenow\.adp\.com/[^\"'\s<>]*cid=[^\"'\s<>]*|https://myjobs\.adp\.com/[\w-]+|"
    r"https://careers\.pageuppeople\.com/\d+/[\w-]+/[\w-]+", re.I)


def detect_more(url):
    """Return (ats, info) or (None, None)."""
    u = (url or "").strip().replace("&amp;", "&")
    for name, rx, build, _ in DETECTORS:
        m = rx.match(u)
        if m:
            info = build(m.groups())
            if info:
                return name, info
    return None, None


def info_for(ats, url):
    """Build reader info when the system is already known (e.g. a registry row says 'phenom' for a
    branded domain the URL patterns can't recognise). Returns info or None."""
    name, info = detect_more(url)
    if name == ats:
        return info
    p = urllib.parse.urlsplit((url or "").strip())
    if p.scheme != "https" or not p.netloc:
        return None
    if ats == "successfactors":
        return _sf_info((p.netloc, p.path))
    if ats == "phenom":
        m = re.match(r"^/((?:global|[a-z]{2})/[a-z]{2})(?:/|$)", p.path, re.I)
        return _phenom_info((p.netloc, m.group(1) if m else "global/en"))
    if ats == "avature":
        return _avature_info((p.netloc, p.path))
    return None
