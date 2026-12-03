"""Tests for scripts/filenames.py — names of downloaded CV / cover letter files."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import filenames as F  # noqa: E402


class DownloadName(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(F.download_name("Priya Sharma", "ByteDance", "cv"), "Priya_Sharma_CV_ByteDance.pdf")
        self.assertEqual(F.download_name("Priya Sharma", "ByteDance", "cover"),
                         "Priya_Sharma_Cover_Letter_ByteDance.pdf")

    def test_company_suffixes_stripped(self):
        for raw in ("Grab Pte. Ltd.", "Grab Pte Ltd", "Grab Ltd", "Grab, Inc.", "Grab GmbH", "Grab LLC",
                    "Grab Limited", "Grab Pvt Ltd", "Grab Pvt. Ltd."):
            self.assertEqual(F.download_name("A B", raw), "A_B_CV_Grab.pdf", raw)

    def test_suffix_only_company_is_kept(self):
        self.assertIn("Limited", F.download_name("A B", "Limited"))

    def test_punctuation_collapsed(self):
        self.assertEqual(F.download_name("  Anne-Marie  O'Neil ", "AT&T / Labs!!"),
                         "Anne_Marie_O_Neil_CV_AT_T_Labs.pdf")

    def test_unicode_kept(self):
        self.assertEqual(F.download_name("Zoë Müller", "Société Générale"), "Zoë_Müller_CV_Société_Générale.pdf")
        self.assertEqual(F.download_name("李 雷", "字节跳动 有限公司"), "李_雷_CV_字节跳动_有限公司.pdf")

    def test_empty_inputs(self):
        self.assertEqual(F.download_name("", "", "cv"), "CV_CV.pdf")
        self.assertEqual(F.download_name(None, None, "cover"), "CV_Cover_Letter.pdf")
        self.assertEqual(F.download_name("!!!", "???"), "CV_CV.pdf")

    def test_length_cap(self):
        n = F.download_name("A" * 100, "B" * 100)
        self.assertLessEqual(len(n), 84)
        self.assertTrue(n.endswith(".pdf") and not n.endswith("_.pdf"))

    def test_role_only_when_given_and_company_known(self):
        self.assertEqual(F.download_name("Priya Sharma", "ByteDance", "cv", role="AI Engineer"),
                         "Priya_Sharma_CV_ByteDance_AI_Engineer.pdf")
        self.assertEqual(F.download_name("Priya Sharma", "", "cv", role="AI Engineer"), "Priya_Sharma_CV.pdf")

    def test_ext(self):
        self.assertEqual(F.download_name("A", "B", ext="html"), "A_CV_B.html")
        self.assertEqual(F.download_name("A", "B", ext=""), "A_CV_B")


class Disposition(unittest.TestCase):
    def test_ascii(self):
        self.assertEqual(F.content_disposition("A_CV_B.pdf"), 'attachment; filename="A_CV_B.pdf"')
        self.assertTrue(F.content_disposition("A_CV_B.pdf", False).startswith("inline;"))

    def test_non_ascii_has_both(self):
        d = F.content_disposition("Zoë_CV_Société.pdf")
        self.assertIn('filename="Zoe_CV_Societe.pdf"', d)
        self.assertIn("filename*=UTF-8''Zo%C3%AB_CV_Soci%C3%A9t%C3%A9.pdf", d)

    def test_all_non_latin_never_empty(self):
        d = F.content_disposition("李_雷.pdf")
        self.assertIn("filename*=UTF-8''", d)
        self.assertNotIn('filename=".pdf"', d)


class PersonName(unittest.TestCase):
    def test_order(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(F.person_name(None, d), "CV")
            os.makedirs(os.path.join(d, "config"))
            with open(os.path.join(d, "config", "profile.yml"), "w") as f:
                f.write('candidate:\n  name: "Profile Person"\n  email: x\n')
            self.assertEqual(F.person_name(None, d), "Profile Person")
            os.makedirs(os.path.join(d, "data"))
            with open(os.path.join(d, "data", "cv.json"), "w") as f:
                json.dump({"name": "Kit Person"}, f)
            self.assertEqual(F.person_name(None, d), "Kit Person")
            self.assertEqual(F.person_name({"name": "Direct"}, d), "Direct")


if __name__ == "__main__":
    unittest.main()


class UniqueNames(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def build(self, company, role, url, date="20260101"):
        tag = F.pick_tag(self.d, "A B", company, F.job_key(url, company, role), role, date=date)
        stem = F.download_name("A B", company, "cv", ext="", tag=tag)
        open(os.path.join(self.d, stem + ".pdf"), "w").close()
        F.register(self.d, stem, F.job_key(url, company, role))
        return stem

    def test_same_job_overwrites_different_job_does_not(self):
        a = self.build("Grab", "ML Engineer", "u1")
        self.assertEqual(a, "A_B_CV_Grab")
        self.assertEqual(self.build("Grab", "ML Engineer", "u1"), a)
        b = self.build("Grab", "Data Scientist", "u2")
        self.assertEqual(b, "A_B_CV_Grab_Data_Scientist")
        c = self.build("Grab", "Data Scientist", "u3")
        self.assertEqual(c, "A_B_CV_Grab_Data_Scientist_20260101")
        d = self.build("Grab", "Data Scientist", "u4")
        self.assertEqual(d, "A_B_CV_Grab_Data_Scientist_20260101_2")
        self.assertEqual(self.build("Grab", "Data Scientist", "u3"), c)

    def test_no_company_never_overwrites(self):
        a = self.build("", "", "")
        b = self.build("", "", "")
        self.assertNotEqual(a, b)
