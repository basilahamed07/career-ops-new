"""Offline tests for scripts/ats_more2.py (18 smaller hiring systems). Sample responses only, no network."""
import datetime as dt
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import ats_more2 as M  # noqa: E402

D1 = (dt.date.today() - dt.timedelta(days=1)).isoformat()
MS1 = int(dt.datetime.combine(dt.date.today() - dt.timedelta(days=1), dt.time(12)).timestamp() * 1000)
UUID = "11111111-2222-3333-4444-555555555555"

ZOHO_JOBS = json.dumps([{"id": 7001, "Posting_Title": "AI Engineer", "City": "Pune", "Country": "India",
                         "Date_Opened": D1, "Publish": True},
                        {"id": 7002, "Posting_Title": "Closed", "Is_Locked": True}]).replace('"', "&quot;")

FIX = {
    # join
    "https://join.com/companies/acme": '<script id="__NEXT_DATA__" type="application/json">'
        + json.dumps({"props": {"pageProps": {"initialState": {"company": {"id": 42}}}}}) + "</script>",
    "https://join.com/candidate-api/graphql": json.dumps({"data": {"publicJobs": {"items": [
        {"id": 9, "title": "AI Engineer", "createdAt": D1 + "T08:00:00Z", "descriptionHtml": "<p>LLM</p>",
         "workplaceType": "HYBRID", "city": {"cityName": "Berlin"}, "country": {"name": "Germany"}}],
        "pageInfo": {"pageCount": 1}}}}),
    # applicantpro
    "https://acme.applicantpro.com/jobs/": "<script>var domainId = 1234;</script>",
    "https://acme.applicantpro.com/core/jobs/1234?getParams=%7B%7D": json.dumps({"success": True, "data": {"jobs": [
        {"id": 55, "title": "AI Engineer", "city": "Boston", "abbreviation": "MA", "startDateRef": "Oct 19, 2026",
         "minSalary": "90000", "maxSalary": "120000", "payTypeFrame": "per year"}]}}),
    # homerun
    "https://feed.homerun.co/acme": """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
        <entry><title><![CDATA[LLM Engineer]]></title><link rel="alternate" href="https://acme.homerun.co/llm-engineer"/>
        <updated>%sT10:00:00+00:00</updated><location><name>Amsterdam</name></location>
        <description><![CDATA[<p>Build agents</p>]]></description><salary_indication>EUR 70,000 to 90,000 per year</salary_indication>
        </entry></feed>""" % D1,
    # hibob
    "https://acme.careers.hibob.com/api/job-ad": json.dumps({"jobAdDetails": [
        {"id": "abc-1", "title": "AI Engineer", "site": "London", "country": "United Kingdom",
         "workspaceTypeId": "remote", "publishedAt": D1 + "T00:00:00Z", "description": "<p>x</p>"}]}),
    # hirehive
    "https://acme.hirehive.com/api/v2/jobs?page=1&page_size=100": json.dumps({"items": [
        {"title": "AI Engineer", "hosted_url": "https://acme.hirehive.com/ai-engineer", "location": "Dublin",
         "country": {"name": "Ireland"}, "published_date": D1, "description": {"html": "<p>RAG</p>"}}],
        "meta": {"has_next_page": False}}),
    # trakstar
    "https://jsapi.recruiterbox.com/v1/openings?client_name=acme&limit=100&offset=0": json.dumps({"objects": [
        {"id": 77, "title": "AI Engineer", "location": {"city": "Austin", "state": "TX", "country": "USA"},
         "allows_remote": True}], "meta": {"total": 1}}),
    # taleez
    "https://acme.taleez.com/api/careez": json.dumps({"jobs": [
        {"id": 3, "label": "Ingénieur IA", "slug": "ingenieur-ia-3", "location": {"city": "Paris", "country": "FR"},
         "creationDate": MS1}]}),
    # keka
    "https://acme.keka.com/careers": '<link href="https://cdn.keka.com/ats/documents/%s/careerportal/x.css">' % UUID,
    "https://acme.keka.com/careers/api/embedjobs/default/active/" + UUID: json.dumps([
        {"id": 501, "title": "AI Engineer", "jobLocations": [{"city": "Hyderabad", "countryName": "India"}],
         "publishedOn": D1 + "T05:00:00Z", "description": "<p>x</p>"}]),
    # darwinbox
    "https://acme.darwinbox.in/ms/candidateapi/job/alljobs?companyId=main": json.dumps({"status": "success", "data": [
        {"id": "a1b2", "title": "GenAI Engineer", "tool_tip_locations": ["Bengaluru, India"],
         "created_on": D1, "jd": "<p>x</p>"}]}),
    # turbohire
    "https://thapi.azurewebsites.net/api/token/noauth": json.dumps({"access_token": "tok"}),
    "https://thapi.azurewebsites.net/api/publicorganizations?accountName=acme": json.dumps({"OrgID": UUID}),
    "https://thapi.azurewebsites.net/api/careerpagev2/filteredjobs?orgId=%s&pageType=0" % UUID: json.dumps({"Result": [
        {"JobTitle": "AI Engineer", "JobIdObfuscated": "XyZ%3D", "Location": json.dumps([{"Address": "Chennai"}]),
         "PublishedDate": D1 + "T00:00:00"}]}),
    # zoho
    "https://acme.zohorecruit.com/jobs/Careers": f'<input type="hidden" id="jobs" value="{ZOHO_JOBS}">',
    # prevueaps
    "https://acme.prevueaps.ca/jobs/": '<div data-domain-id="88"></div>',
    # schoolspring
    "SCHOOLSPRING": json.dumps({"success": True, "value": {"jobsList": [
        {"jobId": 6001, "title": "AI Teacher", "location": "Vancouver, WA", "employer": "Acme SD", "displayDate": D1}]}}),
    # softgarden
    "https://acme.softgarden.io/de/widgets/jobs": '<div class="matchElement" id="job_id_123"><a href="/job/123/AI-Engineer">'
        'AI Engineer (m/w/d)</a><span class="location-view-item">München</span>'
        '<div class="matchValue date">%s</div></div>' % (dt.date.today() - dt.timedelta(days=1)).strftime("%d.%m.%Y"),
    # rexx
    "https://jobs.acme.de/stellenangebote.html": '<link rel="alternate" type="application/rss+xml" href="/feed.rss">'
        '<div id="joboffers"><div class="joboffer_container"><a href="https://jobs.acme.de/AI-Engineer-de-j17.html">'
        'AI Engineer</a><span class="job_standort">Hamburg</span></div></div>',
    "https://jobs.acme.de/feed.rss": "<rss><channel><item><link>https://jobs.acme.de/AI-Engineer-de-j17.html</link>"
        "<pubDate>%s</pubDate></item></channel></rss>" % (dt.date.today() - dt.timedelta(days=1)).strftime("%a, %d %b %Y 10:00:00 +0000"),
    # factorial
    "https://acme.factorialhr.de/": "<li class='job-offer-item' data-job-postings-url='https://acme.factorialhr.de/job_posting/ai-engineer-9'"
        " data-is-remote='true' data-location-key='city:Madrid'><h4 class='factorial__headingFontFamily'>AI Engineer</h4></li>",
    # comeet
    "https://www.comeet.com/jobs/acme/1A.B2C": "<script>COMPANY_POSITIONS_DATA = " + json.dumps([
        {"name": "AI Engineer", "url_active_page": "https://www.comeet.com/jobs/acme/1A.B2C/ai-engineer/2B.C3D",
         "location": {"name": "Tel Aviv", "is_remote": True}, "time_updated": D1 + "T00:00:00Z"}]) + ";\n</script>",
    # dover
    "https://app.dover.com/api/v1/careers-page-slug/acme": json.dumps({"id": UUID, "name": "Acme"}),
    "https://app.dover.com/api/v1/careers-page/%s/jobs?limit=300&offset=0" % UUID: json.dumps({"results": [
        {"id": "j1", "title": "Founding AI Engineer", "locations": [{"location_type": "REMOTE", "name": "United States"}]},
        {"id": "j2", "title": "Sample", "is_sample": True}], "next": None}),
}
FIX["https://acme.prevueaps.ca/core/jobs/88?getParams=" + __import__("urllib.parse").parse.quote(json.dumps(M.PREVUE_PARAMS))] = \
    json.dumps({"data": {"jobs": [{"id": 12, "title": "AI Analyst", "jobUrl": "https://acme.prevueaps.ca/jobs/12",
                                   "city": "Woodstock", "abbreviation": "ON"}]}})

