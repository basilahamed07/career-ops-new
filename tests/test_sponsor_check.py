"""Offline tests for scripts/sponsor_check.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import sponsor_check as S  # noqa: E402

UK_CSV = """Organisation Name,Town/City,County,Type & Rating,Route
Wayve Technologies Ltd,London,,Worker (A rating),Skilled Worker
Wayve Technologies Ltd,London,,Worker (A rating),Global Business Mobility: Senior or Specialist Worker
Monzo Bank Limited,London,,Worker (A rating),Skilled Worker
Acme Cleaning Ltd,Leeds,,Temporary Worker (A rating),Seasonal Worker
Revolut Ltd,London,,Worker (A rating),Skilled Worker
Revolut Business Ltd,London,,Worker (A rating),Skilled Worker
"""

US_CSV = """﻿Fiscal Year,Employer (Petitioner) Name,Tax ID,Industry (NAICS) Code,Petitioner City,Petitioner State,Petitioner Zip Code,New Employment Approval,New Employment Denial,Continuation Approval,Continuation Denial
2025,STRIPE INC,1234,5112,SOUTH SAN FRANCISCO,CA,94080,120,3,"1,040",5
2025,ACME ROBOTICS LLC,9,3,AUSTIN,TX,1,0,1,0,0
"""


class UKTests(unittest.TestCase):
    def setUp(self):
        self.orgs = S.parse_uk(UK_CSV)

    def test_fold_routes(self):
        wayve = [o for o in self.orgs if o["name"].startswith("Wayve")][0]
        self.assertEqual(len(wayve["routes"]), 2)

    def test_brand_name_matches_legal_name(self):
        r = S.verdict_uk("Wayve", self.orgs)
        self.assertEqual(r["verdict"], "likely licensed")
        self.assertIn("Skilled Worker ✅", r["entities"][0])

    def test_exact(self):
        self.assertEqual(S.verdict_uk("Monzo Bank", self.orgs)["verdict"], "licensed")

    def test_ambiguous(self):
        r = S.verdict_uk("Revolut", self.orgs)
        self.assertEqual(r["verdict"], "licensed")  # "Revolut Ltd" normalises to "revolut" exactly
        r2 = S.verdict_uk("Revolut Business", self.orgs)
        self.assertEqual(r2["verdict"], "licensed")

    def test_wrong_route_flagged(self):
        r = S.verdict_uk("Acme Cleaning", self.orgs)
        self.assertIn("no Skilled Worker route", r["entities"][0])

    def test_not_found_is_unconfirmed(self):
        r = S.verdict_uk("Totally Unknown Startup", self.orgs)
        self.assertEqual(r["verdict"], "not-found")
        self.assertIn("UNCONFIRMED", r["text"])

    def test_uk_download_via_api(self):
        calls = []

        def fake(url, **k):
            calls.append(url)
            if url == S.UK_API:
                return '{"details": {"attachments": [{"url": "https://assets.example/x/notes.pdf"}, {"url": "https://assets.example/x/reg.csv"}]}}'
            return UK_CSV
        S.FETCH = fake
        S.CACHE = os.path.join(os.path.dirname(__file__), "_tmp_cache")
        try:
            text, src = S.uk_register_csv(max_age_days=0)
            self.assertEqual(src, "https://assets.example/x/reg.csv")
            self.assertIn("Wayve", text)
        finally:
            import shutil
            shutil.rmtree(S.CACHE, ignore_errors=True)


class USTests(unittest.TestCase):
    def test_h1b(self):
        orgs = S.parse_us(US_CSV)
        r = S.verdict_us("Stripe", orgs)
        self.assertEqual(r["verdict"], "H-1B filer")
        self.assertIn("1160 approvals", r["entities"][0])
        self.assertEqual(S.verdict_us("Nobody Corp", orgs)["verdict"], "not-found")


if __name__ == "__main__":
    unittest.main()
