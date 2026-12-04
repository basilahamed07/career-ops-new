"""Offline tests for scripts/scan_careers.py — sample API responses, no network.

Run:  python -m unittest discover -s tests
"""
import datetime as dt
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import scan_careers as S  # noqa: E402

TODAY = dt.date.today()
D1 = (TODAY - dt.timedelta(days=1)).isoformat()
OLD = (TODAY - dt.timedelta(days=60)).isoformat()
MS1 = int(dt.datetime.combine(TODAY - dt.timedelta(days=1), dt.time()).timestamp() * 1000)

FIXTURES = {
    "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true": json.dumps({"jobs": [
        {"title": "AI Engineer", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/1",
         "location": {"name": "Singapore"}, "first_published": D1, "content": "&lt;p&gt;Build LLM apps&lt;/p&gt;"},
        {"title": "Account Executive", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/2",
         "location": {"name": "Singapore"}, "first_published": D1},
        {"title": "LLM Engineer", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/3",
         "location": {"name": "London"}, "first_published": D1},
        {"title": "GenAI Engineer", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/4",
         "location": {"name": "Singapore"}, "first_published": OLD},
    ]}),
    "https://api.lever.co/v0/postings/leco?mode=json": json.dumps([
        {"text": "Senior AI Engineer", "hostedUrl": "https://jobs.lever.co/leco/a", "createdAt": MS1,
         "categories": {"location": "Dubai", "commitment": "Full-time"}, "descriptionPlain": "Agents"},
        {"text": "AI Engineer", "hostedUrl": "https://jobs.lever.co/leco/b", "createdAt": MS1,
         "categories": {"location": "Berlin"}, "workplaceType": "remote"},
    ]),
    "https://api.ashbyhq.com/posting-api/job-board/ash?includeCompensation=true": json.dumps({"jobs": [
        {"title": "LLM Engineer", "jobUrl": "https://jobs.ashbyhq.com/ash/1", "location": "Bengaluru",
         "publishedAt": D1, "isListed": True, "compensation": {"compensationTierSummary": "₹30L – ₹45L"}},
        {"title": "AI Engineer", "jobUrl": "https://jobs.ashbyhq.com/ash/2", "location": "Bengaluru",
         "publishedAt": D1, "isListed": False},
    ]}),
    "https://api.smartrecruiters.com/v1/companies/smco/postings?limit=100&offset=0&status=PUBLIC": json.dumps({
        "content": [{"id": "77", "name": "Machine Learning Engineer", "releasedDate": D1,
                     "location": {"city": "Singapore", "country": "sg"}}]}),
    "https://apply.workable.com/api/v1/widget/accounts/wk?details=true": json.dumps({"jobs": [
        {"title": "AI Engineer", "url": "https://apply.workable.com/j/X1", "city": "Abu Dhabi",
         "country": "United Arab Emirates", "published_on": D1}]}),
    "https://rc.recruitee.com/api/offers/": json.dumps({"offers": [
        {"title": "Python Automation Engineer", "careers_url": "https://rc.recruitee.com/o/py",
         "location": "Singapore", "published_at": D1}]}),
    "https://tt.teamtailor.com/jobs.rss": f"""<?xml version="1.0"?><rss><channel>
        <item><title>AI Engineer</title><link>https://tt.teamtailor.com/jobs/1-ai</link>
        <pubDate>{(TODAY - dt.timedelta(days=1)).strftime('%a, %d %b %Y 10:00:00 +0000')}</pubDate>
        <description>Hybrid in Dubai</description><location><city>Dubai</city></location></item>
        </channel></rss>""",
    "https://pz.jobs.personio.de/xml": f"""<?xml version="1.0"?><workzag-jobs>
        <position><id>55</id><office>Munich</office><name>GenAI Engineer</name><createdAt>{D1}T09:00:00+00:00</createdAt>
        <jobDescriptions><jobDescription><name>Tasks</name><value>&lt;p&gt;RAG&lt;/p&gt;</value></jobDescription></jobDescriptions>
        </position></workzag-jobs>""",
    "https://bb.bamboohr.com/careers/list": json.dumps({"result": [
        {"id": "9", "jobOpeningName": "AI Engineer", "location": {"city": "Chennai", "state": "TN"}}]}),
}