CALLS = []


def fake(url, data=None, headers=None, timeout=30):
    CALLS.append((url, data, headers))
    if url.startswith("https://api.schoolspring.com/"):
        return FIX["SCHOOLSPRING"]
    if url not in FIX:
        raise ValueError("no fixture: " + url)
    return FIX[url]


CASES = [  # (careers url, ats, expected title, expected url, location part)
    ("https://join.com/companies/acme", "join", "AI Engineer", "https://join.com/companies/acme/9", "Berlin, Germany (hybrid)"),
    ("https://acme.applicantpro.com/jobs/", "applicantpro", "AI Engineer", "https://acme.applicantpro.com/jobs/55", "Boston, MA"),
    ("https://acme.homerun.co", "homerun", "LLM Engineer", "https://acme.homerun.co/llm-engineer", "Amsterdam"),
    ("https://acme.careers.hibob.com/jobs", "hibob", "AI Engineer", "https://acme.careers.hibob.com/jobs/abc-1", "Remote"),
    ("https://acme.hirehive.com/", "hirehive", "AI Engineer", "https://acme.hirehive.com/ai-engineer", "Dublin, Ireland"),
    ("https://acme.hire.trakstar.com", "trakstar", "AI Engineer", "https://acme.hire.trakstar.com/jobs/77/", "Remote (Austin, TX, USA)"),
    ("https://acme.taleez.com", "taleez", "Ingénieur IA", "https://taleez.com/apply/ingenieur-ia-3", "Paris"),
    ("https://acme.keka.com/careers", "keka", "AI Engineer", "https://acme.keka.com/careers/jobdetails/501", "Hyderabad, India"),
    ("https://acme.darwinbox.in/ms/candidatev2/main/careers/allJobs", "darwinbox", "GenAI Engineer",
     "https://acme.darwinbox.in/ms/candidatev2/main/careers/jobDetails/a1b2", "Bengaluru"),
    ("https://acme.turbohire.co/", "turbohire", "AI Engineer", "https://acme.turbohire.co/job/publicjobs/XyZ%3D", "Chennai"),
    ("https://acme.zohorecruit.com/jobs/Careers", "zoho-recruit", "AI Engineer",
     "https://acme.zohorecruit.com/jobs/Careers/7001", "Pune, India"),
    ("https://acme.prevueaps.ca/jobs/", "prevueaps", "AI Analyst", "https://acme.prevueaps.ca/jobs/12", "Woodstock, ON"),
    ("https://acmesd.schoolspring.com/", "schoolspring", "AI Teacher", "https://acmesd.schoolspring.com/?jobid=6001", "Vancouver"),
    ("https://acme.softgarden.io/de/widgets/jobs", "softgarden", "AI Engineer (m/w/d)",
     "https://acme.softgarden.io/job/123/AI-Engineer", "München"),
    ("https://jobs.acme.de/stellenangebote.html", "rexx", "AI Engineer", "https://jobs.acme.de/AI-Engineer-de-j17.html", "Hamburg"),
    ("https://acme.factorialhr.de", "factorial", "AI Engineer", "https://acme.factorialhr.de/job_posting/ai-engineer-9", "Madrid"),
    ("https://www.comeet.com/jobs/acme/1A.B2C", "comeet", "AI Engineer",
     "https://www.comeet.com/jobs/acme/1A.B2C/ai-engineer/2B.C3D", "Tel Aviv, Remote"),
    ("https://app.dover.com/jobs/acme", "dover", "Founding AI Engineer", "https://app.dover.com/apply/Acme/j1", "Remote (United States)"),
]


