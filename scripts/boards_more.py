#!/usr/bin/env python3
"""
boards_more.py — country job boards and extra remote feeds (free, no login, no paid API).

Country boards (only countries that have a countries/<name>.md file):
    australia    seek            (au.seek.com search page, embedded result data)
    germany      arbeitsagentur  (Bundesagentur für Arbeit public job search API)
    sweden       platsbanken     (JobTech / Arbetsförmedlingen search API)
    canada       jobbankca       (Job Bank Canada Atom feed)
    poland       justjoin, nofluffjobs
    portugal     itjobs, landingjobs
    france       wttj            (Welcome to the Jungle public search index)
    usa          builtin, themuse (public search pages)
    singapore    glints, techinasia, mycareersfuture
Remote feeds (every country): 4dayweek, workingnomads, nodesk

Skipped (and why):
    germantechjobs / swissdevjobs / devitjobs — the RSS feed now answers with a "Sign Up" page (login).
    vdab (Belgium)  — the kit has no countries/belgium.md.

    python scripts/boards_more.py --country germany            # print what would be kept
    python scripts/boards_more.py --list

scan_boards.py calls run(country, roles, keywords, loc_words, days) → (jobs, status, counts),
the same shape as scan_boards.scan().
"""
# Ported from career-ops (MIT, github.com/career-ops-hq/career-ops)
import argparse
import datetime as dt
import html as htmllib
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

FETCH = C.http  # replaced in tests
DELAY = 1.0     # seconds between keyword requests on boards that ask for it; tests set 0
BROWSER_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/124.0 Safari/537.36")


def _job(title, company, location, url, posted, desc="", job_type="", source="", salary=""):
    j = X._job(title, company, location, url, posted, desc, job_type, source)
    j["salary_text"] = C.clean_text(salary, 200)
    return j


def _s(v):
    return v.strip() if isinstance(v, str) else ""


def _join(*parts, sep=", "):
    out = []
    for p in parts:
        p = _s(p) if isinstance(p, str) else ""
        if p and p not in out:
            out.append(p)
    return sep.join(out)


def _terms(kw, n=4):
    return [k for k in (kw or []) if k][:n] or [""]


def _pause():
    if DELAY:
        time.sleep(DELAY)


def _tag(block, tag):
    m = re.search(rf"<{tag}\b[^>]*>([\s\S]*?)</{tag}>", block, re.I)
    if not m:
        return ""
    inner = m.group(1).strip()
    cd = re.match(r"^<!\[CDATA\[([\s\S]*?)\]\]>$", inner)
    return cd.group(1).strip() if cd else htmllib.unescape(inner).strip()


# ── Australia: SEEK ──────────────────────────────────────────────────────
def _seek_redux(page):
    i = page.find("window.SEEK_REDUX_DATA")
    start = page.find("{", i) if i != -1 else -1
    if start == -1:
        return None
    depth, in_str, k = 0, False, start
    while k < len(page):
        c = page[k]
        if in_str:
            if c == "\\":
                k += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return page[start:k + 1]
        k += 1
    return None


def _seek_walk(node):
    if isinstance(node, list):
        for x in node:
            yield from _seek_walk(x)
    elif isinstance(node, dict):
        if node.get("id") is not None and isinstance(node.get("title"), str) and node.get("advertiser"):
            yield node
        else:
            for v in node.values():
                yield from _seek_walk(v)


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def read_seek(kw, days=None):
    seen = set()
    for term in _terms(kw):
        if not _slug(term):
            continue
        q = f"?daterange={max(1, int(days))}" if days else ""
        raw = _seek_redux(FETCH(f"https://au.seek.com/{_slug(term)}-jobs{q}",
                                headers={"Accept": "text/html", "User-Agent": BROWSER_UA}))
        if not raw:
            raise ValueError("seek: SEEK_REDUX_DATA not found (blocked or layout changed)")
        data = json.loads(re.sub(r":\s*undefined\b", ":null", raw))
        for j in _seek_walk(data):
            jid = str(j["id"])
            if jid in seen:
                continue
            seen.add(jid)
            loc = j.get("location") or j.get("locationLabel")
            if not isinstance(loc, str) or not loc.strip():
                loc = " / ".join(_s(l.get("label")) for l in (j.get("locations") or []) if isinstance(l, dict))
            wt = j.get("workTypes")
            yield _job(j["title"], (j.get("advertiser") or {}).get("description") or j.get("companyName"), loc,
                       f"https://www.seek.com.au/job/{jid}", C.parse_date(str(j.get("listingDate") or "")[:10]),
                       j.get("teaser"), ", ".join(map(str, wt)) if isinstance(wt, list) else str(wt or ""),
                       "board:seek", j.get("salaryLabel") or "")
        _pause()


# ── Germany: Bundesagentur für Arbeit ────────────────────────────────────
AA_API = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs"