def fake_fetch(url, data=None, headers=None, timeout=30):
    if "myworkdayjobs.com" in url:
        assert data is not None and "searchText" in data
        if data["offset"] > 0:
            return json.dumps({"jobPostings": []})
        return json.dumps({"jobPostings": [
            {"title": "AI Engineer", "externalPath": "/job/Singapore/AI-Engineer_R1", "locationsText": "Singapore",
             "postedOn": "Posted Yesterday"},
            {"title": "AI Engineer II", "externalPath": "/job/Singapore/AI-Engineer-II_R2", "locationsText": "Singapore",
             "postedOn": "Posted 30+ Days Ago"},
        ]})
    if url in FIXTURES:
        return FIXTURES[url]
    raise ValueError(f"no fixture for {url}")


ROLES = ["AI Engineer", "LLM Engineer", "GenAI Engineer"]
KW = ["AI", "LLM", "Machine Learning", "Python"]


class DetectTests(unittest.TestCase):
    def test_detect_all(self):
        cases = {
            "https://job-boards.greenhouse.io/acme": "greenhouse",
            "https://boards.greenhouse.io/embed/job_board?for=acme": "greenhouse",
            "https://jobs.lever.co/leco": "lever",
            "https://jobs.eu.lever.co/leco": "lever",
            "https://jobs.ashbyhq.com/ash": "ashby",
            "https://acme.wd5.myworkdayjobs.com/en-US/External": "workday",
            "https://wd3.myworkdaysite.com/recruiting/acme/Careers": "workday",
            "https://jobs.smartrecruiters.com/smco": "smartrecruiters",
            "https://apply.workable.com/wk/": "workable",
            "https://rc.recruitee.com/": "recruitee",
            "https://tt.teamtailor.com/jobs": "teamtailor",
            "https://pz.jobs.personio.de/": "personio",
            "https://bb.bamboohr.com/careers": "bamboohr",
        }
        for url, ats in cases.items():
            self.assertEqual(S.detect(url)[0], ats, url)
        self.assertEqual(S.detect("https://www.example.com/careers")[0], None)

    def test_workday_endpoint(self):
        _, info = S.detect("https://acme.wd5.myworkdayjobs.com/en-US/External")
        self.assertEqual(info["api"], "https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/External/jobs")
        self.assertEqual(info["job_base"], "https://acme.wd5.myworkdayjobs.com/External")

    def test_discover(self):
        S.FETCH = lambda url, **k: '<iframe src="https://jobs.ashbyhq.com/ash/embed"></iframe> <a href="https://jobs.lever.co/leco">x</a>'
        found = dict((a, u) for a, u in S.discover("https://acme.com/careers"))
        self.assertIn("ashby", found)
        self.assertIn("lever", found)


