"""Tests for scripts/cv_quality.py — one per rule, tiny synthetic CVs."""
import copy
import datetime as dt
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import cv_quality as Q  # noqa: E402

STYLE = {"max_pages": 2, "spelling": "British English"}


def cv_with(bullets, **extra):
    cv = {"name": "Test Person", "headline": "Engineer", "summary": "",
          "skills": [{"group": "Core", "items": ["Python"]}],
          "experience": [{"title": "Engineer", "company": "Acme", "start": "2024-01", "end": "present",
                          "bullets": bullets}]}
    cv.update(extra)
    return cv


def rules(issues, rule, level=None):
    return [i for i in issues if i["rule"] == rule and (level is None or i["level"] == level)]


def run(cv, style=STYLE, years=2.0, pages=1):
    with mock.patch.object(Q, "proofread", lambda *a, **k: []):
        return Q.check_quality(cv, style, years, pages)


GOOD = ["Built a RAG service handling 400 requests a day.", "Reduced latency by 40% with caching.",
        "Led a team of 3 engineers.", "Automated 12 deploys with CI/CD."]


class Verbs(unittest.TestCase):
    def test_good_verbs_pass(self):
        self.assertEqual(rules(run(cv_with(GOOD)), "verbs"), [])

    def test_bold_prefix_stripped(self):
        self.assertEqual(rules(run(cv_with(["**Built** a thing 2x faster."] + GOOD)), "verbs"), [])

    def test_noun_start_is_error(self):
        v = rules(run(cv_with(["Enterprise platform for clients."] + GOOD)), "verbs", "error")
        self.assertEqual(len(v), 1)

    def test_dictionary_ed_word_ok(self):
        self.assertEqual(rules(run(cv_with(["Overhauled the pipeline for 3 teams."] + GOOD)), "verbs"), [])

    def test_project_colon_prefix_message(self):
        v = rules(run(cv_with(["Healthcare Platform: Built a chatbot for 5 users."] + GOOD)), "verbs", "error")
        self.assertEqual(len(v), 1)
        self.assertIn("Start with an action verb — move 'Healthcare Platform' into a project sub-heading (groups)",
                      v[0]["message"])

    def test_group_and_project_bullets_checked(self):
        cv = cv_with([], projects=[{"name": "Proj", "bullets": ["The thing was shipped."]}])
        cv["experience"][0]["groups"] = [{"name": "G", "start": "2024-01", "end": "present",
                                          "bullets": ["Stuff happened."]}]
        self.assertEqual(len(rules(run(cv), "verbs", "error")), 2)


class Numbers(unittest.TestCase):
    def test_bullets_without_digits_warn_never_error(self):
        out = run(cv_with(GOOD + ["Built a dashboard for the team."]))
        n = rules(out, "numbers")
        self.assertEqual(len(n), 1)
        self.assertEqual(n[0]["level"], "warn")
        self.assertIn("dashboard", n[0]["message"])

    def test_all_numeric_no_issue(self):
        self.assertEqual(rules(run(cv_with(GOOD)), "numbers"), [])


class Repetition(unittest.TestCase):
    def test_same_verb_three_times_warns(self):
        b = ["Built a 1 thing.", "Built a 2 thing.", "Built a 3 thing."]
        self.assertEqual(len(rules(run(cv_with(b)), "repetition", "warn")), 1)

    def test_phrase_in_three_bullets_errors(self):
        b = [f"{v} the Healthcare Insurance AI Platform for {i} users." for i, v in
             enumerate(["Built", "Tested", "Shipped"], 1)]
        self.assertTrue(rules(run(cv_with(b)), "repetition", "error"))

    def test_phrase_in_two_bullets_ok(self):
        b = ["Built the Healthcare Insurance AI Platform for 1 users.",
             "Tested the Healthcare Insurance AI Platform for 2 users.", "Shipped a 3 thing."]
        self.assertEqual(rules(run(cv_with(b)), "repetition", "error"), [])

    def test_group_name_in_bullet_errors(self):
        cv = cv_with([])
        cv["experience"][0]["groups"] = [{"name": "Atlas Platform", "start": "2024-01", "end": "present",
                                          "bullets": ["Built the Atlas Platform in 3 weeks."]}]
        self.assertTrue(rules(run(cv), "repetition", "error"))