def read_arbeitsagentur(kw, days=None):
    seen = set()
    for term in _terms(kw):
        q = urllib.parse.urlencode({"was": term, "size": 100, "page": 1, "angebotsart": 1,
                                    "veroeffentlichtseit": max(1, int(days or 30))})
        data = json.loads(FETCH(f"{AA_API}?{q}", headers={"X-API-Key": "jobboerse-jobsuche",
                                                           "Accept": "application/json"}))
        for j in data.get("ergebnisliste") or data.get("stellenangebote") or []:
            ref, title = _s(j.get("referenznummer") or j.get("refnr")), _s(j.get("stellenangebotsTitel") or j.get("titel"))
            if not ref or not title or ref in seen:
                continue
            seen.add(ref)
            places = []
            for l in j.get("stellenlokationen") or ([{"adresse": j["arbeitsort"]}] if j.get("arbeitsort") else []):
                a = (l or {}).get("adresse") or {}
                land = _s(a.get("land"))
                p = _s(a.get("ort")) if not land or re.search(r"deutschland|germany", land, re.I) else _join(a.get("ort"), land.title())
                if p and p not in places:
                    places.append(p)
            loc = " · ".join(places)
            hop = j.get("homeofficeprozent")
            if isinstance(hop, (int, float)) and hop >= 100:
                loc = _join(loc, "Remote (Germany)", sep=" · ")
            enc = urllib.parse.quote(ref, safe="").replace("%2F", "%252F")
            yield _job(title, j.get("firma") or j.get("arbeitgeber"), loc,
                       f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{enc}",
                       C.parse_date(j.get("datumErsteVeroeffentlichung") or (j.get("veroeffentlichungszeitraum") or {}).get("von")
                                    or j.get("aktuelleVeroeffentlichungsdatum")),
                       "", _s(j.get("vertragsdauer")), "board:arbeitsagentur")
        _pause()


# ── Sweden: Platsbanken (JobTech) ────────────────────────────────────────
def read_platsbanken(kw, days=None):
    seen = set()
    for term in _terms(kw):
        q = urllib.parse.urlencode({"q": term, "limit": 100, "offset": 0})
        data = json.loads(FETCH(f"https://jobsearch.api.jobtechdev.se/search?{q}", headers={"User-Agent": BROWSER_UA}))
        if not isinstance(data.get("hits"), list):
            raise ValueError("platsbanken: unexpected response (no hits)")
        for r in data["hits"]:
            title, rid = _s(r.get("headline")), str(r.get("id") or "").strip()
            if not title or not rid or rid in seen:
                continue
            seen.add(rid)
            a = r.get("workplace_address") or {}
            loc = _join(_s(a.get("city")) or _s(a.get("municipality")), a.get("region"), a.get("country"))
            et = (r.get("employment_type") or {}).get("label", "") if isinstance(r.get("employment_type"), dict) else ""
            yield _job(title, (r.get("employer") or {}).get("name"), loc,
                       "https://arbetsformedlingen.se/platsbanken/annonser/" + urllib.parse.quote(rid, safe=""),
                       C.parse_date(r.get("publication_date")), (r.get("description") or {}).get("text", ""),
                       et, "board:platsbanken")
        _pause()


# ── Canada: Job Bank ─────────────────────────────────────────────────────
def _summary_field(summary, label):
    m = re.search(rf"<strong>{label}:</strong>\s*([\s\S]*?)\s*(?:<br\s*/?>|$)", summary, re.I)
    return C.clean_text(htmllib.unescape(m.group(1))) if m else ""


def read_jobbankca(kw, days=None):
    seen = set()
    for term in _terms(kw):
        q = urllib.parse.urlencode({"searchstring": term, "locationstring": "", "page": 1})
        xml = FETCH(f"https://www.jobbank.gc.ca/jobsearch/feed/jobSearchRSSfeed?{q}",
                    headers={"User-Agent": BROWSER_UA, "Accept": "application/atom+xml, application/xml"})
        for e in re.findall(r"<entry\b[^>]*>[\s\S]*?</entry>", xml, re.I):
            href = re.search(r"<link\b[^>]*href=[\"']([^\"']+)", e)
            url = htmllib.unescape(href.group(1)).strip() if href else ""
            title = _tag(e, "title")
            if not url.startswith("https://www.jobbank.gc.ca/") or not title or url in seen:
                continue
            seen.add(url)
            summ = _tag(e, "summary")
            yield _job(title, _summary_field(summ, "Employer"), _join(_summary_field(summ, "Location"), "Canada"), url,
                       C.parse_date(_tag(e, "updated")), summ, "", "board:jobbankca",
                       _summary_field(summ, "Salary"))
        _pause()


