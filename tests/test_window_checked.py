import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import common as C  # noqa: E402
import prescore as P  # noqa: E402

CFG = {"weekday_window_days": 1, "monday_window_days": 3}
TUE, MON = dt.date(2026, 11, 24), dt.date(2026, 11, 23)


class WindowTest(unittest.TestCase):
    def test_global_setting_wins(self):
        with mock.patch.object(C, "profile_value", return_value=7):
            self.assertEqual(C.window_days(CFG, TUE), 7)
            self.assertEqual(C.window_days(CFG, MON), 7)

    def test_blank_falls_back_to_country(self):
        with mock.patch.object(C, "profile_value", return_value=None):
            self.assertEqual(C.window_days(CFG, TUE), 1)
            self.assertEqual(C.window_days(CFG, MON), 3)

    def test_bad_value_falls_back(self):
        with mock.patch.object(C, "profile_value", return_value="seven"):
            self.assertEqual(C.window_days(CFG, TUE), 1)


class CheckedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.file = os.path.join(self.tmp, "evaluated.jsonl")
        self.p = mock.patch.object(P, "checked_path", return_value=self.file)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.tmp)

    def _shortlist(self, date, urls):
        d = os.path.join(self.tmp, "shortlist")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"{date}-sg.json"), "w") as f:
            json.dump({"jobs": [{"url": u, "title": "AI Engineer", "company": "X"} for u in urls]}, f)
        return d

    def test_mark_then_load_and_no_duplicates(self):
        d = self._shortlist("2026-11-26", ["https://a.example/1", "https://a.example/2"])
        real_path = C.path
        with mock.patch.object(C, "path", side_effect=lambda *p: os.path.join(d, *p[2:]) if p[:2] == ("data", "shortlist") else real_path(*p)):
            self.assertEqual(P.mark_checked("sg", "2026-11-26"), 2)
            self.assertEqual(P.mark_checked("sg", "2026-11-26"), 0)  # second time: nothing new
        got = P.load_checked(dt.date(2026, 11, 26))
        self.assertEqual(got, {P.norm_url("https://a.example/1"), P.norm_url("https://a.example/2")})

    def test_two_pass_marks_finalists_and_clear_no_only(self):
        d = self._shortlist("2026-11-26", ["https://a.example/1", "https://a.example/2", "https://a.example/3"])
        with open(os.path.join(d, "2026-11-26-sg-final.json"), "w") as f:
            json.dump({"jobs": [{"url": "https://a.example/1"}]}, f)
        with open(os.path.join(d, "2026-11-26-sg-quick.json"), "w") as f:
            json.dump({"jobs": [{"url": "https://a.example/1", "score": 4.5}, {"url": "https://a.example/2", "score": 1.0},
                                {"url": "https://a.example/3", "score": 3.0}]}, f)
        real_path = C.path
        with mock.patch.object(C, "path", side_effect=lambda *p: os.path.join(d, *p[2:]) if p[:2] == ("data", "shortlist") else real_path(*p)):
            self.assertEqual(P.mark_checked("sg", "2026-11-26"), 2)
        got = P.load_checked(dt.date(2026, 11, 26))
        self.assertEqual(got, {P.norm_url("https://a.example/1"), P.norm_url("https://a.example/2")})  # 3 stays open

    def test_old_entries_expire(self):
        with open(self.file, "w") as f:
            f.write(json.dumps({"url": "https://old.example/1", "date": "2026-10-01"}) + "\n")
            f.write(json.dumps({"url": "https://new.example/1", "date": "2026-11-20"}) + "\n")
        got = P.load_checked(dt.date(2026, 11, 26))
        self.assertEqual(got, {P.norm_url("https://new.example/1")})

    def test_gate_drops_checked(self):
        job = {"url": "https://a.example/1", "title": "AI Engineer", "location": "", "description": ""}
        ctx = {"checked": {P.norm_url("https://a.example/1")}, "roles": ["AI Engineer"], "keywords": []}
        self.assertEqual(P.gate(job, ctx), "checked")


if __name__ == "__main__":
    unittest.main()
