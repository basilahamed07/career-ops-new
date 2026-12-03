"""Offline tests for the shared design system: every page has the viewport meta + shared variables, job cards have the actions."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build_site as S  # noqa: E402
import common as C  # noqa: E402
from ui_theme import THEME  # noqa: E402
from webapp import templates_html as TH  # noqa: E402

JOB = {"rank": 1, "bucket": "apply", "score": 4.6, "title": "ML Engineer", "company": "Acme", "location": "Singapore",
       "url": "https://a.com/1", "salary": "SGD 9k", "visa": "EP likely", "match": "Python, LLMs", "gaps": "No Go",
       "flags": ["relocation unclear"]}


def assert_shared(tc, h, name):
    tc.assertIn('name="viewport"', h, name)
    tc.assertIn("--bg:", h, name)
    tc.assertIn("prefers-color-scheme:dark", h, name)
    tc.assertIn("prefers-reduced-motion", h, name)
    tc.assertIn(":focus-visible", h, name)


class SitePagesTests(unittest.TestCase):
    def setUp(self):
        self.old = C.ROOT
        C.ROOT = tempfile.mkdtemp()
        os.makedirs(C.path("reports", "daily"))
        with open(C.path("reports", "daily", "2026-11-19-singapore.json"), "w") as f:
            json.dump({"date": "2026-11-19", "country": "Singapore", "found": 50, "shown": 1, "jobs": [JOB]}, f)

    def tearDown(self):
        C.ROOT = self.old

    def test_every_built_page_has_viewport_and_shared_css(self):
        out = tempfile.mkdtemp()
        sys.argv = ["build_site.py", "--out", out]
        S.main()
        pages = [p for p in os.listdir(out) if p.endswith(".html")]
        self.assertGreaterEqual(len(pages), 6)
        for p in pages:
            with open(os.path.join(out, p), encoding="utf-8") as f:
                assert_shared(self, f.read(), p)

    def test_nav_marks_current_page_for_assistive_tech(self):
        self.assertIn('aria-current="page" class=on>Tracker', S.page("t", "b", "tracker.html"))

    def test_job_card_has_apply_link_and_both_actions(self):
        h = S.job_card(JOB, "Singapore")
        self.assertIn('href="https://a.com/1" target="_blank" rel="noopener noreferrer">Apply on site', h)
        self.assertIn('data-status="applied"', h)
        self.assertIn('data-status="skipped"', h)
        self.assertIn("Applied ✓", h)
        self.assertIn("Not interested", h)
        for text in ("4.6", "ML Engineer", "Acme", "Singapore", "SGD 9k", "EP likely", "Python, LLMs", "No Go", "relocation unclear"):
            self.assertIn(text, h)

    def test_today_page_header_and_toast_region(self):
        h = S.build_today()
        self.assertIn("2026-11-19", h)
        self.assertIn("50 <span class=\"arrow\">→</span> 1", h)
        self.assertIn('id="alldone"', h)
        self.assertIn("aria-live", h)  # the toast container

    def test_tracker_empty_state(self):
        with mock.patch.object(S.T, "load", return_value=[]), mock.patch.object(S.T, "applied_since", return_value=0):
            self.assertIn("No jobs tracked yet", S.build_tracker())


class WebappPagesTests(unittest.TestCase):
    def test_webapp_pages_share_the_design_system(self):
        for name in ("LOGIN_PAGE", "PEOPLE_PAGE", "CV_PAGE", "SERVER_PAGE"):
            h = getattr(TH, name)
            assert_shared(self, h, name)
            self.assertIn(THEME.split("*,*::before")[0][:200], h, name)
            self.assertIn("noindex", h, name)

    def test_placeholders_survive(self):
        self.assertIn("{error}", TH.LOGIN_PAGE)
        self.assertIn("{items}", TH.PEOPLE_PAGE)
        self.assertIn("{url}", TH.CV_PAGE)
        self.assertIn("{buttons}", TH.SERVER_PAGE)


if __name__ == "__main__":
    unittest.main()
