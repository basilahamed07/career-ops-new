"""Offline tests for scripts/build_site.py."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import build_site as S  # noqa: E402
import common as C  # noqa: E402


class MarkdownTests(unittest.TestCase):
    def test_escapes_html_and_scripts(self):
        h = S.md_to_html("# Hi <script>alert(1)</script>\n\n<img src=x onerror=alert(1)>")
        self.assertNotIn("<script>", h)
        self.assertNotIn("<img", h)

    def test_links_only_http(self):
        h = S.md_to_html("[ok](https://a.com/x?y=1&z=2) [bad](javascript:alert(1))")
        self.assertIn('href="https://a.com/x?y=1&amp;z=2"', h)
        self.assertNotIn('href="javascript', h)

    def test_bare_url_and_bold_and_list(self):
        h = S.md_to_html("**Apply** https://x.com/jobs/1\n\n- one\n- two\n\n1. a\n2. b")
        self.assertIn("<strong>Apply</strong>", h)
        self.assertIn('href="https://x.com/jobs/1"', h)
        self.assertEqual(h.count("<li>"), 4)

    def test_table(self):
        h = S.md_to_html("| a | b |\n|---|---|\n| 1 | <b>2</b> |")
        self.assertIn("<th>a</th>", h)
        self.assertIn("&lt;b&gt;2", h)

    def test_code_fence(self):
        self.assertIn("&lt;x&gt;", S.md_to_html("```\n<x>\n```"))


class BuildTests(unittest.TestCase):
    def test_build_all_pages_in_empty_kit(self):
        out = tempfile.mkdtemp()
        sys.argv = ["build_site.py", "--out", out]
        S.main()
        for p in ("index.html", "today.html", "all.html", "week.html", "tracker.html", "history.html", "status.html"):
            txt = open(os.path.join(out, p), encoding="utf-8").read()
            self.assertIn("noindex", txt, p)

    def test_page_nav_marks_current(self):
        self.assertIn('class=on>Dashboard', S.page("t", "b", "index.html"))
        self.assertIn('class=on>Today', S.page("t", "b", "today.html"))


class CardTests(unittest.TestCase):
    def test_job_card_escapes_and_links(self):
        h = S.job_card({"title": "<script>x</script>", "url": "https://a.com/j?x=1&y=2", "company": "A&B"})
        self.assertNotIn("<script>", h)
        self.assertIn('href="https://a.com/j?x=1&amp;y=2"', h)
        self.assertIn('href="/cv?url=https%3A%2F%2Fa.com%2Fj%3Fx%3D1%26y%3D2"', h)

    def test_job_card_rejects_js_url(self):
        h = S.job_card({"title": "T", "url": "javascript:alert(1)"})
        self.assertNotIn('href="javascript', h)
        self.assertNotIn("Apply", h)
        self.assertNotIn("Make my CV", h)

    def test_bucket_class(self):
        a = S.job_card({"title": "T", "bucket": "apply", "score": 4.5, "url": "https://a.com"})
        self.assertIn("card job apply", a)
        self.assertIn("4.5", a)
        self.assertIn("card job maybe", S.job_card({"title": "T", "bucket": "maybe", "score": 3}))

    def test_cv_link(self):
        self.assertEqual(S.cv_link("https://a.com/x?y=1"), "/cv?url=https%3A%2F%2Fa.com%2Fx%3Fy%3D1")

    def test_page_has_logout_and_viewport(self):
        h = S.page("t", "b", "index.html")
        self.assertIn("/logout", h)
        self.assertIn('name="viewport"', h)
        self.assertIn("prefers-color-scheme:dark", h)


class TodayTests(unittest.TestCase):
    def setUp(self):
        self.old = C.ROOT
        C.ROOT = tempfile.mkdtemp()
        os.makedirs(C.path("reports", "daily"))

    def tearDown(self):
        C.ROOT = self.old

    def _w(self, name, text):
        with open(C.path("reports", "daily", name), "w", encoding="utf-8") as f:
            f.write(text)

    def test_today_uses_json_then_falls_back(self):
        self._w("2026-11-19-singapore.md", "# MD REPORT\n\n- fallback item")
        self._w("2026-11-19-singapore.json", json.dumps({
            "date": "2026-11-19", "country": "Singapore", "found": 120, "shown": 2, "cost_usd": 0.42,
            "jobs": [{"rank": 1, "bucket": "apply", "score": 4.6, "title": "ML Engineer", "company": "Acme",
                      "location": "Singapore", "url": "https://a.com/1", "flags": ["<b>x</b>"]},
                     {"rank": 2, "bucket": "maybe", "score": 3.8, "title": "Data Sci", "company": "B", "url": "https://b.com/2"}],
            "suspicious": [{"company": "Shady", "reason": "no site"}], "problems": ["board down"]}))
        h = S.build_today()
        self.assertIn("card job apply", h)
        self.assertIn("card job maybe", h)
        self.assertIn("Shady", h)
        self.assertNotIn("<b>x</b>", h)
        self.assertNotIn("MD REPORT", h)
        self._w("2026-11-19-singapore.json", "{not json")
        self.assertIsNone(S.latest_report_json())
        h = S.build_today()
        self.assertIn("MD REPORT", h)
        self.assertNotIn("card job", h)

    def test_json_name_must_match_pattern(self):
        self._w("notes.json", "{}")
        self.assertIsNone(S.latest_report_json())

    def test_header_shows_last_run(self):
        os.makedirs(C.path("data"))
        with open(C.path("data", "last-run.jsonl"), "w") as f:
            f.write('{"step":"a","rc":0,"at":"2026-11-19T07:30:56Z"}\n')
        self.assertIn("2026-11-19 07:30 UTC", S.page("t", "b", "index.html"))


if __name__ == "__main__":
    unittest.main()