class AtsMore2Tests(unittest.TestCase):
    def setUp(self):
        M.FETCH = fake
        CALLS.clear()

    def test_every_system_has_reader_and_confidence(self):
        names = {c[1] for c in CASES}
        self.assertEqual(len(names), 18)
        self.assertEqual(names, set(M.READERS))
        for n in names:
            self.assertIn(M.CONFIDENCE[n], ("api", "html", "guess"))

    def test_readers(self):
        for url, ats, title, link, loc in CASES:
            with self.subTest(ats=ats):
                got, info = M.detect_more(url)
                self.assertEqual(got, ats)
                jobs = list(M.READERS[ats](info, "Acme", ["AI Engineer"]))
                self.assertEqual(len(jobs), 1, jobs)
                j = jobs[0]
                self.assertEqual(j["title"], title)
                self.assertEqual(j["url"], link)
                self.assertIn(loc, j["location"])
                self.assertEqual(j["source"], "careers:" + ats)
                for k in ("company", "posted_at", "description", "salary_text", "years_text", "job_type"):
                    self.assertIn(k, j)

    def test_dates_and_salary(self):
        jobs = {}
        for url, ats, *_ in CASES:
            _, info = M.detect_more(url)
            jobs[ats] = list(M.READERS[ats](info, "Acme", []))[0]
        for ats in ("join", "homerun", "hibob", "hirehive", "taleez", "keka", "darwinbox", "turbohire",
                    "zoho-recruit", "schoolspring", "softgarden", "rexx", "comeet"):
            self.assertEqual(jobs[ats]["posted_at"], D1, ats)
        self.assertEqual(jobs["applicantpro"]["posted_at"], "2026-10-19")
        self.assertIn("90000-120000", jobs["applicantpro"]["salary_text"])
        self.assertIn("90,000", jobs["homerun"]["salary_text"])

    def test_requests_carry_needed_headers_and_bodies(self):
        _, info = M.detect_more("https://acme.careers.hibob.com/")
        list(M.read_hibob(info, "Acme", []))
        self.assertEqual(CALLS[-1][2]["companyidentifier"], "acme")
        _, info = M.detect_more("https://join.com/companies/acme")
        list(M.read_join(info, "Acme", []))
        self.assertEqual(CALLS[-1][1]["variables"]["input"]["companyId"], 42)
        _, info = M.detect_more("https://acme.turbohire.co/")
        list(M.read_turbohire(info, "Acme", []))
        self.assertEqual(CALLS[-1][2]["Authorization"], "Bearer tok")

    def test_detection_rejects_vendor_pages(self):
        for url in ("https://www.hirehive.com/", "https://app.turbohire.co/", "https://www.keka.com/careers",
                    "https://api.schoolspring.com/x", "https://www.taleez.com", "https://example.com/careers",
                    "https://feed.homerun.co/"):
            self.assertEqual(M.detect_more(url), (None, None), url)

    def test_detection_variants(self):
        self.assertEqual(M.detect_more("https://feed.homerun.co/acme")[1], {"slug": "acme"})
        self.assertEqual(M.detect_more("https://acme.recruiterbox.com/")[1], {"client": "acme"})
        self.assertEqual(M.detect_more("https://acme.factorialhr.com/")[1], {"origin": "https://acme.factorial.com"})
        self.assertEqual(M.detect_more("https://acme.softgarden.io/en/vacancies")[1],
                         {"widget": "https://acme.softgarden.io/en/widgets/jobs"})
        self.assertEqual(M.detect_more("https://acme.rexx-systems.com/")[1],
                         {"list_url": "https://acme.rexx-systems.com/stellenangebote.html"})
        self.assertEqual(M.detect_more("https://app.dover.com/Acme%20Inc/careers/" + UUID)[1],
                         {"company": "Acme Inc", "board": UUID})
        ats, info = M.detect_more("https://www.comeet.co/careers-api/2.0/company/1A.B2C/positions?token=T")
        self.assertEqual(ats, "comeet")
        self.assertIn("token=T", info["api"])

    def test_bad_response_raises(self):
        FIX["https://acme.taleez.com/api/careez"], old = json.dumps({"oops": 1}), FIX["https://acme.taleez.com/api/careez"]
        try:
            with self.assertRaises(ValueError):
                list(M.read_taleez({"tenant": "acme"}, "Acme", []))
        finally:
            FIX["https://acme.taleez.com/api/careez"] = old


if __name__ == "__main__":
    unittest.main()
