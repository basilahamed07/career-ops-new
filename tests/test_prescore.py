import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import common as C  # noqa: E402
import prescore as P  # noqa: E402

CTX = {"seen": set(), "words": ["Singapore"], "roles": ["AI Engineer"], "keywords": ["LLM"],
       "dealbreakers": P.FIXED_DEALBREAKERS, "blacklist": [], "my_years": 2.0}


def job(**kw):
    d = {"title": "AI Engineer", "company": "Acme", "location": "Singapore",
         "url": "https://x.example/1", "description": "Build things.", "years_text": ""}
    d.update(kw)
    return d


class PrescoreTests(unittest.TestCase):
    def test_my_years_from_resume(self):
        self.assertEqual(P.my_years("AI Engineer with 2+ years of production experience"), 2.0)

    def test_my_years_from_dates(self):
        y = P.my_years("Dev | Acme | Jan 2022 – Jan 2024\nEDU 2010 – 2014")
        self.assertAlmostEqual(y, 2.0, delta=0.1)

    def test_min_years_variants(self):
        self.assertEqual(P.min_years({"description": "at least 3 years"}), 3)
        self.assertEqual(P.min_years({"years_text": "2-5 years"}), 2)
        self.assertEqual(P.min_years({"years_text": "5+ yrs"}), 5)
        self.assertIsNone(P.min_years({"description": "no experience stated"}))

    def test_min_years_needs_experience_context(self):
        d = "We have 15 years in the market. Requires 2+ years of experience in Python."
        self.assertEqual(P.min_years({"description": d}), 2)
        self.assertIsNone(P.min_years({"description": "Founded 20 years ago"}))
        self.assertEqual(P.min_years({"description": "Minimum 4 years", "years_text": "3 years"}), 3)

    def test_gated_duplicate_does_not_hide_valid_posting(self):
        tmp = tempfile.mkdtemp()
        old = C.ROOT
        try:
            for d in ("countries", "config", "data/runs"):
                os.makedirs(os.path.join(tmp, d))
            with open(os.path.join(tmp, "countries/testland.md"), "w") as f:
                f.write('```json\n{"country":"testland","location_keywords":["Testland"]}\n```\n')
            with open(os.path.join(tmp, "config/profile.yml"), "w") as f:
                f.write('target_roles:\n  - "AI Engineer"\n')
            base = {"title": "AI Engineer", "company": "Acme", "description": "x"}
            jobs = [dict(base, location="London", url="https://x.example/l"),
                    dict(base, location="Testland", url="https://x.example/t")]
            with open(os.path.join(tmp, "data/runs/2026-01-02-testland.json"), "w") as f:
                json.dump({"meta": {}, "jobs": jobs}, f)
            C.ROOT = tmp
            P.main(["--country", "testland", "--date", "2026-01-02"])
            with open(os.path.join(tmp, "data/shortlist/2026-01-02-testland.json")) as f:
                out = json.load(f)
        finally:
            C.ROOT = old
            shutil.rmtree(tmp)
        self.assertEqual([j["location"] for j in out["jobs"]], ["Testland"])

    def test_gate_reasons(self):
        self.assertIsNone(P.gate(job(), CTX))
        self.assertEqual(P.gate(job(url=""), CTX), "link")
        self.assertEqual(P.gate(job(title="Accountant"), CTX), "role")
        self.assertEqual(P.gate(job(years_text="5+ years"), CTX), "years")
        self.assertEqual(P.gate(job(description="Pay to apply: registration fee"), CTX), "dealbreaker")
        self.assertEqual(P.gate(job(title="AI Intern"), dict(CTX, keywords=["AI"])), "dealbreaker")
        self.assertIsNone(P.gate(job(description="We also run a summer internship programme"), CTX))
        self.assertEqual(P.gate(job(location="London"), CTX), "country")
        seen = dict(CTX, seen={P.norm_url("https://x.example/1")})
        self.assertEqual(P.gate(job(), seen), "seen")

    def test_score_orders_by_skill_overlap(self):
        skills = {"langgraph", "rag", "python", "excel"}
        a = job(description="LangGraph, RAG and Python")
        b = job(description="Excel only")
        self.assertGreater(P.score(a, skills, ["AI Engineer"]), P.score(b, skills, ["AI Engineer"]))

    def test_resume_skills(self):
        s = P.resume_skills("X\nTECHNICAL SKILLS\nAgentic: LangGraph, MCP / RAG\nEXPERIENCE\nPython")
        self.assertEqual(s, {"langgraph", "mcp", "rag"})

    def test_main_writes_top_n(self):
        tmp = tempfile.mkdtemp()
        old = C.ROOT
        try:
            for d in ("countries", "config", "data/runs"):
                os.makedirs(os.path.join(tmp, d))
            with open(os.path.join(tmp, "countries/testland.md"), "w") as f:
                f.write('```json\n{"country":"testland","location_keywords":["Testland"]}\n```\n')
            with open(os.path.join(tmp, "config/profile.yml"), "w") as f:
                f.write('target_roles:\n  - "AI Engineer"\ntitle_keywords:\n  - "LLM"\n')
            with open(os.path.join(tmp, "data/resume.md"), "w") as f:
                f.write("Has 3+ years of experience.\nTECHNICAL SKILLS\nA: python, rag\nEXPERIENCE\n")
            j = lambda n, t="AI Engineer", d="python rag": {  # noqa: E731
                "title": t, "company": f"Co{n}", "location": "Testland",
                "url": f"https://x.example/{n}", "description": d}
            jobs = [j(1), j(2, d="nothing"), j(2, d="dup url"), j(3, "Chef"), j(4, "LLM Engineer")]
            with open(os.path.join(tmp, "data/runs/2026-01-02-testland.json"), "w") as f:
                json.dump({"meta": {}, "jobs": jobs}, f)
            C.ROOT = tmp
            P.main(["--country", "testland", "--top", "2", "--date", "2026-01-02"])
            with open(os.path.join(tmp, "data/shortlist/2026-01-02-testland.json")) as f:
                out = json.load(f)
        finally:
            C.ROOT = old
            shutil.rmtree(tmp)
        self.assertEqual(out["meta"]["found"], 5)
        self.assertEqual(out["meta"]["dropped"]["duplicate"], 1)
        self.assertEqual(out["meta"]["dropped"]["role"], 1)
        self.assertLessEqual(len(out["jobs"]), 2)
        sc = [x["prescore"] for x in out["jobs"]]
        self.assertEqual(sc, sorted(sc, reverse=True))