# ── Poland: Just Join IT, No Fluff Jobs ──────────────────────────────────
def read_justjoin(kw, days=None):
    seen, start = set(), 0
    for _ in range(3):
        q = urllib.parse.urlencode({"from": start, "itemsCount": 100, "cityRadius": 30, "currency": "pln",
                                    "orderBy": "descending", "sortBy": "publishedAt", "keywordType": "any",
                                    "isPromoted": "true"})
        data = json.loads(FETCH(f"https://justjoin.it/api/candidate-api/offers?{q}"))
        rows = data.get("data")
        if not isinstance(rows, list):
            raise ValueError("justjoin: unexpected response (no data)")
        for o in rows:
            slug, title = _s(o.get("slug")), _s(o.get("title"))
            if not slug or not title or slug in seen:
                continue
            seen.add(slug)
            parts = [_s(o.get("workplaceType"))] + [_s((l or {}).get("city")) for l in o.get("locations") or []] + [_s(o.get("city"))]
            loc = _join(*parts)
            if "remote" in loc.lower() or not loc:
                loc = _join(loc, "Poland")
            yield _job(title, o.get("companyName"), loc, "https://justjoin.it/job-offer/" + slug,
                       C.parse_date(o.get("lastPublishedAt") or o.get("publishedAt")), "",
                       ", ".join(o.get("employmentTypes") and [str((t or {}).get("type", "")) for t in o["employmentTypes"]] or []),
                       "board:justjoin")
        nxt = ((data.get("meta") or {}).get("next") or {}).get("cursor")
        if nxt is None or not rows:
            break
        start = int(nxt)


def read_nofluffjobs(kw, days=None):
    seen = set()
    for term in _terms(kw):
        crit = {k: [] for k in ("country", "withSalaryMatch", "city", "more", "employment", "requirement", "salary",
                                "jobPosition", "applicationStatus", "province", "company", "id", "category", "keyword",
                                "jobLanguage", "seniority")}
        if term:
            crit["keyword"] = [term]
        q = urllib.parse.urlencode({"sort": "newest", "withSalaryMatch": "true", "pageTo": 1, "pageSize": 50,
                                    "salaryCurrency": "PLN", "salaryPeriod": "month", "region": "pl",
                                    "language": "en-GB"})
        data = json.loads(FETCH(f"https://nofluffjobs.com/api/search/posting?{q}",
                                data={"criteriaSearch": crit, "pageSize": 50, "withSalaryMatch": True},
                                headers={"Accept": "application/json, text/plain, */*",
                                         "Content-Type": "application/infiniteSearch+json"}))
        if not isinstance(data.get("postings"), list):
            raise ValueError("nofluffjobs: unexpected response (no postings)")
        for p in data["postings"]:
            title, slug = _s(p.get("title")), _s(str(p.get("url") or p.get("id") or ""))
            key = (title.lower(), _s(p.get("name")).lower(), _s(str(p.get("reference") or "")))
            if not title or not slug or slug in seen or key in seen:
                continue  # one posting is listed once per region; keep the first
            seen.update((slug, key))
            loc = p.get("location") or {}
            parts = ["Remote"] if p.get("fullyRemote") or loc.get("fullyRemote") else []
            for pl in (loc.get("places") or [])[:4]:
                parts.append(_s(pl.get("city")) or _s(pl.get("province")) or _s((pl.get("country") or {}).get("name")))
            sal = p.get("salary") or {}
            s_txt = f"{sal.get('from')}-{sal.get('to')} {sal.get('currency', '')} {sal.get('type', '')}" if sal.get("from") else ""
            yield _job(title, p.get("name"), _join(*parts) or "Poland", "https://nofluffjobs.com/job/" + slug,
                       X._epoch(p.get("posted")), "", "", "board:nofluffjobs", s_txt)
        _pause()


# ── Portugal: itjobs.pt, Landing.jobs ────────────────────────────────────
def read_itjobs(kw, days=None):
    xml = FETCH("https://feeds.itjobs.pt/feed/emprego?limit=1000", headers={"Accept": "application/rss+xml, */*"})
    for item in re.findall(r"<item\b[^>]*>[\s\S]*?</item>", xml, re.I):
        url, title = (_tag(item, "link") or _tag(item, "guid")).strip(), C.clean_text(_tag(item, "title"))
        if not re.match(r"^https://(www\.)?itjobs\.pt/", url) or not title:
            continue
        fields = {}
        for line in re.split(r"<br\s*/?>", _tag(item, "description"), flags=re.I):
            text = C.clean_text(line)
            if ":" in text:
                k, v = text.split(":", 1)
                if v.strip() and v.strip().lower() != "n/d":
                    fields.setdefault(k.strip().lower(), v.strip())
        loc = fields.get("localidade", "")
        if fields.get("modelo de trabalho", "").lower() == "remoto":
            loc = _join(loc, "Remote")
        yield _job(title, fields.get("empresa", ""), _join(loc, "Portugal"), url.split("?")[0],
                   C.parse_date(_tag(item, "pubDate")), "", fields.get("tipo", ""), "board:itjobs")


