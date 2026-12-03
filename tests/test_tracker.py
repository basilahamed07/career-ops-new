"""Offline tests for scripts/tracker.py (dedupe, history, dashboard, ics)."""
import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import tracker as T  # noqa: E402

TODAY = dt.date.today()


def row(**k):
    r = {c: "" for c in T.COLS}
    r.update(date=TODAY.isoformat(), updated=TODAY.isoformat(), status="new", company="Acme", title="AI Engineer",
            url="https://jobs.lever.co/acme/1")
    r.update(k)
    return r


class TrackerTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        T.FILE, T.HIST = os.path.join(d, "tracker.md"), os.path.join(d, "hist.jsonl")

    def test_norm_url_strips_tracking(self):
        a = T.norm_url("https://www.Acme.com/jobs/1/?utm_source=x&gh_src=y#apply")
        self.assertEqual(a, T.norm_url("https://acme.com/jobs/1"))
        self.assertNotEqual(T.norm_url("https://acme.com/jobs/1?id=5"), T.norm_url("https://acme.com/jobs/1?id=6"))

    def test_duplicates_by_url_and_by_title(self):
        rows = [row()]
        self.assertTrue(T.duplicates(rows, row(url="https://jobs.lever.co/acme/1?utm_medium=z")))
        self.assertTrue(T.duplicates(rows, row(url="https://other.com/9", title="ai  engineer")))
        self.assertFalse(T.duplicates(rows, row(url="https://other.com/9", title="Data Analyst")))

    def test_save_load_roundtrip_with_new_columns(self):
        T.save([row(visa="POSITIVE", legit="OK", follow_up="2026-12-01")])
        r = T.load()[0]
        self.assertEqual((r["visa"], r["legit"], r["follow_up"]), ("POSITIVE", "OK", "2026-12-01"))

    def test_old_tracker_file_still_loads(self):
        with open(T.FILE, "w") as f:
            f.write("| date | country | score | company | title | url | status | updated | notes |\n"
                    "|---|---|---|---|---|---|---|---|---|\n| 2026-11-01 | uae | 4 | Old | AI | https://x.com/1 | applied | 2026-11-01 | n |\n")
        r = T.load()[0]
        self.assertEqual((r["company"], r["visa"]), ("Old", ""))

    def test_follow_up_default_and_explicit(self):
        d = (TODAY - dt.timedelta(days=3)).isoformat()
        self.assertEqual(T.default_follow_up(row(status="applied", updated=d)),
                         (TODAY + dt.timedelta(days=4)).isoformat())
        self.assertEqual(T.default_follow_up(row(follow_up="2027-01-05")), "2027-01-05")
        self.assertEqual(T.default_follow_up(row(status="rejected")), "")

    def test_history_log(self):
        T.log("https://x.com/1", "status", "new → applied")
        self.assertIn("new → applied", open(T.HIST).read())

    def test_dashboard_escapes_html_and_shows_funnel(self):
        h = T.dashboard([row(company="<script>alert(1)</script>", status="applied", visa="BLOCKED")])
        self.assertNotIn("<script>alert(1)</script>", h)
        self.assertIn("&lt;script&gt;", h)
        self.assertIn("Funnel", h)
        self.assertIn("v-BLOCKED", h)

    def test_dashboard_empty(self):
        self.assertIn("Nothing due today", T.dashboard([]))

    def test_ics(self):
        out = T.ics([row(status="applied", company="A;B, Inc", follow_up="2026-12-01"), row(status="rejected", url="u2")])
        self.assertEqual(out.count("BEGIN:VEVENT"), 1)
        self.assertIn("DTSTART;VALUE=DATE:20261201", out)
        self.assertIn("A\;B\\, Inc", out)


if __name__ == "__main__":
    unittest.main()