if __name__ == "__main__":
    unittest.main()


class TestRemoteAndSenior(unittest.TestCase):
    CTX = dict(CTX, country="singapore", strict_remote=True, my_years=2.0)

    def g(self, **kw):
        return P.gate(job(**kw), self.CTX)

    def test_remote_elsewhere_dropped(self):
        self.assertEqual(self.g(location="Remote - US"), "country")
        self.assertEqual(self.g(location="Remote, Germany"), "country")

    def test_remote_open_to_us_kept(self):
        for loc in ("Remote - APAC", "Remote (Worldwide)", "Remote, Singapore", "Anywhere"):
            self.assertIsNone(self.g(location=loc), loc)

    def test_plain_remote_uses_description(self):
        self.assertEqual(self.g(location="Remote", description="US only, must be in PST"), "country")
        self.assertIsNone(self.g(location="Remote", description="Team based in Southeast Asia"))
        self.assertIsNone(self.g(location="", description=""))

    def test_top_titles_dropped(self):
        self.assertEqual(self.g(title="Principal LLM Engineer"), "senior")
        self.assertEqual(self.g(title="Staff AI Engineer"), "senior")
        self.assertEqual(self.g(title="Director, AI Engineer"), "senior")
        self.assertIsNone(P.gate(job(title="Director, AI Engineer"), dict(self.CTX, my_years=9.0)))
        self.assertIsNone(P.gate(job(title="Director, AI Engineer"), dict(self.CTX, my_years=None)))

    def test_senior_kept_but_ranked_lower(self):
        for t in ("Senior AI Engineer", "Lead Engineer/AI Engineer", "Senior Officer, AI Engineer", "AI Engineer"):
            self.assertIsNone(self.g(title=t), t)
        plain = P.score(job(title="AI Engineer"), ["Python"], ["AI Engineer"], my_years=2.0)
        senior = P.score(job(title="Senior AI Engineer"), ["Python"], ["AI Engineer"], my_years=2.0)
        officer = P.score(job(title="Senior Officer, AI Engineer"), ["Python"], ["AI Engineer"], my_years=2.0)
        self.assertEqual(plain - senior, P.SENIOR_PENALTY)
        self.assertEqual(plain, officer)
        self.assertEqual(plain, P.score(job(title="Senior AI Engineer"), ["Python"], ["AI Engineer"], my_years=6.0))


class TestTitleAndRemoteEdgeCases(unittest.TestCase):
    CTX = dict(CTX, country="singapore", strict_remote=True, my_years=2.0, keywords=["LLM", "AI"])

    def g(self, **kw):
        return P.gate(job(**kw), self.CTX)

    def test_not_top_titles(self):
        for t in ("Member of Technical Staff, AI", "Research Associate / Research Fellow (AI)",
                  "Assistant Vice President, AI Engineer", "AVP, AI Engineer", "Associate Vice President, AI"):
            self.assertIsNone(self.g(title=t), t)
        for t in ("Staff AI Engineer", "Vice President, AI", "Head of AI"):
            self.assertEqual(self.g(title=t), "senior", t)

    def test_remote_filler_words(self):
        for loc in ("Fully Remote", "Remote job", "Remote first", "Remote-first, hybrid OK"):
            self.assertIsNone(self.g(location=loc, description="Open to candidates in Singapore"), loc)
            self.assertEqual(self.g(location=loc, description="Must live in Texas"), "country", loc)

    def test_us_code_is_case_sensitive(self):
        ctx = dict(self.CTX, country="usa", words=["United States"])
        self.assertEqual(P.gate(job(location="Remote", description="Come join us in Berlin"), ctx), "country")
        self.assertIsNone(P.gate(job(location="Remote", description="Open to US residents"), ctx))
