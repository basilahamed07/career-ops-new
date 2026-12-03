"""Offline tests for the enterprise hiring-system readers (scripts/ats_more.py). Sample responses only."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import ats_more as M  # noqa: E402

CALLS = []
FIX = {}  # url -> body (str) or callable(data) -> str


def fake_fetch(url, data=None, headers=None, timeout=30):
    CALLS.append((url, data, headers))
    if url not in FIX:
        raise ValueError("no fixture: " + url)
    v = FIX[url]
    return v(data) if callable(v) else v


class FakeSession:
    """Stands in for ats_more._Session: url -> body, records requests."""
    pages = {}
    log = []

    def request(self, url, body=None, headers=None, timeout=30):
        FakeSession.log.append((url, body, headers))
        for prefix, v in FakeSession.pages.items():
            if url.startswith(prefix):
                return v(body) if callable(v) else v
        raise ValueError("no session fixture: " + url)


def run(ats, url, company="Acme"):
    name, info = M.detect_more(url)
    assert name == ats, (url, name)
    return list(M.READERS[ats](info, company, ["AI Engineer"]))


# ── fixtures ─────────────────────────────────────────────────────────────
ICIMS_P0 = """<div class="iCIMS_JobCardItem"><a href="https://careers-acme.icims.com/jobs/101/ai-engineer/job?in_iframe=1">
<h3> AI Engineer </h3></a><span class="field-label">Location </span><span> US-NY-New York </span></div>
<div class="iCIMS_JobCardItem"><a href="https://evil.example/jobs/9/x/job"><h3>Bad</h3></a></div>"""
FIX["https://careers-acme.icims.com/jobs/search?ss=1&pr=0&in_iframe=1"] = ICIMS_P0
FIX["https://careers-acme.icims.com/jobs/search?ss=1&pr=1&in_iframe=1"] = ICIMS_P0  # repeat = end

TALEO_SHELL = ('<a href="jobsearch.ftl?lang=en&portal=101430233">x</a><table id="jobs"><thead><tr><th>Job Title</th>'
               '<th>Location</th><th>Posting Date</th></tr></thead></table>')
FIX["https://acme.taleo.net/careersection/ex/jobsearch.ftl?lang=en"] = TALEO_SHELL
FIX["https://acme.taleo.net/careersection/rest/jobboard/searchjobs?lang=en&portal=101430233"] = lambda d: json.dumps(
    {"requisitionList": [{"contestNo": "2600123", "column": ["ML Engineer", '["Berlin", "Munich"]', "Nov 20, 2026"]}],
     "pagingData": {"totalCount": 1}} if d["pageNo"] == 1 else {"requisitionList": []})

SF_TILES = ('<li class="job-tile job-id-77 x" data-url="/job/Berlin-AI-Engineer/77/">'
            '<a class="jobTitle-link" href="#">AI Engineer</a>'
            '<div id="job-77-desktop-section-city-value">Berlin</div></li>')
FIX["https://jobs.acme.jobs2web.com/tile-search-results/?startrow=0"] = SF_TILES
FIX["https://jobs.acme.jobs2web.com/tile-search-results/?startrow=1"] = SF_TILES  # same ids → stop

FIX["https://careers.acme.successfactors.com/tile-search-results/?startrow=0"] = "<ul></ul>"
FIX["https://careers.acme.successfactors.com/search/"] = '<a href="?locale=en_US">EN</a>'
FIX["https://careers.acme.successfactors.com/services/recruiting/v1/jobs"] = lambda d: json.dumps(
    {"totalJobs": 1, "jobSearchResult": [{"response": {"id": 55, "unifiedStandardTitle": "Data Scientist",
                                                       "unifiedUrlTitle": "Data-Scientist", "jobLocationShort": ["Paris,"],
                                                       "unifiedStandardStart": "11/20/2026"}}]})

FIX["https://careers.acme.com/widgets"] = lambda d: json.dumps(
    {"refineSearch": {"totalHits": 1, "data": {"jobs": [
        {"jobId": "R-1", "title": "AI Engineer", "city": "Dublin", "country": "Ireland", "postedDate": "2026-11-20T00:00:00"}]}}}
    if d["from"] == 0 else {"refineSearch": {"data": {"jobs": []}}})

AVATURE = ('<div class="list-controls"></div><article class="article article--result">'
           '<h3 class="article__header__text__title"><a href="/careers/JobDetail/AI-Engineer/4321">AI Engineer</a></h3>'
           '<span class="list-item-location">London, United Kingdom</span> Posted 20-Nov-2026</article>')
FIX["https://acme.avature.net/careers/SearchJobs?jobOffset=0"] = AVATURE

FIX["https://recruiting.paylocity.com/Recruiting/Jobs/All/0a1b2c3d-1111-2222-3333-444455556666"] = (
    '<script>window.pageData = {"Jobs": [{"JobId": 9001, "JobTitle": "ML Engineer", "LocationName": "Austin, TX",'
    ' "IsRemote": true, "IndeedRemoteType": 1, "PublishedDate": "2026-11-20T10:00:00"},'
    ' {"JobId": 9002, "JobTitle": "Internal only", "IsInternal": true}]};</script>')

FIX["https://recruiting2.ultipro.com/ACM1000ACME/JobBoard/abc-123/JobBoardView/LoadSearchResults"] = lambda d: json.dumps(
    {"totalCount": 1, "opportunities": [{"Id": "op-1", "Title": "AI Engineer", "PostedDate": "2026-11-20T00:00:00Z",
                                         "Locations": [{"Address": {"City": "Toronto", "State": {"Code": "ON"}}}]}]})

ADP_WFN = ("https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/job-requisitions"
           "?cid=C1&ccId=CC2&%24skip=1&%24top=20&lang=en_US&locale=en_US")
FIX[ADP_WFN] = json.dumps({"meta": {"totalNumber": 1}, "jobRequisitions": [
    {"itemID": "9200_1", "requisitionTitle": "Data Engineer", "postDate": "2026-11-20T00:00:00Z",
     "requisitionLocations": [{"nameCode": {"shortName": "Chicago, IL"}}],
     "customFieldGroup": {"stringFields": [{"nameCode": {"codeValue": "ExternalJobID"}, "stringValue": "EXT9"}]}}]})

FIX["https://myjobs.adp.com/public/staffing/v1/career-site/AcmeSite"] = json.dumps({"orgoid": "ABCDEFGH1234"})
FIX["https://myjobs.adp.com/public/staffing/v1/job-requisitions?rb=CareerSite&$top=200&$skip=0"] = json.dumps(
    {"count": 1, "jobRequisitions": [{"reqId": "5001", "jobTitle": "AI Engineer", "requisitionLocations": [
        {"address": {"cityName": "Tunis", "country": {"codeValue": "TUN"}}}]}]})

PAGEUP = ('<table><tbody id="search-results-content"><tr><td><a class="job-link" href="/513/cw/en/job/692434/ai-engineer">'
          'AI Engineer</a></td></tr><tr><td><a class="job-link" href="/999/cw/en/job/1/other">Other tenant</a></td></tr>'
          '</tbody></table>')
FIX["https://careers.pageuppeople.com/513/cw/en/listing/?page=1&page-items=100"] = PAGEUP

CSOD_HOME = '<script>window.csod = {"token":"eyJabc.def-ghi"};</script>'
CSOD_SEARCH = json.dumps({"data": {"totalCount": 1, "requisitions": [
    {"requisitionId": 39585, "displayJobTitle": "AI Engineer", "postingEffectiveDate": "11/20/2026",
     "locations": [{"city": "Washington, DC", "country": "US"}]}]}})

DWR_INIT = """throw 'allowScriptTagRemoting is false.';
//#DWR-REPLY
var s0={};var s1={};var s2=[];s0.fieldName="country";s0.fieldType="picklist";s1.value="en_US";s1.searchScope="1";
dwr.engine._remoteHandleCallback('0','0',[s0,s1]);
"""
DWR_SEARCH = """//#DWR-REPLY
var s0={};var s1=[];var s2={};s0.postingCount=1;s0.detailURLPrefix="/career?career%5fjob%5freq%5fid=";
s0.postings=s1;s1[0]=s2;s2.id=12345;s2.title="AI Engineer \\u00e9";s2.postingDate="25/11/2026";s2.defaultLocale="es_ES";
dwr.engine._remoteHandleCallback('1','0',s0);
"""


class AtsMoreTests(unittest.TestCase):
    def setUp(self):
        M.FETCH = fake_fetch
        M.SLEEP = lambda s: None
        M.SESSION = FakeSession
        FakeSession.pages, FakeSession.log = {}, []
        CALLS.clear()

    def test_detect(self):
        cases = {
            "https://careers-acme.icims.com/jobs/search?ss=1": ("icims", "origin", "https://careers-acme.icims.com"),
            "https://acme.taleo.net/careersection/ex/jobsearch.ftl?lang=fr": ("taleo", "lang", "fr"),
            "https://careers.who.int/careersection/ex/jobdetail.ftl?job=1": ("taleo", "section", "ex"),
            "https://career5.successfactors.eu/career?company=ACME001&navBarLevel=JOB_SEARCH":
                ("successfactors-classic", "company", "ACME001"),
            "https://jobs.acme.jobs2web.com/search/?q=": ("successfactors", "base", "https://jobs.acme.jobs2web.com"),
            "https://careers.acme.com/global/en/search-results": ("phenom", "lang", "en_global"),
            "https://careers.acme.com/us/en/job/R-1/AI": ("phenom", "country", "us"),
            "https://acme.avature.net/careers": ("avature", "search", "https://acme.avature.net/careers/SearchJobs"),
            "https://acme.csod.com/ux/ats/careersite/4/home?c=acmecorp": ("csod", "corp", "acmecorp"),
            "https://recruiting.paylocity.com/Recruiting/Jobs/All/0A1B2C3D-1111-2222-3333-444455556666":
                ("paylocity", "guid", "0a1b2c3d-1111-2222-3333-444455556666"),
            "https://recruiting2.ultipro.com/ACM1000ACME/JobBoard/abc-123/?q=": ("ultipro", "tenant", "ACM1000ACME"),
            "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=C1&ccId=CC2":
                ("adp-workforcenow", "ccId", "CC2"),
            "https://myjobs.adp.com/AcmeSite/cx/job-listing": ("adp-myjobs", "site", "AcmeSite"),
            "https://careers.pageuppeople.com/513/cw/en/listing/": ("pageup", "tenant", "513"),
        }
        for url, (ats, key, val) in cases.items():
            name, info = M.detect_more(url)
            self.assertEqual(name, ats, url)
            self.assertEqual(info[key], val, url)

    def test_not_detected(self):
        for url in ["https://tre.taleo.net/careersection/x/jobsearch.ftl",
                    "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=C1",
                    "https://myjobs.adp.com/public/x", "https://evil.com/recruiting.ultipro.com/T/JobBoard/B/",
                    "https://acme.example/careers", "https://recruiting.paylocity.com/Recruiting/Jobs/All/bad"]:
            self.assertEqual(M.detect_more(url), (None, None), url)

    def test_shape_and_registry(self):
        self.assertEqual(set(M.READERS), set(M.CONFIDENCE))
        self.assertNotIn("oraclecloud", M.READERS)  # ats_extra's "oracle" reader already covers it
        self.assertTrue(set(M.CONFIDENCE.values()) <= {"api", "html", "guess"})
        self.assertEqual(M.info_for("phenom", "https://career.acme.com")["prefix"], "global/en")
        self.assertEqual(M.info_for("successfactors", "https://careers.acme.org/search/")["base"],
                         "https://careers.acme.org")
        self.assertTrue(M.LINK_RE.search('href="https://acme.avature.net/careers"'))

    def test_icims(self):
        jobs = run("icims", "https://careers-acme.icims.com/jobs")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["title"], "AI Engineer")
        self.assertEqual(jobs[0]["location"], "US-NY-New York")
        self.assertEqual(jobs[0]["url"], "https://careers-acme.icims.com/jobs/101/ai-engineer/job")
        self.assertEqual(jobs[0]["source"], "careers:icims")

    def test_taleo(self):
        jobs = run("taleo", "https://acme.taleo.net/careersection/ex/jobsearch.ftl?lang=en")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["location"], "Berlin; Munich")
        self.assertEqual(jobs[0]["posted_at"], "2026-11-20")
        self.assertEqual(jobs[0]["url"], "https://acme.taleo.net/careersection/ex/jobdetail.ftl?job=2600123&lang=en")

    def test_taleo_private_section(self):
        FIX["https://priv.taleo.net/careersection/x/jobsearch.ftl?lang=en"] = "<html>login</html>"
        with self.assertRaises(ValueError):
            run("taleo", "https://priv.taleo.net/careersection/x/jobsearch.ftl")

    def test_successfactors_tiles(self):
        jobs = run("successfactors", "https://jobs.acme.jobs2web.com/")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["location"], "Berlin")
        self.assertEqual(jobs[0]["url"], "https://jobs.acme.jobs2web.com/job/Berlin-AI-Engineer/77/")

    def test_successfactors_csb_fallback(self):
        jobs = run("successfactors", "https://careers.acme.successfactors.com/search/")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["url"], "https://careers.acme.successfactors.com/job/Data-Scientist/55-en_US")
        self.assertEqual(jobs[0]["location"], "Paris")
        self.assertEqual(jobs[0]["posted_at"], "2026-11-20")

    def test_phenom(self):
        jobs = run("phenom", "https://careers.acme.com/global/en/search-results")
        self.assertEqual(jobs[0]["url"], "https://careers.acme.com/global/en/job/R-1/AI-Engineer")
        self.assertEqual(jobs[0]["location"], "Dublin, Ireland")
        self.assertEqual(jobs[0]["posted_at"], "2026-11-20")
        self.assertEqual(CALLS[0][1]["lang"], "en_global")

    def test_avature(self):
        jobs = run("avature", "https://acme.avature.net/careers")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["url"], "https://acme.avature.net/careers/JobDetail/AI-Engineer/4321")
        self.assertEqual(jobs[0]["location"], "London, United Kingdom")
        self.assertEqual(jobs[0]["posted_at"], "2026-11-20")

    def test_csod_uses_session_token(self):
        FakeSession.pages = {"https://acme.csod.com/ux/ats/careersite/4/home": CSOD_HOME,
                             "https://acme.csod.com/services/x/career-site/v1/search": CSOD_SEARCH}
        jobs = run("csod", "https://acme.csod.com/ux/ats/careersite/4/home?c=acmecorp")
        self.assertEqual(jobs[0]["url"],
                         "https://acme.csod.com/ux/ats/careersite/4/home/requisition/39585?c=acmecorp")
        self.assertEqual(jobs[0]["location"], "Washington, DC, US")
        self.assertEqual(jobs[0]["posted_at"], "2026-11-20")
        self.assertEqual(FakeSession.log[1][2]["Authorization"], "Bearer eyJabc.def-ghi")
        self.assertEqual(json.loads(FakeSession.log[1][1])["careerSiteId"], 4)

    def test_csod_no_token(self):
        FakeSession.pages = {"https://acme.csod.com/": "<html></html>"}
        with self.assertRaises(ValueError):
            run("csod", "https://acme.csod.com/ux/ats/careersite/4/home?c=acmecorp")

    def test_paylocity(self):
        jobs = run("paylocity", "https://recruiting.paylocity.com/Recruiting/Jobs/All/0a1b2c3d-1111-2222-3333-444455556666")
        self.assertEqual(len(jobs), 1)  # internal posting dropped
        self.assertEqual(jobs[0]["location"], "Austin, TX, Hybrid")
        self.assertEqual(jobs[0]["url"], "https://recruiting.paylocity.com/Recruiting/Jobs/Details/9001")

    def test_ultipro(self):
        jobs = run("ultipro", "https://recruiting2.ultipro.com/ACM1000ACME/JobBoard/abc-123/")
        self.assertEqual(jobs[0]["location"], "Toronto, ON")
        self.assertIn("OpportunityDetail?opportunityId=op-1", jobs[0]["url"])
        self.assertEqual(CALLS[0][1]["opportunitySearch"]["Skip"], 0)

    def test_adp_workforcenow(self):
        jobs = run("adp-workforcenow",
                   "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=C1&ccId=CC2")
        self.assertEqual(jobs[0]["location"], "Chicago, IL")
        self.assertIn("jobId=EXT9", jobs[0]["url"])
        self.assertIn("jwId=9200_1", jobs[0]["url"])

    def test_adp_myjobs(self):
        jobs = run("adp-myjobs", "https://myjobs.adp.com/AcmeSite/cx/job-listing")
        self.assertEqual(jobs[0]["url"], "https://myjobs.adp.com/AcmeSite/cx/job-details?rb=CareerSite&reqId=5001")
        self.assertEqual(jobs[0]["location"], "Tunis, TUN")
        self.assertEqual(CALLS[1][2]["orgoid"], "ABCDEFGH1234")

    def test_pageup(self):
        jobs = run("pageup", "https://careers.pageuppeople.com/513/cw/en/listing/")
        self.assertEqual(len(jobs), 1)  # other tenant's link ignored
        self.assertEqual(jobs[0]["url"], "https://careers.pageuppeople.com/513/cw/en/job/692434")

    def test_pageup_not_listing(self):
        FIX["https://careers.pageuppeople.com/1/cw/en/listing/?page=1&page-items=100"] = "<html>login</html>"
        with self.assertRaises(ValueError):
            run("pageup", "https://careers.pageuppeople.com/1/cw/en/listing/")

    def test_dwr_round_trip(self):
        lines = M.dwr_params([{"a": "x y", "b": [1, True]}, None])
        self.assertIn("c0-param1=null:null", lines)
        self.assertTrue(any(l.startswith("c0-param0=Object_Object:{a:reference:") for l in lines))
        self.assertIn("string:x%20y", "\n".join(lines))
        objs = M.parse_dwr(DWR_SEARCH)
        res = [o for o in objs if isinstance(o, dict) and "postings" in o][0]
        self.assertEqual(res["postings"][0]["title"], "AI Engineer é")
        with self.assertRaises(ValueError):
            M.parse_dwr("<html>login</html>")

    def test_successfactors_classic(self):
        def dwr(body):
            return DWR_SEARCH if "c0-methodName=search" in body else DWR_INIT
        FakeSession.pages = {"https://career5.successfactors.eu/career?": (
            '<html lang="en-US"><script>var ajaxSecKey="KEY123";</script></html>'),
            "https://career5.successfactors.eu/xi/ajax/remoting/": dwr}
        jobs = run("successfactors-classic", "https://career5.successfactors.eu/career?company=ACME001")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["url"], "https://career5.successfactors.eu/career?career_job_req_id=12345")
        self.assertEqual(jobs[0]["posted_at"], "2026-11-25")  # 25 > 12 → day first
        search = [l for l in FakeSession.log if "search.dwr" in l[0]][0]
        self.assertEqual(search[2]["X-CSRF-Token"], "KEY123")

    def test_errors_propagate(self):
        with self.assertRaises(ValueError):
            run("icims", "https://nope.icims.com/jobs")


if __name__ == "__main__":
    unittest.main()
