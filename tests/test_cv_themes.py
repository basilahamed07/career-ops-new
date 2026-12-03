"""CV design themes in scripts/make_pdf.py: theme files, country rules win, leadership order, CLI/profile choice."""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import make_pdf as M  # noqa: E402

with open(os.path.join(ROOT, "templates", "cv", "cv.example.json"), encoding="utf-8") as f:
    EXAMPLE = json.load(f)

STYLED = [t for t in M.THEMES if t != "default"]


def theme_file(name):
    return os.path.join(ROOT, "templates", "cv", "themes", f"{name}.css")


class ThemeFiles(unittest.TestCase):
    def test_choices(self):
        self.assertEqual(M.THEMES, ("default", "modern", "compact", "executive", "leadership", "jake"))

    def test_every_theme_has_a_css_file(self):
        for t in STYLED:
            with self.subTest(theme=t):
                self.assertTrue(os.path.exists(theme_file(t)), t)
                self.assertTrue(M.theme_css(t).strip())

    def test_css_is_ats_safe_and_leaves_country_rules_alone(self):
        for t in STYLED:
            with self.subTest(theme=t):
                with open(theme_file(t), encoding="utf-8") as fh:
                    css = fh.read()
                low = css.lower()
                self.assertNotRegex(low, r"(?<![\w-])size\s*:", "paper size belongs to the country style")
                for bad in ("column-count", "columns:", "position: absolute", "position:absolute",
                            "@import", "@font-face", "url(", "content: attr"):
                    self.assertNotIn(bad, low)
                self.assertIn("font-variant-ligatures: none", low)   # ligatures break keyword search
                # wide tracking makes PDF text come out as "A I  E N G I N E E R"
                for v in re.findall(r"letter-spacing:\s*(-?[\d.]+)em", low):
                    self.assertLessEqual(float(v), 0.05, f"letter-spacing {v}em too wide in {t}.css")
                # every rule is scoped to the theme (or is an @page margin)
                for sel in re.findall(r"(?:^|})([^{}]*){", re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
                    if sel.strip().startswith("@page"):
                        continue
                    for part in sel.split(","):
                        self.assertIn(f"theme-{t}", part, f"unscoped selector in {t}.css: {part.strip()}")


class Rendering(unittest.TestCase):
    def html(self, country, theme, cv=None):
        return M.cv_html(cv or EXAMPLE, M.load_style(country), theme)

    def test_default_is_unchanged(self):
        style = M.load_style("uk")
        self.assertEqual(M.cv_html(EXAMPLE, style), M.cv_html(EXAMPLE, style, "default"))
        self.assertNotIn("theme-", M.cv_html(EXAMPLE, style))

    def test_unknown_theme_renders_default(self):
        style = M.load_style("uk")
        self.assertEqual(M.cv_html(EXAMPLE, style, "nope"), M.cv_html(EXAMPLE, style))

    def test_each_theme_keeps_all_content(self):
        for t in STYLED:
            with self.subTest(theme=t):
                h = self.html("uk", t)
                self.assertIn(f'class="theme-{t}"', h)
                for must in ("Arjun Example", "arjun.example@example.com", "Professional Summary", "Skills",
                             "Work Experience", "Projects", "Education", "Certifications",
                             "Policy assistant", "<strong>RAG assistant</strong>", "Mar 2023 – Present"):
                    self.assertIn(must, h)

    def test_country_lock_comes_after_theme(self):
        for country, size in (("usa", "letter"), ("germany", "A4")):
            for t in STYLED:
                with self.subTest(country=country, theme=t):
                    h = self.html(country, t)
                    self.assertGreater(h.index("country rules win"), h.index(f"theme: {t}"))
                    self.assertEqual(re.findall(r"size:\s*(\w+)", h)[-1], size)

    def test_germany_rules_win(self):
        for t in STYLED:
            with self.subTest(theme=t):
                h = self.html("germany", t)
                self.assertIn("layout-tabular", h)
                self.assertIn('class="grid"', h)
                self.assertIn("03/2023 – present", h)
                self.assertIn("01.01.1998", h)
                self.assertIn("Curriculum Vitae", h)
                self.assertIn("sigline", h)
                self.assertIn(".grid { display: grid !important", h)

    def test_german_section_titles_stay(self):
        cv = copy.deepcopy(EXAMPLE)
        cv["language"] = "de"
        for t in STYLED:
            with self.subTest(theme=t):
                h = self.html("germany", t, cv)
                for must in ("Lebenslauf", "Berufserfahrung", "Kenntnisse", "03/2023 – heute"):
                    self.assertIn(must, h)

    def test_usa_hides_details_and_uk_drops_photo(self):
        cv = copy.deepcopy(EXAMPLE)
        cv["personal"]["photo"] = "templates/cv/cv.example.json"
        for t in STYLED:
            with self.subTest(theme=t):
                us = self.html("usa", t)
                self.assertNotIn("01.01.1998", us)
                self.assertNotIn("Nationality", us)
                self.assertNotIn("<img", self.html("uk", t, cv))

    def test_leadership_puts_skills_before_experience(self):
        h = self.html("uk", "leadership")
        self.assertLess(h.index("<h2>Skills</h2>"), h.index("<h2>Work Experience</h2>"))
        self.assertLess(h.index("<h2>Professional Summary</h2>"), h.index("<h2>Skills</h2>"))
        self.assertEqual(h.count("<h2>Skills</h2>"), 1)
        self.assertIn('class="skills competencies"', h)
        # tabular German CV too
        g = self.html("germany", "leadership")
        self.assertLess(g.index("<h2>Skills</h2>"), g.index("<h2>Work Experience</h2>"))

    def test_other_themes_keep_experience_first(self):
        for t in ("default", "modern", "compact", "executive", "jake"):
            with self.subTest(theme=t):
                h = self.html("uk", t)
                self.assertLess(h.index("<h2>Work Experience</h2>"), h.index("<h2>Skills</h2>"))

    def test_escaping_still_applies(self):
        cv = copy.deepcopy(EXAMPLE)
        cv["summary"] = "<script>alert(1)</script> **bold**"
        for t in STYLED:
            h = self.html("india", t, cv)
            self.assertNotIn("<script>", h)
            self.assertIn("<strong>bold</strong>", h)


class ThemeChoice(unittest.TestCase):
    def test_cli_beats_profile(self):
        with mock.patch.object(M.C, "profile_value", return_value="jake"):
            self.assertEqual(M.resolve_theme("modern"), "modern")
            self.assertEqual(M.resolve_theme(None), "jake")

    def test_profile_missing_or_bad(self):
        with mock.patch.object(M.C, "profile_value", return_value=None):
            self.assertEqual(M.resolve_theme(None), "default")
        with mock.patch.object(M.C, "profile_value", return_value=" Executive "):
            self.assertEqual(M.resolve_theme(None), "executive")
        with mock.patch.object(M.C, "profile_value", return_value="fancy"):
            self.assertEqual(M.resolve_theme(None), "default")
        with mock.patch.object(M.C, "profile_value", side_effect=FileNotFoundError):
            self.assertEqual(M.resolve_theme(None), "default")


class PdfText(unittest.TestCase):
    """Render each theme once (only when a PDF engine and a text reader exist) and read the text back."""

    def test_rendered_text_is_extractable(self):
        import shutil
        if not shutil.which("pdftotext"):
            self.skipTest("pdftotext not installed")
        style = M.load_style("uk")
        with tempfile.TemporaryDirectory() as d:
            for t in M.THEMES:
                with self.subTest(theme=t):
                    _, pdf, engine = M.build("cv", EXAMPLE, EXAMPLE, style, d, f"cv-{t}", t)
                    if not pdf:
                        self.skipTest("no PDF engine on this machine")
                    text, pages = M.pdf_text(pdf)
                    flat = " ".join(text.split()).lower()
                    for must in ("arjun example", "arjun.example@example.com", "ai engineer — llm agents",
                                 "work experience", "built a rag assistant", "langchain", "chennai, india"):
                        self.assertIn(must, flat)
                    self.assertNotIn("ﬁ", text)   # no "fi" ligature glyphs
                    self.assertEqual(pages, 1)


class Cli(unittest.TestCase):
    def run_cli(self, *extra):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "cv.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(EXAMPLE, f)
            return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_pdf.py"), "--cv", p,
                                   "--country", "uk", "--master", os.path.join(d, "none.json"), "--out", d, *extra],
                                  capture_output=True, text=True, cwd=ROOT)

    def test_theme_flag_runs_checks(self):
        r = self.run_cli("--theme", "leadership")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("theme: leadership", r.stdout)
        self.assertIn("Quality:", r.stdout)       # quality checks still run

    def test_bad_theme_rejected(self):
        r = self.run_cli("--theme", "fancy")
        self.assertEqual(r.returncode, 2)
        self.assertIn("invalid choice", r.stderr)


if __name__ == "__main__":
    unittest.main()