class Bold(unittest.TestCase):
    def test_no_bold_warns(self):
        self.assertEqual(len(rules(run(cv_with(GOOD)), "bold", "warn")), 1)

    def test_ratio_in_range_ok(self):
        b = ["Built a RAG service handling **400** requests a day.", "Reduced latency by **40%** with caching.",
             "Led a team of 3 engineers.", "Automated 12 deploys with CI/CD."]
        self.assertEqual(rules(run(cv_with(b)), "bold"), [])

    def test_too_much_bold_warns(self):
        b = ["**Built a RAG service handling 400 requests a day.**"] * 1 + GOOD[1:]
        self.assertTrue(rules(run(cv_with(b)), "bold"))

    def test_custom_range(self):
        s = dict(STYLE, bold_ratio=[0.0, 1.0])
        self.assertEqual(rules(run(cv_with(GOOD), s), "bold"), [])


class Pages(unittest.TestCase):
    def test_target_pages(self):
        self.assertEqual(Q.target_pages({}, 2.0), 1)
        self.assertEqual(Q.target_pages({"max_pages": 2}, 5), 2)
        self.assertEqual(Q.target_pages({}, None), 2)
        s = {"max_pages_by_years": [{"max_years": 2, "pages": 1}, {"max_years": 8, "pages": 2}], "max_pages": 3}
        self.assertEqual(Q.target_pages(s, 5), 2)
        self.assertEqual(Q.target_pages(s, 20), 3)

    def test_two_pages_for_junior_errors(self):
        self.assertEqual(len(rules(run(cv_with(GOOD), pages=2, years=2.0), "pages", "error")), 1)

    def test_one_page_ok_and_unknown_ok(self):
        self.assertEqual(rules(run(cv_with(GOOD), pages=1), "pages"), [])
        self.assertEqual(rules(run(cv_with(GOOD), pages=None), "pages"), [])


class BulletCounts(unittest.TestCase):
    def test_too_many_recent(self):
        b = [f"Built thing {i}." for i in range(7)]
        self.assertTrue(rules(run(cv_with(b)), "bullets", "warn"))

    def test_group_bullets_count(self):
        cv = cv_with(GOOD)
        cv["experience"][0]["groups"] = [{"name": "G", "start": "2024-01", "end": "present",
                                          "bullets": ["Built a 1.", "Built a 2.", "Built a 3."]}]
        self.assertTrue(rules(run(cv), "bullets", "warn"))

    def test_older_role_limit(self):
        old = (dt.date.today().year - 8)
        cv = cv_with(GOOD)
        cv["experience"][0].update(start=f"{old - 1}-01", end=f"{old}-06")
        self.assertTrue(rules(run(cv), "bullets", "warn"))   # 4 > 3 for older

    def test_projects_max(self):
        cv = cv_with(GOOD, projects=[{"name": f"P{i}", "bullets": ["Built a 1."]} for i in range(3)])
        self.assertTrue(any("project" in i["message"].lower() for i in rules(run(cv), "bullets", "warn")))


class Spelling(unittest.TestCase):
    def test_issues_become_errors_with_allow(self):
        seen = {}

        def fake(text, spelling="British English", allow=frozenset()):
            seen["allow"], seen["spelling"] = allow, spelling
            return [{"kind": "spelling", "text": "teh", "message": "misspelt"}] if "teh" in text else []

        cv = cv_with(["Built teh thing 3x."] + GOOD)
        with mock.patch.object(Q, "proofread", fake):
            out = Q.check_quality(cv, STYLE, 2.0, 1)
        sp = rules(out, "spelling", "error")
        self.assertEqual(len(sp), 1)
        self.assertIn("teh", sp[0]["message"])
        self.assertEqual(seen["spelling"], "British English")
        for w in ("Acme", "Python", "Engineer"):
            self.assertTrue(w in seen["allow"] or w.lower() in seen["allow"], w)


class SpellingMode(unittest.TestCase):
    def test_normalised_mode(self):
        for sp, want in (("American English (color, organize)", "American English"),
                         ("British English (colour)", "British English"), ("neutral English", "British English")):
            seen = []
            with mock.patch.object(Q, "proofread", lambda t, m="", allow=frozenset(), _s=seen: _s.append(m) or []):
                Q.check_quality(cv_with(GOOD), dict(STYLE, spelling=sp), 2.0, 1)
            self.assertEqual(set(seen), {want})


class Helpers(unittest.TestCase):
    def test_all_bullets(self):
        cv = cv_with(["Built a 1."], projects=[{"name": "P", "bullets": ["Made a 2."]}])
        cv["experience"][0]["groups"] = [{"name": "G", "bullets": ["Led a 3."]}]
        got = Q.all_bullets(cv)
        self.assertEqual([b for _, b in got], ["Built a 1.", "Led a 3.", "Made a 2."])
        self.assertTrue(all(isinstance(w, str) and w for w, _ in got))

    def test_verb_list_size(self):
        self.assertGreaterEqual(len(Q.ACTION_VERBS), 120)


if __name__ == "__main__":
    unittest.main()
