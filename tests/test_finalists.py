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

D = "2026-11-26"


class FinalistsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "data", "shortlist"))
        real = C.path
        self.p = mock.patch.object(C, "path", side_effect=lambda *a: os.path.join(self.tmp, *a)
                                   if a[:1] == ("data",) else real(*a))
        self.p.start()
        jobs = [{"url": f"https://x.example/{i}", "title": f"AI Engineer {i}", "prescore": 100 - i} for i in range(10)]
        self._write(f"{D}-sg.json", {"meta": {"country": "sg"}, "jobs": jobs})

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.tmp)

    def _write(self, name, data):
        with open(os.path.join(self.tmp, "data", "shortlist", name), "w") as f:
            json.dump(data, f)

    def _final(self):
        with open(os.path.join(self.tmp, "data", "shortlist", f"{D}-sg-final.json")) as f:
            return json.load(f)

    def test_without_quick_keeps_prescore_order(self):
        n, used = P.finalists("sg", D, 3)
        self.assertEqual((n, used), (3, False))
        self.assertEqual([j["url"][-1] for j in self._final()["jobs"]], ["0", "1", "2"])

    def test_quick_scores_reorder_and_drop_clear_no(self):
        self._write(f"{D}-sg-quick.json", {"jobs": [
            {"url": "https://x.example/9", "score": 4.8, "flags": [], "why": "great"},
            {"url": "https://x.example/0", "score": 1.0, "flags": ["senior"], "why": "10 yrs"},
            {"url": "https://x.example/5", "score": 3.5, "flags": [], "why": "ok"},
        ]})
        n, used = P.finalists("sg", D, 3)
        self.assertTrue(used)
        got = self._final()["jobs"]
        self.assertEqual([j["url"][-1] for j in got], ["9", "5", "1"])  # 0 dropped (score < 2.5), unscored after
        self.assertEqual(got[0]["quick_score"], 4.8)
        self.assertEqual(got[0]["quick_why"], "great")

    def test_bad_quick_file_falls_back(self):
        with open(os.path.join(self.tmp, "data", "shortlist", f"{D}-sg-quick.json"), "w") as f:
            f.write("not json")
        n, used = P.finalists("sg", D, 2)
        self.assertEqual((n, used), (2, False))


if __name__ == "__main__":
    unittest.main()
