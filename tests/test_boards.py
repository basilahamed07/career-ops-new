"""Offline tests for scripts/scan_boards.py."""
import datetime as dt
import email.utils
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import scan_boards as B  # noqa: E402

D1 = (dt.date.today() - dt.timedelta(days=1)).isoformat()
EP = int(dt.datetime.combine(dt.date.today() - dt.timedelta(days=1), dt.time()).timestamp())
# RSS dates must be relative to today too: a fixed date falls outside the 7-day window and the job is dropped as too old.
RFC1 = email.utils.format_datetime(dt.datetime.combine(dt.date.today() - dt.timedelta(days=1), dt.time(10),
                                                       tzinfo=dt.timezone.utc))
FIX = {
    "https://remoteok.com/api": json.dumps([{"legal": "x"}, {"position": "AI Engineer", "company": "Ro",
                                                           "url": "https://remoteok.com/1", "date": D1, "location": ""}]),
    "https://remotive.com/api/remote-jobs?search=AI%20Engineer": json.dumps({"jobs": [
        {"title": "LLM Engineer", "company_name": "Rm", "url": "https://remotive.com/1",
         "publication_date": D1, "candidate_required_location": "Europe"}]}),
    "https://www.arbeitnow.com/api/job-board-api?page=1": json.dumps({"data": [
        {"title": "AI Engineer", "company_name": "Ab", "location": "Berlin", "url": "https://arbeitnow.com/1",
         "created_at": EP, "remote": False, "job_types": ["full time"]},
        {"title": "Chef", "company_name": "Ab", "location": "Berlin", "url": "https://arbeitnow.com/2",
         "created_at": EP}]}),
    "https://www.arbeitnow.com/api/job-board-api?page=2": json.dumps({"data": []}),
    "https://weworkremotely.com/categories/remote-programming-jobs.rss":
        "<rss><channel><item><title>Wwr: AI Engineer</title><link>https://wwr/1</link>"
        f"<pubDate>{RFC1}</pubDate></item></channel></rss>",
}


def fake(url, data=None, headers=None, timeout=30):
    if url not in FIX:
        raise ValueError("no fixture")
    return FIX[url]


class BoardTests(unittest.TestCase):
    def setUp(self):
        B.FETCH = fake
        B.C.tracker_urls = lambda: set()

    def run_scan(self, sources, loc, remote=True):
        return B.scan(sources, 7, ["AI Engineer", "LLM Engineer"], [], loc, remote)

    def test_arbeitnow_filters_role_and_location(self):
        jobs, _, c = self.run_scan(["arbeitnow"], ["Berlin"])
        self.assertEqual([j["title"] for j in jobs], ["AI Engineer"])
        self.assertEqual(c["wrong_role"], 1)

    def test_remote_kept_for_any_country_and_dropped_with_flag(self):
        jobs, _, _ = self.run_scan(["remoteok"], ["Singapore"])
        self.assertEqual(len(jobs), 1)
        jobs, _, c = self.run_scan(["remoteok"], ["Singapore"], remote=False)
        self.assertEqual(len(jobs), 0)

    def test_rss_and_failure_isolated(self):
        jobs, status, _ = self.run_scan(["weworkremotely", "himalayas"], [])
        self.assertEqual(jobs[0]["company"], "Wwr")
        self.assertIn("failed", status["himalayas"])

    def test_rss_old_item_dropped_as_too_old(self):
        old = email.utils.format_datetime(dt.datetime(2020, 1, 6, 10, tzinfo=dt.timezone.utc))
        url = "https://weworkremotely.com/categories/remote-programming-jobs.rss"
        saved = FIX[url]
        FIX[url] = saved.replace(RFC1, old)
        try:
            jobs, _, c = self.run_scan(["weworkremotely"], [])
        finally:
            FIX[url] = saved
        self.assertEqual(jobs, [])
        self.assertEqual(c["too_old"], 1)

    def test_seven_boards(self):
        self.assertEqual(len(B.BOARDS), 7)


if __name__ == "__main__":
    unittest.main()