def read_landingjobs(kw, days=None):
    seen = set()
    for off in (0, 50, 100):
        rows = json.loads(FETCH(f"https://landing.jobs/api/v1/jobs?limit=50&offset={off}"))
        if not isinstance(rows, list):
            raise ValueError("landingjobs: unexpected response (not a list)")
        for j in rows:
            title, url = _s(j.get("title")), _s(j.get("url"))
            if not title or not url.startswith("https://landing.jobs/") or url in seen:
                continue
            seen.add(url)
            segs = urllib.parse.urlparse(url).path.strip("/").split("/")
            comp = segs[1].replace("-", " ").title() if len(segs) > 1 and segs[0] == "at" else ""
            first = (j.get("locations") or [{}])[0] or {}
            loc = _join(first.get("city"), first.get("country_code"), "Remote" if j.get("remote") else "")
            sal = (f"{j.get('gross_salary_low')}-{j.get('gross_salary_high')} {j.get('currency_code') or ''}"
                   if j.get("gross_salary_low") else "")
            yield _job(title, comp, loc, url, C.parse_date(j.get("published_at") or j.get("created_at")), "",
                       _s(j.get("type")), "board:landingjobs", sal)
        if len(rows) < 50:
            break


# ── France: Welcome to the Jungle ────────────────────────────────────────
def read_wttj(kw, days=None):
    env_text = FETCH("https://www.welcometothejungle.com/api/env", headers={"Accept": "application/json, */*"})
    env = json.loads(env_text[env_text.find("{"): env_text.rfind("}") + 1])
    app, key = _s(env.get("PUBLIC_ALGOLIA_APPLICATION_ID")), _s(env.get("PUBLIC_ALGOLIA_API_KEY_CLIENT"))
    if not re.match(r"^[A-Z0-9]{6,16}$", app, re.I) or len(key) < 16:
        raise ValueError("wttj: search key not found")
    seen = set()
    for term in _terms(kw):
        params = urllib.parse.urlencode({
            "query": term, "hitsPerPage": 100,
            "attributesToRetrieve": "name,slug,organization,offices,remote,published_at_timestamp,"
                                    "salary_yearly_minimum,salary_maximum,salary_period,salary_currency,contract_type"})
        data = json.loads(FETCH(f"https://{app.lower()}-dsn.algolia.net/1/indexes/wttj_jobs_production_en/query",
                                data={"params": params},
                                headers={"x-algolia-application-id": app, "x-algolia-api-key": key,
                                         "Referer": "https://www.welcometothejungle.com/"}))
        for h in data.get("hits") or []:
            title, slug = _s(h.get("name")), _s(h.get("slug"))
            org = h.get("organization") or {}
            if not title or not re.match(r"^[\w-]+$", slug) or not re.match(r"^[\w-]+$", _s(org.get("slug"))):
                continue
            url = f"https://www.welcometothejungle.com/en/companies/{org['slug']}/jobs/{slug}"
            if url in seen:
                continue
            seen.add(url)
            off = (h.get("offices") or [{}])[0] or {}
            loc = _join(off.get("city"), off.get("country"), "Remote" if h.get("remote") == "fulltime" else "")
            ts = h.get("published_at_timestamp")
            sal = ""
            if h.get("salary_yearly_minimum") or (h.get("salary_period") == "yearly" and h.get("salary_maximum")):
                sal = f"{h.get('salary_yearly_minimum') or ''}-{h.get('salary_maximum') or ''} {h.get('salary_currency') or ''} yearly"
            yield _job(title, org.get("name") or "", loc, url, X._epoch(ts) if ts else None, "",
                       _s(h.get("contract_type")), "board:wttj", sal)


# ── USA: Built In, The Muse ──────────────────────────────────────────────
BI_ITEM = re.compile(r'\{"@type":"ListItem","position":\d+,"name":("(?:[^"\\]|\\.)*"),"url":("(?:[^"\\]|\\.)*")'
                     r'(?:,"description":("(?:[^"\\]|\\.)*"))?\}')


def _after_icon(seg, icon):
    i = seg.find(icon)
    if i == -1:
        return ""
    for m in re.finditer(r">([^<>]+)<", seg[i:i + 600]):
        t = C.clean_text(m.group(1))
        if t:
            return t
    return ""


