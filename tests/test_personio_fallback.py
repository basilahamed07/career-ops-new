import io
import os
import sys
import unittest
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import scan_careers as S  # noqa: E402

PAGE = """<html><body>
<a class="page_jobBox__x job-box" href="/job/2846492?language=de"><h3 class="t">Sales &amp; Ops (m/w/d)</h3>
<span class="page_jobMetaText__k">Unna, München</span></a>
<a href="/job/111">Not a job box</a>
<a class="job-box" href="/job/2846492"><h3>Duplicate</h3></a>
<a class="job-box" href="/job/999"><h3>Engineer</h3></a>
</body></html>"""


class PersonioFallbackTest(unittest.TestCase):
    def setUp(self):
        self.old = S.FETCH

    def tearDown(self):
        S.FETCH = self.old

    def test_xml_404_falls_back_to_page(self):
        def fake(url, data=None, headers=None, timeout=30):
            if url.endswith("/xml"):
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(b""))
            self.assertEqual(url, "https://acme.jobs.personio.de/")
            return PAGE
        S.FETCH = fake
        jobs = list(S.read_personio({"host": "acme.jobs.personio.de"}, "Acme", []))
        self.assertEqual([j["url"] for j in jobs], ["https://acme.jobs.personio.de/job/2846492",
                                                    "https://acme.jobs.personio.de/job/999"])
        self.assertEqual(jobs[0]["title"], "Sales & Ops (m/w/d)")
        self.assertEqual(jobs[0]["location"], "Unna, München")
        self.assertEqual(jobs[1]["location"], "")

    def test_other_errors_still_raise(self):
        def fake(url, data=None, headers=None, timeout=30):
            raise urllib.error.HTTPError(url, 500, "Server Error", {}, io.BytesIO(b""))
        S.FETCH = fake
        with self.assertRaises(urllib.error.HTTPError):
            list(S.read_personio({"host": "acme.jobs.personio.de"}, "Acme", []))


if __name__ == "__main__":
    unittest.main()
