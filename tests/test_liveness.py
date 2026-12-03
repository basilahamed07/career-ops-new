"""Offline tests for scripts/check_liveness.py."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import check_liveness as L  # noqa: E402

JOB_PAGE = "<h1>AI Engineer</h1>" + "<p>About the role. Responsibilities: build agents. Requirements: Python.</p>" * 20 + "<a>Apply</a>"
LEVER_ID = "0b6c2a1e-1111-2222-3333-444455556666"
ASH_ID = "9f8e7d6c-1111-2222-3333-444455556666"

PAGES = {
    "https://example.com/jobs/1": (200, "https://example.com/jobs/1", JOB_PAGE),
    "https://example.com/jobs/2": (404, "https://example.com/jobs/2", ""),
    "https://example.com/jobs/3": (200, "https://example.com/jobs/3", "<p>Sorry, this job is no longer available.</p>" * 30),
    "https://example.com/jobs/4": (200, "https://example.com/careers", "<p>Search all jobs</p>" * 50),
    "https://example.com/jobs/5": (200, "https://example.com/jobs/5", "<div id=root></div>"),
    "https://example.com/jobs/6": (403, "https://example.com/jobs/6", ""),
    "https://boards-api.greenhouse.io/v1/boards/acme/jobs/123": (404, "", ""),
    f"https://api.lever.co/v0/postings/leco/{LEVER_ID}": (200, "", "{}"),
    "https://api.ashbyhq.com/posting-api/job-board/ash": (200, "", json.dumps({"jobs": [{"id": "other"}]})),
}


class LivenessTests(unittest.TestCase):
    def setUp(self):
        L.get = lambda url: PAGES[url]

    def v(self, url):
        return L.classify(url)["verdict"]

    def test_page_verdicts(self):
        self.assertEqual(self.v("https://example.com/jobs/1"), "active")
        self.assertEqual(self.v("https://example.com/jobs/2"), "closed")
        self.assertEqual(self.v("https://example.com/jobs/3"), "closed")
        self.assertEqual(self.v("https://example.com/jobs/4"), "redirected")
        self.assertEqual(self.v("https://example.com/jobs/5"), "unknown")
        self.assertEqual(self.v("https://example.com/jobs/6"), "unknown")

    def test_api_verdicts(self):
        self.assertEqual(self.v("https://job-boards.greenhouse.io/acme/jobs/123"), "closed")
        self.assertEqual(self.v(f"https://jobs.lever.co/leco/{LEVER_ID}"), "active")
        self.assertEqual(self.v(f"https://jobs.ashbyhq.com/ash/{ASH_ID}"), "closed")


if __name__ == "__main__":
    unittest.main()