def _bi_ago(text):
    t = re.sub(r"^reposted\s+", "", text or "", flags=re.I).strip()
    if re.match(r"^today$", t, re.I):
        return dt.date.today()
    if re.match(r"^yesterday$", t, re.I):
        return dt.date.today() - dt.timedelta(days=1)
    m = re.match(r"^(\d+|an?)\+?\s+(minute|hour|day|week|month|year)s?\s+ago$", t, re.I)
    if not m:
        return None
    n = 1 if m.group(1).lower() in ("a", "an") else int(m.group(1))
    days = {"minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}[m.group(2).lower()] * n
    return dt.date.today() - dt.timedelta(days=days)


def read_builtin(kw, days=None):
    seen = set()
    for term in _terms(kw):
        page = FETCH(f"https://builtin.com/jobs?search={urllib.parse.quote(term)}&page=1",
                     headers={"Accept": "text/html", "User-Agent": BROWSER_UA})
        cards = {}
        starts = [m.start() for m in re.finditer(r'data-id="job-card-title"', page)]
        for i, s in enumerate(starts):
            seg = page[s: min(starts[i + 1] if i + 1 < len(starts) else len(page), s + 12000)]
            idm = re.search(r'data-builtin-track-job-id="(\d+)"', seg)
            if not idm:
                continue
            pre = page[(starts[i - 1] if i else max(0, s - 2500)): s]
            comps = re.findall(r'<a[^>]+href="/company/[^"]*"[^>]*>([\s\S]{0,240}?)</a>', pre)
            mode = _after_icon(seg, "fa-house-building")
            place = _after_icon(seg, "fa-location-dot")
            if re.match(r"^\d+\s+Locations?$", place, re.I):
                place = ""
            cards[idm.group(1)] = {"company": C.clean_text(comps[-1]) if comps else "",
                                   "location": _join(mode if mode in ("Remote", "Hybrid", "In-Office", "Remote or Hybrid") else "",
                                                     place, sep=" · "),
                                   "salary": _after_icon(seg, "fa-sack-dollar"),
                                   "posted": _bi_ago(_after_icon(seg, "fa-clock"))}
        for m in BI_ITEM.finditer(page):
            try:
                title, url = json.loads(m.group(1)), json.loads(m.group(2))
                desc = json.loads(m.group(3)) if m.group(3) else ""
            except ValueError:
                continue
            if not title or not url or url in seen:
                continue
            seen.add(url)
            jid = re.search(r"/(\d+)(?:[/?#]|$)", url)
            c = cards.get(jid.group(1) if jid else "", {})
            loc = c.get("location", "")
            if loc and not re.search(r"\bremote\b", loc, re.I):
                loc = _join(loc, "USA")
            yield _job(title, c.get("company", ""), loc, url, c.get("posted"), desc, "", "board:builtin",
                       c.get("salary", "") if "Annually" in c.get("salary", "") else "")
        _pause()


MUSE_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                           "nov", "dec"], 1)}


def _muse_posted(text):
    m = re.search(r"Posted on\s+([A-Za-z]+)\s+(\d{1,2})", text or "")
    if not m or m.group(1)[:3].lower() not in MUSE_MONTHS:
        return None
    today = dt.date.today()
    try:
        d = dt.date(today.year, MUSE_MONTHS[m.group(1)[:3].lower()], int(m.group(2)))
    except ValueError:
        return None
    return d.replace(year=today.year - 1) if d > today else d


def read_themuse(kw, days=None):
    seen = set()
    for term in _terms(kw):
        page = FETCH(f"https://www.themuse.com/search?q={urllib.parse.quote(term)}"
                     + ("&posted=" + ("1" if days and days <= 1 else "7" if days and days <= 7 else "30")),
                     headers={"Accept": "text/html", "User-Agent": BROWSER_UA})
        if re.search(r"<title[^>]*>\s*Just a moment\.\.\.|_cf_chl_opt", page):
            raise ValueError("themuse: Cloudflare challenge (blocked from this IP)")
        starts = [m.start() for m in re.finditer(r'<article\b[^>]*class="[^"]*\bsr-tile\b[^"]*"[^>]*>', page)]
        for i, s in enumerate(starts):
            end = page.find("</article>", s)
            seg = page[s: end if end != -1 else (starts[i + 1] if i + 1 < len(starts) else len(page))]
            tm = re.search(r'<h2\b[^>]*class="[^"]*\bsr-tile__title\b[^"]*"[^>]*>\s*<a\b[^>]*href="([^"]+)"[^>]*>([\s\S]*?)</a>', seg)
            if not tm:
                continue
            href = htmllib.unescape(tm.group(1)).strip()
            if not re.match(r"^/jobs/[^/?#\s]+/[^/?#\s]+$", href):
                continue
            url = "https://www.themuse.com" + href
            if url in seen:
                continue
            seen.add(url)
            pm = re.search(r'<a\b[^>]*href="(/profiles/[^"]*)"[^>]*>([\s\S]*?)</a>', seg)
            dm = re.search(r'<div\b[^>]*class="[^"]*\bsr-tile__details\b[^"]*"[^>]*>([\s\S]*?)</div>', seg)
            loc, posted = "", None
            if dm:
                paras = re.findall(r"<p>([\s\S]*?)</p>", dm.group(1))
                if paras:
                    first = C.clean_text(paras[0])
                    loc = first[first.rfind(" - ") + 3:].strip() if " - " in first else ""
                posted = next((_muse_posted(C.clean_text(p)) for p in paras if "Posted on" in p), None)
            yield _job(C.clean_text(tm.group(2)), C.clean_text(pm.group(2)) if pm else "", loc, url, posted, "", "",
                       "board:themuse")
        _pause()


