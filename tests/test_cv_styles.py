"""Country CV rules: shape of the quality fields + example CV bullets."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STYLES = json.loads((ROOT / "templates/cv/country-styles.json").read_text(encoding="utf-8"))
EXAMPLE = json.loads((ROOT / "templates/cv/cv.example.json").read_text(encoding="utf-8"))
COUNTRIES = {k: v for k, v in STYLES.items() if not k.startswith("_")}

VERBS = {
    "built", "designed", "wrote", "delivered", "automated", "cut", "led", "shipped", "developed",
    "created", "reduced", "implemented", "launched", "improved", "integrated", "deployed",
    "migrated", "analysed", "analyzed", "trained", "evaluated", "optimised", "optimized",
    "streamlined", "configured", "managed", "established", "engineered", "architected",
    "published", "tested", "secured", "saved", "increased", "replaced", "extended", "added",
}


def pages_for(style, years):
    for rule in style.get("max_pages_by_years", []):
        if years <= rule["max_years"]:
            return rule["pages"]
    return style["max_pages"]


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def example_bullets():
    for job in EXAMPLE["experience"]:
        yield from job.get("bullets", [])
        for g in job.get("groups", []):
            yield from g["bullets"]
    for p in EXAMPLE.get("projects", []):
        yield from p.get("bullets", [])


class CountryStyleShape(unittest.TestCase):
    def test_has_default_and_countries(self):
        self.assertIn("default", COUNTRIES)
        self.assertGreater(len(COUNTRIES), 10)

    def test_max_pages_by_years(self):
        for name, s in COUNTRIES.items():
            with self.subTest(country=name):
                rules = s["max_pages_by_years"]
                self.assertIsInstance(rules, list)
                self.assertTrue(rules)
                for r in rules:
                    self.assertTrue(is_num(r["max_years"]))
                    self.assertIsInstance(r["pages"], int)
                    self.assertGreaterEqual(r["pages"], 1)
                years = [r["max_years"] for r in rules]
                self.assertEqual(years, sorted(years))

    def test_bullets_per_role(self):
        for name, s in COUNTRIES.items():
            with self.subTest(country=name):
                b = s["bullets_per_role"]
                for key in ("recent", "older"):
                    lo, hi = b[key]
                    self.assertTrue(isinstance(lo, int) and isinstance(hi, int))
                    self.assertTrue(1 <= lo <= hi)
                self.assertGreaterEqual(b["recent"][1], b["older"][1])

    def test_bold_ratio(self):
        for name, s in COUNTRIES.items():
            with self.subTest(country=name):
                lo, hi = s["bold_ratio"]
                self.assertTrue(is_num(lo) and is_num(hi))
                self.assertTrue(0 < lo < hi <= 0.5)

    def test_projects_max(self):
        for name, s in COUNTRIES.items():
            with self.subTest(country=name):
                self.assertIsInstance(s["projects_max"], int)
                self.assertTrue(0 <= s["projects_max"] <= 4)

    def test_spelling_variant(self):
        for name in ("usa", "canada", "japan", "saudi"):
            self.assertIn("American", COUNTRIES[name]["spelling"], name)
        for name in ("uk", "ireland", "india", "singapore", "australia", "uae",
                     "netherlands", "france", "switzerland", "poland", "italy"):
            self.assertIn("British", COUNTRIES[name]["spelling"], name)

    def test_junior_gets_one_page(self):
        for name, s in COUNTRIES.items():
            for years in (0, 1.5, 3):
                with self.subTest(country=name, years=years):
                    self.assertEqual(pages_for(s, years), 1)

    def test_usa_one_page_to_ten_years(self):
        self.assertEqual(pages_for(COUNTRIES["usa"], 10), 1)

    def test_senior_not_more_than_three(self):
        for name, s in COUNTRIES.items():
            with self.subTest(country=name):
                self.assertLessEqual(pages_for(s, 8), 3)


class ExampleCv(unittest.TestCase):
    def test_bullets_start_with_action_verb(self):
        bullets = list(example_bullets())
        self.assertTrue(bullets)
        for b in bullets:
            first = b.replace("**", "").split()[0].lower()
            self.assertIn(first, VERBS, b)

    def test_example_uses_about_and_groups(self):
        job = next(j for j in EXAMPLE["experience"] if j.get("groups"))
        self.assertTrue(job["about"])
        self.assertGreaterEqual(len(job["groups"]), 2)
        for g in job["groups"]:
            self.assertTrue({"name", "start", "end", "bullets"} <= set(g))

    def test_each_role_has_bold_metric(self):
        for job in EXAMPLE["experience"]:
            text = " ".join(job.get("bullets", []) + [b for g in job.get("groups", []) for b in g["bullets"]])
            self.assertGreaterEqual(text.count("**") // 2, 1, job["title"])
            self.assertLessEqual(text.count("**") // 2, 4, job["title"])


if __name__ == "__main__":
    unittest.main()
