"""Tests for scripts/make_pdf.py — country rules and the facts check (no PDF rendering)."""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import make_pdf as M  # noqa: E402

with open(os.path.join(ROOT, "templates", "cv", "cv.example.json"), encoding="utf-8") as f:
    MASTER = json.load(f)


class CountryRules(unittest.TestCase):
    def html(self, country, cv=None):
        return M.cv_html(cv or MASTER, M.load_style(country))

    def test_usa_hides_personal_details(self):
        h = self.html("usa")
        self.assertNotIn("01.01.1998", h)
        self.assertNotIn("Nationality", h)
        self.assertIn("size: letter", h)
        self.assertIn("Mar 2023 – Present", h)

    def test_germany_shows_details_and_signoff(self):
        h = self.html("germany")
        self.assertIn("01.01.1998", h)
        self.assertIn("Curriculum Vitae", h)
        self.assertIn('class="grid"', h)
        self.assertIn("03/2023 – present", h)
        self.assertIn("sigline", h)

    def test_germany_in_german(self):
        cv = copy.deepcopy(MASTER)
        cv["language"] = "de"
        h = self.html("germany", cv)
        self.assertIn("Lebenslauf", h)
        self.assertIn("Berufserfahrung", h)
        self.assertIn("03/2023 – heute", h)

    def test_uk_no_dob_no_photo(self):
        cv = copy.deepcopy(MASTER)
        cv["personal"]["photo"] = "templates/cv/cv.example.json"  # any existing file
        h = self.html("uk", cv)
        self.assertNotIn("01.01.1998", h)
        self.assertNotIn("<img", h)
        self.assertIn("Requires work visa sponsorship", h)

    def test_singapore_shows_pass_and_notice(self):
        h = self.html("singapore")
        self.assertIn("Requires work visa sponsorship", h)
        self.assertIn("60 days", h)
        self.assertNotIn("01.01.1998", h)

    def test_escaping(self):
        cv = copy.deepcopy(MASTER)
        cv["summary"] = "<script>alert(1)</script> **bold**"
        h = self.html("india", cv)
        self.assertNotIn("<script>", h)
        self.assertIn("<strong>bold</strong>", h)

    def test_cover_styles(self):
        cover = {"role": "AI Engineer", "to": {"company": "X GmbH"}, "paragraphs": ["Hello."]}
        de = M.cover_html(cover, MASTER, M.load_style("germany"))
        self.assertIn("Application as AI Engineer", de)
        self.assertIn("Dear Sir or Madam,", de)
        cover_de = dict(cover, language="de")
        self.assertIn("Mit freundlichen Grüßen", M.cover_html(cover_de, MASTER, M.load_style("germany")))
        uk_named = dict(cover, to={"name": "Ms Patel", "company": "Y Ltd"})
        self.assertIn("Yours sincerely,", M.cover_html(uk_named, MASTER, M.load_style("uk")))
        self.assertIn("Sincerely,", M.cover_html(cover, MASTER, M.load_style("usa")))


class FactsCheck(unittest.TestCase):
    def test_clean_tailoring_passes(self):
        cv = copy.deepcopy(MASTER)
        cv["experience"][0].setdefault("bullets", []).reverse()
        cv["summary"] = "AI engineer focused on RAG and LLM agents; RAG assistant used by 400 employees."
        self.assertEqual(M.check_facts(cv, MASTER), [])

    def test_catches_invented_facts(self):
        cv = copy.deepcopy(MASTER)
        cv["experience"][0]["title"] = "Lead AI Engineer"
        cv["experience"][0].setdefault("bullets", []).append("Cut cloud costs by 45%.")
        cv["skills"][0]["items"].append("Kubernetes")
        warns = " | ".join(M.check_facts(cv, MASTER))
        self.assertIn("experience entry differs", warns)
        self.assertIn("'45%'", warns)
        self.assertIn("'Kubernetes'", warns)


class GroupsAndAbout(unittest.TestCase):
    def cv(self):
        cv = copy.deepcopy(MASTER)
        e = cv["experience"][0]
        e["about"] = "Consultancy delivering AI platforms."
        e["groups"] = [{"name": "Atlas Platform", "start": "2024-01", "end": "present",
                        "bullets": ["Built a **thing** for 400 users."]}]
        return cv

    def test_about_and_groups_render(self):
        for country in ("usa", "germany"):
            h = M.cv_html(self.cv(), M.load_style(country))
            self.assertIn("<em>Consultancy delivering AI platforms.</em>", h)
            self.assertIn("Atlas Platform", h)
            self.assertIn("<li>Built a <strong>thing</strong> for 400 users.</li>", h)
            self.assertIn("Jan 2024" if country == "usa" else "01/2024", h)

    def test_old_cv_without_new_fields_still_renders(self):
        cv = copy.deepcopy(MASTER)
        for e in cv["experience"]:
            e.pop("about", None)
            e["bullets"] = e.get("bullets") or ["Built a 1."]
            e.pop("groups", None)
        h = M.cv_html(cv, M.load_style("uk"))
        self.assertNotIn('class="about"', h)
        self.assertNotIn('class="group"', h)
        self.assertIn("<li>Built a 1.</li>", h)

    def test_facts_scan_covers_about_and_group_bullets(self):
        cv = self.cv()
        cv["experience"][0]["about"] = "Serving 9,999 clients."
        cv["experience"][0]["groups"][0]["bullets"].append("Cut costs by 77%.")
        warns = " | ".join(M.check_facts(cv, MASTER))
        self.assertIn("'9,999", warns)
        self.assertIn("'77%'", warns)


class StrictMode(unittest.TestCase):
    def run_cli(self, bullets, *extra):
        cv = copy.deepcopy(MASTER)
        cv["experience"][0]["bullets"] = bullets
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "cv.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(cv, f)
            return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_pdf.py"), "--cv", p,
                                   "--country", "uk", "--master", os.path.join(d, "none.json"), "--out", d, *extra],
                                  capture_output=True, text=True, cwd=ROOT)

    def test_strict_exits_2_on_colon_prefixed_bullet(self):
        r = self.run_cli(["Healthcare Platform: Built a chatbot for 5 users."], "--strict")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("Quality:", r.stdout)
        self.assertIn("Start with an action verb", r.stdout)

    def test_non_strict_prints_block_and_exits_0(self):
        r = self.run_cli(["Healthcare Platform: Built a chatbot for 5 users."])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Quality:", r.stdout)

    def test_target_years_from_dates(self):
        self.assertEqual(M.years_from_experience([{"start": "2024-01", "end": "2025-01"}]), 1.0)
        self.assertEqual(M.years_from_experience([]), 0.0)


if __name__ == "__main__":
    unittest.main()