# ── Singapore: Glints, Tech in Asia, MyCareersFuture ─────────────────────
GLINTS_QUERY = """query searchJobsV3($data: JobSearchConditionInput!) {
  searchJobsV3(data: $data) {
    jobsInPage { id title company { name brandName } city { name } country { code name }
                 salaries { salaryType salaryMode maxAmount minAmount CurrencyCode } createdAt }
    hasMore
  }
}"""


def read_glints(kw, days=None):
    seen = set()
    for term in _terms(kw):
        data = json.loads(FETCH("https://glints.com/api/v2-alc/graphql",
                                data={"operationName": "searchJobsV3", "query": GLINTS_QUERY,
                                      "variables": {"data": {"SearchTerm": term, "CountryCode": "SG",
                                                             "includeExternalJobs": True, "pageSize": 30, "page": 1}}},
                                headers={"User-Agent": BROWSER_UA, "Origin": "https://glints.com",
                                         "Referer": "https://glints.com/sg/opportunities/jobs/explore"}))
        rows = ((data.get("data") or {}).get("searchJobsV3") or {}).get("jobsInPage")
        if not isinstance(rows, list):
            raise ValueError("glints: unexpected response " + json.dumps(data)[:150])
        for j in rows:
            title, jid = _s(j.get("title")), _s(j.get("id"))
            if not title or not jid or jid in seen:
                continue
            seen.add(jid)
            comp = j.get("company") or {}
            country = _s((j.get("country") or {}).get("name"))
            sal = ""
            for s in j.get("salaries") or []:
                if isinstance(s, dict) and (s.get("minAmount") or s.get("maxAmount")):
                    sal = f"{s.get('minAmount') or ''}-{s.get('maxAmount') or ''} {s.get('CurrencyCode') or ''} {s.get('salaryMode') or ''}"
                    break
            yield _job(title, comp.get("name") or comp.get("brandName") or "",
                       _join((j.get("city") or {}).get("name") or "", country),
                       f"https://glints.com/sg/opportunities/jobs/{jid}", C.parse_date(j.get("createdAt")), "", "",
                       "board:glints", sal)
        _pause()


TIA_SHORTENERS = {"bit.ly", "cutt.ly", "goo.gl", "is.gd", "lnkd.in", "rb.gy", "rebrand.ly", "s.id", "shorturl.at",
                  "t.co", "tinyurl.com"}


def read_techinasia(kw, days=None):
    page = FETCH("https://www.techinasia.com/jobs/search", headers={"Accept": "text/html", "User-Agent": BROWSER_UA})
    am = re.search(r"//static\.techinasia\.com(/assets/v5/app\.[0-9a-f]{8}\.js)", page)
    if not am:
        raise ValueError("techinasia: app bundle not found")
    js = FETCH("https://static.techinasia.com" + am.group(1))
    cm = re.search(r'apiKey:\s*"([A-Za-z0-9]{16,64})"\s*,\s*appId:\s*"([A-Za-z0-9]{6,16})"', js)
    if not cm:
        raise ValueError("techinasia: search key not found")
    key, app = cm.groups()
    endpoint = (f"https://{app.lower()}-dsn.algolia.net/1/indexes/*/queries?"
                + urllib.parse.urlencode({"x-algolia-application-id": app, "x-algolia-api-key": key}))
    seen = set()
    for term in _terms(kw):
        body = {"requests": [{"indexName": "job_postings",
                              "params": urllib.parse.urlencode({"query": term, "hitsPerPage": 100, "page": 0})}]}
        data = json.loads(FETCH(endpoint, data=body, headers={"Content-Type": "application/x-www-form-urlencoded",
                                                               "Referer": "https://www.techinasia.com/"}))
        res = (data.get("results") or [{}])[0] or {}
        for h in res.get("hits") or []:
            title = _s(h.get("title"))
            ext = _s(h.get("external_link"))
            if not ext.startswith("https://") or urllib.parse.urlparse(ext).hostname in TIA_SHORTENERS:
                ext = ""
            hid = _s(str(h.get("id") or h.get("objectID") or ""))
            url = ext or (f"https://www.techinasia.com/jobs/{urllib.parse.quote(hid, safe='')}" if hid else "")
            if not title or not url or url in seen:
                continue
            seen.add(url)
            comp = h.get("company")
            if isinstance(comp, str):
                try:
                    comp = json.loads(comp)
                except ValueError:
                    comp = {}
            city = h.get("city") if isinstance(h.get("city"), dict) else {}
            loc = _join(city.get("name") or "", city.get("country_name") or "", "Remote" if h.get("is_remote") else "")
            pub = _s(h.get("published_at"))
            yield _job(title, (comp or {}).get("name", "") if isinstance(comp, dict) else "", loc, url,
                       C.parse_date(pub), h.get("description"), "", "board:techinasia")
        _pause()


