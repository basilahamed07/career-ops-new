import datetime as dt
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import apify_keys as AK
import run_apify as RA


class ApifyKeysTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.state_file = os.path.join(self.tmp, "apify-key-state.json")

    def test_load_tokens_from_multiple_sources_and_dedupe(self):
        keys_file = os.path.join(self.tmp, "keys.txt")
        with open(keys_file, "w") as f:
            f.write("tok_b\ntok_c\n")
        env = {"APIFY_TOKENS": "tok_a, tok_b", "APIFY_KEYS_FILE": keys_file, "APIFY_TOKEN": "tok_a"}
        self.assertEqual(AK.load_tokens(env), ["tok_a", "tok_b", "tok_c"])

    def test_rotates_on_monthly_quota_and_resets_next_month(self):
        tokens = ["apify_api_secret_1111", "apify_api_secret_2222"]
        dec = dt.datetime(2026, 12, 15, 10, 0, tzinfo=dt.timezone.utc)
        seen_calls = []

        def fake_call(tok):
            seen_calls.append(tok)
            if tok == tokens[0]:
                raise urllib.error.HTTPError(
                    "https://api.apify.com", 402, "Payment Required", {},
                    io.BytesIO(b'{"error":{"type":"usage-hard-limit","message":"Monthly usage hard limit exceeded"}}'),
                )
            return [{"ok": True}]

        res, label = AK.call_with_rotation(fake_call, tokens=tokens, state_file=self.state_file, now=dec)
        self.assertEqual(res, [{"ok": True}])
        self.assertIn("key_2", label)
        self.assertEqual(seen_calls, tokens)

        # Raw secret tokens must never be stored in the state dict
        with open(self.state_file, encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn("apify_api_secret_1111", raw)
        self.assertNotIn("apify_api_secret_2222", raw)
        state = json.loads(raw)
        k1 = state["keys"][AK.key_id(tokens[0])]
        k2 = state["keys"][AK.key_id(tokens[1])]
        self.assertEqual(k1["status"], "exhausted")
        self.assertEqual(k1["exhausted_month"], "2026-12")
        self.assertEqual(k1["reset_at"], "2027-01-01T00:00:00Z")
        self.assertEqual(k2["status"], "active")
        self.assertEqual(k2["runs"], 1)

        # Same month: key_1 is skipped automatically
        pool_dec, _, _ = AK.available_tokens(tokens=tokens, state_file=self.state_file, now=dec)
        self.assertEqual([p[1] for p in pool_dec], [tokens[1]])

        # Next month (2027-01): key_1 resets automatically back to active
        jan = dt.datetime(2027, 1, 1, 0, 1, tzinfo=dt.timezone.utc)
        pool_jan, state_jan, _ = AK.available_tokens(tokens=tokens, state_file=self.state_file, now=jan)
        self.assertEqual([p[1] for p in pool_jan], tokens)
        self.assertEqual(state_jan["keys"][AK.key_id(tokens[0])]["status"], "active")
        self.assertIsNone(state_jan["keys"][AK.key_id(tokens[0])]["reset_at"])

    def test_rotates_on_429_rate_limit_and_expires_cooldown(self):
        tokens = ["tok_rate_1", "tok_rate_2"]
        t0 = dt.datetime(2026, 12, 4, 9, 0, tzinfo=dt.timezone.utc)

        def fake_call(tok):
            if tok == tokens[0]:
                raise urllib.error.HTTPError("https://api.apify.com", 429, "Too Many Requests", {}, io.BytesIO(b"rate limit"))
            return ["ok"]

        res, _ = AK.call_with_rotation(fake_call, tokens=tokens, state_file=self.state_file, now=t0)
        self.assertEqual(res, ["ok"])
        pool_now, _, _ = AK.available_tokens(tokens=tokens, state_file=self.state_file, now=t0 + dt.timedelta(minutes=5))
        self.assertEqual([p[1] for p in pool_now], [tokens[1]])
        pool_later, _, _ = AK.available_tokens(tokens=tokens, state_file=self.state_file, now=t0 + dt.timedelta(minutes=20))
        self.assertEqual([p[1] for p in pool_later], tokens)

    def test_run_apify_keyword_dedupe_and_budget_cap(self):
        kws = RA.dedupe_keywords(["Engineer", "designer", "engineer", " Designer ", ""])
        self.assertEqual(kws, ["Engineer", "designer"])
        p = {"per_keyword_runs": True, "start_fee_usd": 0.05}
        self.assertEqual(RA.select_kw_runs(p, ["a", "b", "c", "d", "e"], 0.11), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
