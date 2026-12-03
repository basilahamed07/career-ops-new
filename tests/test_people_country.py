"""Choosing a country when adding a person sets their search country and sponsorship rules."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from webapp import people_admin as PA  # noqa: E402


class CountryTests(unittest.TestCase):
    def kit(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, "config"))
        shutil.copy(os.path.join(ROOT, "config", "profile.example.yml"), os.path.join(d, "config", "profile.yml"))
        with open(os.path.join(d, ".env"), "w") as f:
            f.write("KEEP=1\nJOB_COUNTRIES=singapore\nSITE_DIR=/x\n")
        return d

    def profile(self, d):
        return PA._yaml(open(os.path.join(d, "config", "profile.yml")).read())

    def test_countries_come_from_the_countries_folder(self):
        ids = [c["id"] for c in PA.list_countries()]
        self.assertIn("uae", ids)
        self.assertIn("netherlands", ids)
        self.assertNotIn("_template", ids)
        self.assertEqual({c["id"]: c["name"] for c in PA.list_countries()}["uae"], "UAE")

    def test_needs_visa_sets_country_and_sponsorship(self):
        d = self.kit()
        PA.apply_country(d, "netherlands", True)
        p = self.profile(d)
        self.assertEqual(p["default_country"], "netherlands")
        self.assertEqual(p["sponsorship"]["mode"], "normal")
        self.assertEqual(p["sponsorship"]["per_country"], {"netherlands": "normal"})
        self.assertTrue(p["work_authorization"]["needs_sponsorship"])
        self.assertEqual(p["work_authorization"]["authorized_in"], [])
        env = open(os.path.join(d, ".env")).read().splitlines()
        self.assertEqual(env.count("JOB_COUNTRIES=netherlands"), 1)
        self.assertIn("KEEP=1", env)
        self.assertEqual(oct(os.stat(os.path.join(d, ".env")).st_mode & 0o777), "0o600")

    def test_no_visa_needed(self):
        d = self.kit()
        PA.apply_country(d, "uae", False)
        p = self.profile(d)
        self.assertIn(p["sponsorship"]["mode"], ("off", False))   # YAML reads a bare `off` as false, as the kit's example does
        self.assertFalse(p["work_authorization"]["needs_sponsorship"])
        self.assertEqual(p["work_authorization"]["authorized_in"], ["uae"])

    def test_other_profile_lines_survive_and_second_call_is_clean(self):
        d = self.kit()
        before = self.profile(d)
        PA.apply_country(d, "uae", True)
        PA.apply_country(d, "germany", True)
        after = self.profile(d)
        self.assertEqual(after["sources"], before["sources"])
        self.assertEqual(after["target_roles"], before["target_roles"])
        self.assertEqual(after["sponsorship"]["per_country"], {"germany": "normal"})
        self.assertEqual(open(os.path.join(d, ".env")).read().count("JOB_COUNTRIES="), 1)

    def test_block_style_list_from_the_ai_is_handled(self):
        d = self.kit()
        path = os.path.join(d, "config", "profile.yml")
        t = open(path).read().replace("  authorized_in: []", "  authorized_in:\n    - india\n    - singapore")
        open(path, "w").write(t)
        PA.apply_country(d, "uae", True)
        self.assertEqual(self.profile(d)["work_authorization"]["authorized_in"], [])
        self.assertEqual(self.profile(d)["default_country"], "uae")

    def test_odd_layout_falls_back_to_yaml_and_still_works(self):
        d = self.kit()
        with open(os.path.join(d, "config", "profile.yml"), "w") as f:
            f.write("default_country: singapore\nsponsorship: {mode: strict}\nwork_authorization: {authorized_in: [india]}\n")
        PA.apply_country(d, "netherlands", True)
        p = self.profile(d)
        self.assertEqual((p["default_country"], p["sponsorship"]["mode"]), ("netherlands", "normal"))
        self.assertEqual(p["work_authorization"]["authorized_in"], [])

    def test_unreadable_profile_is_left_untouched(self):
        d = self.kit()
        bad = "default_country: x\nother: [unclosed\n"
        open(os.path.join(d, "config", "profile.yml"), "w").write(bad)
        with self.assertRaises(PA.PeopleError):
            PA.apply_country(d, "uae", True)
        self.assertEqual(open(os.path.join(d, "config", "profile.yml")).read(), bad)

    def test_bad_country_is_refused(self):
        d = self.kit()
        for bad in ("", "../x", "UAE", None):
            with self.assertRaises(PA.PeopleError):
                PA.apply_country(d, bad, True)

    def test_unknown_country_stops_creation(self):
        jobs = PA.PeopleJobs(runner=lambda *a: (0, ""), users_path="/nonexistent/u.json", home=tempfile.mkdtemp())
        with self.assertRaises(PA.PeopleError) as e:
            jobs.start_create("admin", "sara", "longpassword", "user", {"text": "x" * 300}, country="atlantis")
        self.assertEqual(e.exception.field, "country")


if __name__ == "__main__":
    unittest.main()