def read_mycareersfuture(kw, days=None):
    seen = set()
    for term in _terms(kw):
        data = json.loads(FETCH("https://api.mycareersfuture.gov.sg/v2/search?limit=50&page=0",
                                data={"search": term, "sortBy": ["new_posting_date"], "page": 0}))
        for r in data.get("results") or []:
            md = r.get("metadata") or {}
            jid, title, url = md.get("jobPostId"), _s(r.get("title")), _s(md.get("jobDetailsUrl"))
            if not jid or not title or not url.startswith("https://www.mycareersfuture.gov.sg/") or jid in seen:
                continue
            seen.add(jid)
            comp = (r.get("hiringCompany") or {}).get("name") or (r.get("postedCompany") or {}).get("name") or ""
            dists = ((r.get("address") or {}).get("districts") or [])
            loc = _join(", ".join(d.get("location", "") for d in dists if isinstance(d, dict) and d.get("location")), "Singapore")
            sal = r.get("salary") or {}
            s_txt = f"{sal.get('minimum')}-{sal.get('maximum')} SGD {(sal.get('type') or {}).get('salaryType', '')}" if sal.get("minimum") else ""
            yield _job(title, comp, loc, url, C.parse_date(md.get("newPostingDate")), r.get("description", ""),
                       ", ".join(e.get("employmentType", "") for e in r.get("employmentTypes") or [] if isinstance(e, dict)),
                       "board:mycareersfuture", s_txt)
        _pause()


# ── remote feeds (any country) ───────────────────────────────────────────
def read_4dayweek(kw, days=None):
    for page in (1, 2, 3):
        data = json.loads(FETCH(f"https://4dayweek.io/api/jobs?page={page}"))
        if not isinstance(data.get("jobs"), list):
            raise ValueError("4dayweek: unexpected response (no jobs)")
        for j in data["jobs"]:
            title, slug = _s(j.get("title")), _s(j.get("slug"))
            if j.get("is_expired") is True or not title or not re.match(r"^[A-Za-z0-9][A-Za-z0-9-]*$", slug):
                continue
            first = (j.get("locations") or [{}])[0] or {}
            remote = j.get("work_arrangement") == "remote" or first.get("work_arrangement") == "remote"
            comp = _s(j.get("company_name")) or _s((j.get("company") or {}).get("name") if isinstance(j.get("company"), dict) else "")
            yield _job(title, comp, _join(first.get("city") or "", first.get("country") or "", "Remote" if remote else ""),
                       f"https://4dayweek.io/job/{slug}", X._epoch(j["posted"]) if j.get("posted") else None, "", "",
                       "board:4dayweek")
        if data.get("has_more") is False or len(data["jobs"]) < 25:
            break


def read_workingnomads(kw, days=None):
    rows = json.loads(FETCH("https://www.workingnomads.com/api/exposed_jobs/"))
    if not isinstance(rows, list):
        raise ValueError("workingnomads: unexpected response (not a list)")
    for j in rows:
        title, url = _s(j.get("title")), _s(j.get("url"))
        if not title or not re.match(r"^https?://", url):
            continue
        yield _job(title, j.get("company_name") or "", _join(j.get("location") or "", "Remote", sep=" / "), url,
                   C.parse_date(j.get("pub_date")), j.get("description"), "", "board:workingnomads")


def read_nodesk(kw, days=None):
    xml = FETCH("https://nodesk.co/remote-jobs/index.xml", headers={"Accept": "application/rss+xml, */*"})
    for item in re.findall(r"<item\b[^>]*>[\s\S]*?</item>", xml, re.I):
        raw, link = C.clean_text(_tag(item, "title")), _tag(item, "link").strip()
        if not raw or not re.match(r"^https://([\w-]+\.)?nodesk\.co/", link):
            continue
        i = raw.lower().rfind(" at ")
        title, comp = (raw[:i].strip(), raw[i + 4:].strip()) if i > 0 else (raw, "")
        yield _job(title, comp, "Remote", link, C.parse_date(_tag(item, "pubDate")), _tag(item, "description"),
                   "", "board:nodesk")


# ── registry ─────────────────────────────────────────────────────────────
BOARDS = {
    "seek": read_seek, "arbeitsagentur": read_arbeitsagentur, "platsbanken": read_platsbanken,
    "jobbankca": read_jobbankca, "justjoin": read_justjoin, "nofluffjobs": read_nofluffjobs,
    "itjobs": read_itjobs, "landingjobs": read_landingjobs, "wttj": read_wttj, "builtin": read_builtin,
    "themuse": read_themuse, "glints": read_glints, "techinasia": read_techinasia,
    "mycareersfuture": read_mycareersfuture,
    "4dayweek": read_4dayweek, "workingnomads": read_workingnomads, "nodesk": read_nodesk,
}

