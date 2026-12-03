"""Offline tests for scripts/discover_companies.py — parsing search results into companies."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import discover_companies as D  # noqa: E402

ITEMS = [{"searchQuery": {"term": "x"}, "organicResults": [
    {"title": "Job Application for AI Engineer - AI Platform at Addepar",
     "url": "https://job-boards.greenhouse.io/addepar1/jobs/8906234002", "description": "LLM ecosystem. Remote."},
    {"title": "Machine Learning Engineer @ Abaka AI", "url": "https://jobs.ashbyhq.com/abaka.ai/3cd4860b-e93d",
     "description": "teams in Paris, Singapore, and Tokyo"},
    {"title": "Senior AI Engineer - Nas Neuron - Myworkdayjobs.com",
     "url": "https://cigna.wd5.myworkdayjobs.com/zh-TW/cignacareers/job/UAE-Dubai---Nas-Neuron/Senior-AI-Engineer_2601",
     "description": "Join our team."},
    {"title": "Careers at FOX - Myworkdayjobs.com", "url": "https://foxfactory.wd1.myworkdayjobs.com/FOX",
     "description": "Search open jobs."},
    {"title": "Spotify - Staff Machine Learning Engineer", "url": "https://jobs.lever.co/spotify/281e7db9/apply",
     "description": "Based in Dubai."},
    {"title": "Some blog", "url": "https://example.com/post", "description": "AI"},
]}]


class DiscoverTests(unittest.TestCase):
    def setUp(self):
        self.found = D.parse_results(ITEMS, ["Dubai", "UAE", "United Arab Emirates"])

    def test_boards_and_names(self):
        by = {c["company"]: c for c in self.found.values()}
        self.assertEqual(by["Addepar"]["board"], "https://job-boards.greenhouse.io/addepar1")
        self.assertEqual(by["Addepar"]["roles"][0][0], "AI Engineer - AI Platform")
        self.assertEqual(by["Abaka AI"]["board"], "https://jobs.ashbyhq.com/abaka.ai")
        self.assertEqual(by["Cigna"]["board"], "https://cigna.wd5.myworkdayjobs.com/cignacareers")
        self.assertEqual(by["Spotify"]["roles"][0][0], "Staff Machine Learning Engineer")

    def test_filters(self):
        names = {c["company"] for c in self.found.values()}
        self.assertNotIn("Foxfactory", names)          # generic careers page, no AI role
        self.assertEqual(len(names), 4)                 # example.com is not a hiring system

    def test_in_country_uses_url_and_text(self):
        by = {c["company"]: c for c in self.found.values()}
        self.assertTrue(by["Cigna"]["in_country"])      # "UAE-Dubai" only in the URL
        self.assertTrue(by["Spotify"]["in_country"])
        self.assertFalse(by["Abaka AI"]["in_country"])

    def test_scope_all_keeps_every_company(self):
        items = [{"organicResults": ITEMS[0]["organicResults"] + [
            {"title": "Account Executive", "url": "https://jobs.lever.co/salesco/abc", "description": "Dubai office"}]}]
        allfound = D.parse_results(items, ["Dubai"], scope="all")
        names = {c["company"] for c in allfound.values()}
        self.assertIn("Salesco", names)                 # any role is kept in the 'all' list
        self.assertNotIn("Foxfactory", names)           # generic page, no role, not in country → dropped
        self.assertEqual(len(names), 5)

    def test_scope_all_queries(self):
        D.places_for = lambda c: ('"Singapore"', ["Singapore"])
        qs = D.queries_for("singapore", "all")
        self.assertEqual(len(qs), 4)
        self.assertTrue(all('"Singapore"' in q for q in qs))
        self.assertNotIn("AI Engineer", " ".join(qs))

    def test_prune_global(self):
        a = {"b1": {"in_country": False}, "b2": {"in_country": True}}
        per = {f"c{i}": {k: dict(v) for k, v in a.items()} for i in range(6)}
        out = D.prune_global(per)
        self.assertTrue(all("b1" not in f and "b2" in f for f in out.values()))

    def test_skip_help_sites(self):
        self.assertIsNone(D.board_of("https://support.teamtailor.com/en/articles/1"))
        self.assertEqual(D.pretty_slug("jci"), "JCI")

    def test_clean_role(self):
        self.assertEqual(D.clean_role("Senior AI Engineer - Myworkdayjobs.com", "Cigna"), "Senior AI Engineer")
        self.assertEqual(D.clean_role("Current Openings", "X"), "")
        self.assertEqual(D.clean_role("Data & AI Engineer - ATOM", "ATOM"), "Data & AI Engineer")


if __name__ == "__main__":
    unittest.main()
