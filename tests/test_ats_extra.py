"""Offline tests for the extra hiring-system readers (scripts/ats_extra.py). Sample responses only."""
import datetime as dt
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import scan_careers as S  # noqa: E402

D1 = (dt.date.today() - dt.timedelta(days=1)).isoformat()
EPOCH1 = int(dt.datetime.combine(dt.date.today() - dt.timedelta(days=1), dt.time()).timestamp())
LD = json.dumps({"@context": "https://schema.org", "@type": "JobPosting", "title": "GenAI Engineer",
                 "datePosted": D1, "url": "https://acme.example/jobs/9", "description": "<p>LLM agents</p>",
                 "jobLocation": {"address": {"addressLocality": "Berlin", "addressCountry": "DE"}},
                 "baseSalary": {"value": {"minValue": 70000, "maxValue": 90000, "unitText": "YEAR"}}})
FIX = {
    "https://acme.breezy.hr/json": json.dumps([
        {"name": "AI Engineer", "url": "https://acme.breezy.hr/p/1", "published_date": D1,
         "location": {"name": "Singapore", "is_remote": False}, "type": {"name": "Full time"}}]),
    "https://acme.pinpointhq.com/postings.json": json.dumps({"data": [
        {"title": "LLM Engineer", "url": "https://acme.pinpointhq.com/postings/1", "location": {"name": "London"}}]}),
    "https://api.rippling.com/platform/api/ats/v1/board/acme/jobs": json.dumps([
        {"name": "AI Engineer", "url": "https://ats.rippling.com/acme/jobs/1", "workLocation": {"label": "Dubai"}}]),
    "https://api.gem.com/job_board/v0/acme/job_posts/": json.dumps([
        {"title": "Agentic AI Engineer", "absolute_url": "https://jobs.gem.com/acme/1",
         "location": {"name": "Remote"}, "first_published_at": D1}]),
    "https://acme.eightfold.ai/api/apply/v2/jobs?domain=acme.com&start=0&num=10&query=AI%20Engineer": json.dumps(
        {"positions": [{"name": "AI Engineer", "location": "Bengaluru", "t_create": EPOCH1,
                        "canonicalPositionUrl": "https://acme.eightfold.ai/careers/job/1"}]}),
    "https://acme.freshteam.com/hire/widgets/jobs.json": json.dumps([
        {"title": "AI Engineer", "branch": "Chennai", "applicant_apply_link": "https://acme.freshteam.com/jobs/1"}]),
    "https://acme.applytojob.com/apply/jobs/":
        '<a href="https://acme.applytojob.com/apply/XyZ/AI-Engineer">AI Engineer</a>',
    "https://jobs.jobvite.com/acme/jobs": '<a href="/acme/job/o123">LLM Engineer</a>',
    "https://acme.example/careers": f'<script type="application/ld+json">{LD}</script>',
}


def fake(url, data=None, headers=None, timeout=30):
    url = url.replace("LLM%20Engineer", "AI%20Engineer")
    if url not in FIX:
        raise ValueError("no fixture: " + url)
    return FIX[url]


ORACLE_URL = ("https://eexa.fa.us2.oraclecloud.com/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
              "?onlyData=true&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber=CX_1,"
              "limit=25,offset=0,keyword=AI%20Engineer,sortBy=POSTING_DATES_DESC")
FIX[ORACLE_URL] = json.dumps({"items": [{"requisitionList": [
    {"Id": "555", "Title": "AI Engineer", "PrimaryLocation": "Singapore", "PostedDate": D1}]}]})


class ExtraTests(unittest.TestCase):
    def setUp(self):
        S.FETCH = fake
        S.C.tracker_urls = lambda: set()

    def scan(self, url, loc=None):
        comps = [{"company": "Acme", "country": "x", "careers_url": url}]
        return S.scan(comps, "x", 3, ["AI Engineer", "LLM Engineer"], ["agentic", "genai"], loc or [])

    def test_detect(self):
        cases = {
            "https://acme.breezy.hr": "breezy", "https://acme.pinpointhq.com/": "pinpoint",
            "https://ats.rippling.com/acme/jobs": "rippling", "https://jobs.gem.com/acme": "gem",
            "https://acme.eightfold.ai/careers": "eightfold", "https://acme.freshteam.com/jobs": "freshteam",
            "https://acme.applytojob.com/apply": "jazzhr", "https://jobs.jobvite.com/acme": "jobvite",
            "https://eexa.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1": "oracle",
            "https://careers.jobscore.com/careers/acme": "jobscore",
        }
        for url, ats in cases.items():
            self.assertEqual(S.detect(url)[0], ats, url)

    def test_total_supported(self):
        self.assertGreaterEqual(len([k for k in S.READERS if k != "jsonld"]), 20)

    def test_each_reader(self):
        for url, loc in [("https://acme.breezy.hr", "Singapore"), ("https://acme.pinpointhq.com/", "London"),
                         ("https://ats.rippling.com/acme/jobs", "Dubai"), ("https://jobs.gem.com/acme", "Remote"),
                         ("https://acme.eightfold.ai/careers", "Bengaluru"),
                         ("https://acme.freshteam.com/jobs", "Chennai"),
                         ("https://acme.applytojob.com/apply", ""), ("https://jobs.jobvite.com/acme", "")]:
            jobs, status, _ = self.scan(url)
            self.assertEqual(len(jobs), 1, (url, status))
            self.assertIn(loc, jobs[0]["location"] or loc)

    def test_oracle(self):
        jobs, _, _ = self.scan("https://eexa.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1")
        self.assertEqual(jobs[0]["title"], "AI Engineer")
        self.assertTrue(jobs[0]["url"].endswith("/job/555"))

    def test_unknown_site_uses_jsonld(self):
        jobs, status, _ = self.scan("https://acme.example/careers", ["Berlin"])
        self.assertEqual(jobs[0]["title"], "GenAI Engineer")
        self.assertIn("70000", jobs[0]["salary_text"])
        self.assertIn("jsonld", status["Acme"])

    def test_fetch_error_does_not_crash(self):
        jobs, status, _ = self.scan("https://nope.breezy.hr")
        self.assertEqual(jobs, [])
        self.assertIn("failed", status["Acme"])


if __name__ == "__main__":
    unittest.main()