# only countries that exist in countries/ (no Belgium file → no vdab)
BOARDS_BY_COUNTRY = {
    "australia": ["seek"],
    "germany": ["arbeitsagentur"],
    "sweden": ["platsbanken"],
    "canada": ["jobbankca"],
    "poland": ["justjoin", "nofluffjobs"],
    "portugal": ["itjobs", "landingjobs"],
    "france": ["wttj"],
    "usa": ["builtin", "themuse"],
    "singapore": ["glints", "techinasia", "mycareersfuture"],
}
REMOTE_FEEDS = ["4dayweek", "workingnomads", "nodesk"]

# boards that only list jobs in one country: the country name is added to a location that lacks it,
# so the country's location words still match small towns ("Darwin NT" → "Darwin NT, Australia")
SINGLE_COUNTRY = {"seek", "arbeitsagentur", "platsbanken", "jobbankca", "justjoin", "itjobs",
                  "mycareersfuture"}

# confidence: "api" = public JSON/XML checked live and worked · "html" = reads page markup ·
# "guess" = could not be checked live (seek and themuse answer 403 to this server's IP; they may work
#           from a home connection — the run marks them "failed" and carries on if not)
CONFIDENCE = {
    "seek": "guess", "arbeitsagentur": "api", "platsbanken": "api", "jobbankca": "api", "justjoin": "api",
    "nofluffjobs": "api", "itjobs": "api", "landingjobs": "api", "wttj": "api", "builtin": "html",
    "themuse": "guess", "glints": "api", "techinasia": "api", "mycareersfuture": "api",
    "4dayweek": "api", "workingnomads": "api", "nodesk": "api",
}

ERRORS = (urllib.error.URLError, TimeoutError, ValueError, ET.ParseError, KeyError, TypeError, OSError)


def sources_for(country, remote=True):
    return list(BOARDS_BY_COUNTRY.get((country or "").lower(), [])) + (REMOTE_FEEDS if remote else [])


def run(country, roles, keywords, loc_words, days, sources=None, allow_remote=True, verbose=True):
    """Read the boards for one country (+ remote feeds), filter, and return (jobs, status, counts)."""
    sources = sources if sources is not None else sources_for(country, allow_remote)
    cutoff = dt.date.today() - dt.timedelta(days=days) if days else None
    seen = C.tracker_urls()
    country_name = (loc_words or [country or ""])[0]
    kept, status = [], {}
    counts = {"fetched": 0, "wrong_role": 0, "wrong_location": 0, "too_old": 0, "seen": 0}
    for name in sources:
        n = 0
        try:
            for j in BOARDS[name](roles, days):
                counts["fetched"] += 1
                if name in SINGLE_COUNTRY and country_name and not C.location_matches(j["location"], [country_name], False):
                    j["location"] = _join(j["location"], country_name)
                if not C.title_matches(j["title"], roles, keywords):
                    counts["wrong_role"] += 1
                elif not C.location_matches(j["location"], loc_words, allow_remote):
                    counts["wrong_location"] += 1
                elif cutoff and j["posted_at"] and (C.parse_date(j["posted_at"]) or cutoff) < cutoff:
                    counts["too_old"] += 1
                elif not j["url"] or j["url"] in seen or any(k["url"] == j["url"] for k in kept):
                    counts["seen"] += 1
                else:
                    j["posted_at"] = j["posted_at"] or "unknown"
                    kept.append(j)
                    n += 1
            status[name] = f"ok ({n} matching)"
        except ERRORS as e:
            status[name] = f"failed ({type(e).__name__}: {str(e)[:120]})"
        if verbose:
            print(f"  {name:<16} {status[name]}")
    return kept, status, counts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--country", default="")
    ap.add_argument("--days", type=int)
    ap.add_argument("--only", help="comma list of boards")
    ap.add_argument("--no-remote", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        for c, names in BOARDS_BY_COUNTRY.items():
            print(f"{c:<10} {', '.join(names)}")
        print(f"{'remote':<10} {', '.join(REMOTE_FEEDS)}")
        return
    country = a.country.lower()
    cfg = C.country_cfg(country) if country else {}
    days = a.days if a.days is not None else (C.window_days(cfg) if cfg else 7)
    sources = [s.strip() for s in a.only.split(",")] if a.only else sources_for(country, not a.no_remote)
    bad = [s for s in sources if s not in BOARDS]
    if bad:
        sys.exit(f"Unknown board(s): {', '.join(bad)}. Use --list.")
    jobs, status, counts = run(country, C.target_roles(), C.title_keywords(), cfg.get("location_keywords", []), days,
                               sources, not a.no_remote)
    print(f"Kept {len(jobs)} of {counts['fetched']}")
    for j in jobs[:20]:
        print(f"  - {j['title']} · {j['company']} · {j['location']} · {j['url']}")


if __name__ == "__main__":
    main()
