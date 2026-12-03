import os
import sys
import time
import unittest
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import pool  # noqa: E402


class PoolLimitsTest(unittest.TestCase):
    def test_workable_is_one_at_a_time_with_gap(self):
        p = pool.Pool(workers=4)
        g = p.gate(pool.host_key("https://apply.workable.com/api/v3/accounts/acme/jobs"))
        self.assertEqual(g.limit, 1)
        self.assertEqual(g.gap, 2.0)

    def test_gap_spaces_requests(self):
        g = pool._HostGate(1, gap=0.3)
        t = time.monotonic()
        for _ in range(3):
            with g:
                pass
        self.assertGreaterEqual(time.monotonic() - t, 0.55)

    def test_workday_tenant_has_gap(self):
        p = pool.Pool(workers=4)
        g = p.gate(pool.host_key("https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/x/jobs"))
        self.assertEqual(g.gap, 1.5)
        self.assertEqual(g.limit, 2)

    def test_other_hosts_have_no_gap(self):
        p = pool.Pool(workers=4)
        self.assertEqual(p.gate("greenhouse.io").gap, 0.0)
        self.assertEqual(p.gate("greenhouse.io").limit, 8)

    def test_workable_retries_more_on_429(self):
        calls = []

        def fake(url, data=None, headers=None, timeout=20):
            calls.append(url)
            if len(calls) < 5:
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", {"Retry-After": "0"}, None)
            return "ok"

        p = pool.Pool(workers=2, fetch=fake)
        p.gate("workable.com").gap = 0  # keep the test fast
        self.assertEqual(p.fetch("https://apply.workable.com/api/v3/accounts/acme/jobs"), "ok")
        self.assertEqual(len(calls), 5)

    def test_normal_host_gives_up_after_three_tries(self):
        def fake(url, data=None, headers=None, timeout=20):
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {"Retry-After": "0"}, None)

        p = pool.Pool(workers=2, fetch=fake)
        with self.assertRaises(urllib.error.HTTPError):
            p.fetch("https://boards-api.greenhouse.io/v1/boards/acme/jobs")


if __name__ == "__main__":
    unittest.main()
