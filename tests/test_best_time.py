"""scripts/best_time.py: which weekdays and hours jobs are posted, and the schedule that follows."""
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import best_time as BT  # noqa: E402

TODAY = dt.date(2026, 12, 2)   # a Wednesday


def make_root(per_weekday, hours=(), tz_name="Asia/Singapore", timer="*-*-* 07:00 Asia/Kolkata"):
    """A fake kit: `per_weekday` jobs on every weekday (Mon=0) of the 5 weeks before TODAY, plus timestamped posts."""
    root = tempfile.mkdtemp()
    os.makedirs(os.path.join(root, "data", "runs"))
    os.makedirs(os.path.join(root, "config"))
    os.makedirs(os.path.join(root, "deploy"))
    with open(os.path.join(root, "config", "country-timezones.json"), "w") as f:
        json.dump({"singapore": tz_name}, f)
    with open(os.path.join(root, "deploy", "kit-daily.timer"), "w") as f:
        f.write("[Timer]\nOnCalendar=%s\n" % timer)
    jobs, n = [], 0
    for back in range(1, 36):
        d = TODAY - dt.timedelta(back)
        for _ in range(per_weekday[d.weekday()]):
            n += 1
            jobs.append({"url": "https://x/%d" % n, "posted_at": d.isoformat()})
    for k, h in enumerate(hours):
        jobs.append({"url": "https://t/%d" % k, "posted_at": "2026-11-25T%02d:15:00+08:00" % h})
    with open(os.path.join(root, "data", "runs", "2026-12-01-singapore.json"), "w") as f:
        json.dump({"meta": {"country": "singapore"}, "jobs": jobs}, f)
    return root


class BestTimeTests(unittest.TestCase):
    def root(self, *a, **k):
        r = make_root(*a, **k)
        self.addCleanup(shutil.rmtree, r, True)
        return r

    def test_quiet_weekend_is_skipped_but_busy_saturday_is_not(self):
        r = self.root([10, 10, 10, 10, 10, 2, 1])
        info = BT.analyze(r, "singapore", TODAY)[0]
        self.assertEqual(info["skip_days"], ["Sat", "Sun"])
        self.assertEqual(info["recommendation"]["days"], "Mon..Fri")
        busy = self.root([10, 10, 10, 10, 10, 9, 1])
        self.assertEqual(BT.analyze(busy, "singapore", TODAY)[0]["skip_days"], ["Sun"])

    def test_every_day_when_nothing_is_quiet(self):
        info = BT.analyze(self.root([9] * 7), "singapore", TODAY)[0]
        self.assertEqual(info["skip_days"], [])
        self.assertEqual(info["recommendation"]["days"], "*-*-*")

    def test_run_after_most_posts_are_out_in_the_schedule_time_zone(self):
        hours = [9] * 100 + [10] * 100 + [11] * 100 + [12] * 100   # 90% are out by 12:00 Singapore
        info = BT.analyze(self.root([10] * 7, hours), "singapore", TODAY)[0]
        self.assertEqual(info["hour"]["p90_hour"], 12)
        rec = info["recommendation"]
        self.assertEqual(rec["time"], "10:30")     # 13:00 Singapore = 10:30 India (the timer's time zone)
        self.assertEqual(rec["tz"], "Asia/Kolkata")

    def test_midnight_timestamps_are_dates_not_hours(self):
        root = self.root([10] * 7)
        path = os.path.join(root, "data", "runs", "2026-12-01-singapore.json")
        d = json.load(open(path))
        d["jobs"] += [{"url": "https://m/%d" % i, "posted_at": "2026-11-25T00:00:00.000Z"} for i in range(300)]
        json.dump(d, open(path, "w"))
        self.assertIsNone(BT.analyze(root, "singapore", TODAY)[0]["hour"])

    def test_too_little_data_changes_nothing(self):
        root = self.root([0] * 7)
        info = BT.analyze(root, "singapore", TODAY)[0]
        self.assertFalse(info["enough"])
        self.assertIsNone(info["recommendation"]["time"])

    def test_same_job_in_two_files_counts_once(self):
        root = self.root([2] * 7)
        src = os.path.join(root, "data", "runs", "2026-12-01-singapore.json")
        shutil.copy(src, os.path.join(root, "data", "runs", "2026-12-02-singapore.json"))
        self.assertEqual(sum(len(v) for v in BT.load_jobs(root).values()), len(json.load(open(src))["jobs"]))

    def test_apply_writes_timer_files_and_says_what_to_do_next(self):
        root = self.root([10, 10, 10, 10, 10, 1, 1], [9] * 100 + [12] * 100)
        shutil.copy(os.path.join(ROOT, "deploy", "kit-sort.timer"), os.path.join(root, "deploy", "kit-sort.timer"))
        shutil.copy(os.path.join(ROOT, "deploy", "kit-daily.timer"), os.path.join(root, "deploy", "kit-daily.timer"))
        ok, msg = BT.apply(root, "singapore")
        self.assertTrue(ok, msg)
        self.assertIn("sudo bash scripts/install_timers.sh", msg)
        self.assertIn("OnCalendar=Mon..Fri", open(os.path.join(root, "deploy", "kit-daily.timer")).read())
        self.assertIn("OnCalendar=*-*-*", open(os.path.join(root, "deploy", "kit-sort.timer")).read())

    def test_apply_refuses_without_enough_data(self):
        root = self.root([0] * 7)
        shutil.copy(os.path.join(ROOT, "deploy", "kit-daily.timer"), os.path.join(root, "deploy", "kit-daily.timer"))
        before = open(os.path.join(root, "deploy", "kit-daily.timer")).read()
        ok, msg = BT.apply(root, "singapore")
        self.assertFalse(ok)
        self.assertEqual(open(os.path.join(root, "deploy", "kit-daily.timer")).read(), before)

    def test_report_text_and_unknown_country_use_utc(self):
        root = self.root([10, 10, 10, 10, 10, 1, 1])
        text = BT.render(BT.analyze(root, "singapore", TODAY))
        self.assertIn("<- skip", text)
        self.assertIn("Applying time was not looked at", text)
        self.assertEqual(BT.tz_for("atlantis", root)[1], "UTC")


if __name__ == "__main__":
    unittest.main()