class ScanTests(unittest.TestCase):
    def setUp(self):
        self._old = (S.FETCH, S.C.tracker_urls, S.SLEEP, dict(S.P.HOST_GAP))
        S.FETCH = fake_fetch
        S.C.tracker_urls = lambda: {"https://jobs.lever.co/leco/zzz"}
        S.SLEEP = lambda *_: None
        S.P.HOST_GAP = {}

    def tearDown(self):
        S.FETCH, S.C.tracker_urls, S.SLEEP, S.P.HOST_GAP = self._old

    def run_scan(self, rows, loc):
        comps = [{"company": c, "country": "x", "careers_url": u} for c, u in rows]
        return S.scan(comps, "x", 3, ROLES, KW, loc)

    def test_greenhouse_filters(self):
        jobs, status, counts = self.run_scan([("Acme", "https://job-boards.greenhouse.io/acme")], ["Singapore"])
        self.assertEqual([j["title"] for j in jobs], ["AI Engineer"])
        self.assertEqual(jobs[0]["description"], "Build LLM apps")
        self.assertEqual(counts["wrong_role"], 1)
        self.assertEqual(counts["wrong_location"], 1)
        self.assertEqual(counts["too_old"], 1)

    def test_every_ats(self):
        rows = [
            ("Leco", "https://jobs.lever.co/leco"), ("Ash", "https://jobs.ashbyhq.com/ash"),
            ("WD", "https://acme.wd5.myworkdayjobs.com/External"), ("SM", "https://jobs.smartrecruiters.com/smco"),
            ("WK", "https://apply.workable.com/wk"), ("RC", "https://rc.recruitee.com"),
            ("TT", "https://tt.teamtailor.com"), ("PZ", "https://pz.jobs.personio.de"),
            ("BB", "https://bb.bamboohr.com"),
        ]
        jobs, status, _ = self.run_scan(rows, [])
        by = {j["company"]: j for j in jobs}
        self.assertTrue(all("ok" in s for s in status.values()), status)
        self.assertEqual([j for j in jobs if j["url"].endswith("/a")][0]["location"], "Dubai")
        self.assertIn("Remote", [j for j in jobs if j["url"].endswith("/b")][0]["location"])
        self.assertEqual(by["Ash"]["salary_text"], "₹30L – ₹45L")
        self.assertNotIn("https://jobs.ashbyhq.com/ash/2", [j["url"] for j in jobs])  # unlisted
        self.assertIn("https://acme.wd5.myworkdayjobs.com/External/job/Singapore/AI-Engineer_R1",
                      [j["url"] for j in jobs])
        self.assertIn("https://acme.wd5.myworkdayjobs.com/External/job/Singapore/AI-Engineer-II_R2",
                      [j["url"] for j in jobs])  # "30+ days" = unknown date, kept
        self.assertEqual(by["SM"]["url"], "https://jobs.smartrecruiters.com/smco/77")
        self.assertEqual(by["WK"]["location"], "Abu Dhabi, United Arab Emirates")
        self.assertEqual(by["TT"]["location"], "Dubai")
        self.assertEqual(by["PZ"]["url"], "https://pz.jobs.personio.de/job/55")
        self.assertEqual(by["PZ"]["description"], "RAG")
        self.assertEqual(by["BB"]["posted_at"], "unknown")

    def test_location_words(self):
        jobs, _, _ = self.run_scan([("Leco", "https://jobs.lever.co/leco")], ["Dubai", "UAE"])
        self.assertEqual({j["location"] for j in jobs}, {"Dubai", "Berlin / Remote"})

    def test_missing_url_and_failure(self):
        jobs, status, _ = self.run_scan([("NoUrl", ""), ("Bad", "https://jobs.lever.co/missing")], [])
        self.assertIn("no careers URL", status["NoUrl"])
        self.assertIn("failed", status["Bad"])

    def test_status_counts_and_order(self):
        rows = [("Acme", "https://job-boards.greenhouse.io/acme"), ("NoUrl", ""),
                ("Bad", "https://jobs.lever.co/missing"), ("Leco", "https://jobs.lever.co/leco")]
        jobs, _, counts = self.run_scan(rows, [])
        self.assertEqual(counts["companies_read"],
                         {"read": 2, "failed": 1, "skipped": 0, "no_url": 1, "not_read": 0})
        self.assertFalse(counts["budget_hit"])
        self.assertNotIn("unknown", counts)
        # parallel reading keeps the company order in the output
        self.assertEqual([j["company"] for j in jobs], ["Acme", "Acme", "Leco", "Leco"])


class MatchTests(unittest.TestCase):
    def test_word_aware(self):
        C = S.C
        self.assertTrue(C.title_matches("Senior AI Engineer", [], ["AI"]))
        self.assertFalse(C.title_matches("Maintenance Technician", [], ["AI"]))
        self.assertTrue(C.title_matches("LLM/GenAI Engineer", [], ["LLM"]))


if __name__ == "__main__":
    unittest.main()
