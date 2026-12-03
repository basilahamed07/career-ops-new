"""Offline tests for scripts/job_signals.py."""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import job_signals as J  # noqa: E402

PAD = " Build and ship LLM agents with Python, evaluate models, work with product teams and own services. " * 6


def ids(r):
    return {s["id"] for s in r["signals"]}


class SignalTests(unittest.TestCase):
    def test_rule_count(self):
        self.assertEqual(len(J.RULES), 22)

    def test_blocked_visa(self):
        r = J.analyse("We are unable to sponsor visas. US citizens only." + PAD, salary="x")
        self.assertEqual(r["visa"], "BLOCKED")
        self.assertTrue({"citizens_only", "no_sponsorship"} <= ids(r))

    def test_positive_visa(self):
        r = J.analyse("Visa sponsorship is available and we offer a relocation package. Blue Card eligible." + PAD)
        self.assertEqual(r["visa"], "POSITIVE")

    def test_unclear_visa(self):
        self.assertEqual(J.analyse(PAD)["visa"], "UNCLEAR")

    def test_scam(self):
        r = J.analyse("Urgent hiring! Pay a registration fee. Contact on WhatsApp or hr.jobs@gmail.com. "
                      "Earn $500 per day." + PAD)
        self.assertEqual(r["legitimacy"], "SUSPICIOUS")
        self.assertTrue({"pay_to_apply", "chat_app_only", "free_email", "too_good_pay"} <= ids(r))

    def test_clean_posting(self):
        r = J.analyse("Salary: €70,000. " + PAD, posted=dt.date.today().isoformat())
        self.assertEqual(r["legitimacy"], "OK")
        self.assertNotIn("no_salary", ids(r))

    def test_thin_old_and_years(self):
        r = J.analyse("AI engineer wanted. 8+ years experience.", posted="2020-01-01", years=3)
        self.assertTrue({"thin_description", "old_posting", "experience_mismatch", "no_salary"} <= ids(r))

    def test_terms(self):
        r = J.analyse("Contract role, 12-month service bond, agency posting on behalf of our client." + PAD)
        self.assertTrue({"contract_only", "service_bond", "agency_post"} <= ids(r))

    def test_language_and_residency(self):
        r = J.analyse("Fluent German required. Must currently reside in Germany." + PAD)
        self.assertTrue({"local_language", "residency_required"} <= ids(r))

    def test_render_has_verdicts(self):
        self.assertIn("Visa signal", J.render(J.analyse(PAD)))


if __name__ == "__main__":
    unittest.main()
