import pathlib
import shutil
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import setup as S  # noqa: E402


class TestSchedule(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        for n in ("kit-daily.timer", "kit-sort.timer"):
            shutil.copy(ROOT / "deploy" / n, self.tmp / n)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_set_time_writes_both_timers(self):
        d, s = S.set_time("05:30", "Europe/Berlin", deploy=self.tmp)
        self.assertEqual(d, "*-*-* 05:30 Europe/Berlin")
        self.assertEqual(s, "*-*-* 00:30 Europe/Berlin")   # sort 5 h earlier

    def test_set_time_wraps_midnight_and_weekdays(self):
        d, s = S.set_time("03:00", "Asia/Tokyo", deploy=self.tmp, days="Mon..Fri")
        self.assertEqual(d, "Mon..Fri 03:00 Asia/Tokyo")
        self.assertEqual(s, "*-*-* 22:00 Asia/Tokyo")      # the sort stays nightly

    def test_set_time_keeps_rest_of_file(self):
        before = (self.tmp / "kit-daily.timer").read_text()
        S.set_time("06:00", "Asia/Singapore", deploy=self.tmp)
        after = (self.tmp / "kit-daily.timer").read_text()
        self.assertEqual(before.count("\n"), after.count("\n"))
        self.assertIn("Persistent=true", after)

    def test_bad_time_rejected(self):
        for bad in ("25:00", "7", "07:60", "seven"):
            with self.assertRaises(ValueError):
                S.set_time(bad, "Asia/Kolkata", deploy=self.tmp)

    def test_bad_timezone_rejected(self):
        with self.assertRaises(ValueError):
            S.set_time("07:00", "NotAZone/Nowhere", deploy=self.tmp)

    def test_comment_follows_time(self):
        S.set_time("06:00", "Asia/Singapore", deploy=self.tmp)
        body = (self.tmp / "kit-daily.timer").read_text()
        self.assertIn("# 06:00 Asia/Singapore, every day", body)
        self.assertNotIn("India time", body)

    def test_suggest_ready_by_eight(self):
        s = S.suggest("Europe/London")
        self.assertEqual((s["daily"], s["sort"], s["tz"]), ("05:00", "00:00", "Europe/London"))


class TestSources(unittest.TestCase):
    def test_mode_is_full_or_free(self):
        self.assertIn(S.sources_mode(), ("full", "free"))

    def test_checks_return_rows(self):
        rows = S.checks()
        self.assertTrue(rows)
        for status, text in rows:
            self.assertIn(status, ("ok", "fail", "warn"))
            self.assertIsInstance(text, str)

    def test_init_copies_examples_without_overwriting(self):
        d = pathlib.Path(tempfile.mkdtemp())
        try:
            (d / "config").mkdir()
            (d / "config/profile.example.yml").write_text("x: 1\n")
            out = S.init(d)
            self.assertEqual((d / "config/profile.yml").read_text(), "x: 1\n")
            self.assertTrue(any("resume" in o for o in out))
            (d / "config/profile.yml").write_text("mine\n")
            S.init(d)
            self.assertEqual((d / "config/profile.yml").read_text(), "mine\n")
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
