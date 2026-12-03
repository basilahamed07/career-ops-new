"""Offline tests for the big company list in scripts/scan_careers.py: registry lists, parallel reading,
per-host limits, time budget, the once-a-day _unknown read, optional reader modules. No network.

Run:  python -m unittest discover -s tests
"""
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
import types
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import scan_careers as S  # noqa: E402

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

TODAY = dt.date.today()
D1 = (TODAY - dt.timedelta(days=1)).isoformat()
ROLES = ["AI Engineer"]
KW = ["LLM"]


def gh_feed(slug, jobs):
    return json.dumps({"jobs": [
        {"title": t, "absolute_url": f"https://job-boards.greenhouse.io/{slug}/jobs/{i}",
         "location": {"name": loc}, "first_published": D1} for i, (t, loc) in enumerate(jobs)]})


def gh_url(slug):
    return f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"


class Fake:
    """Thread-safe fake network: fixtures by URL, counts calls, tracks how many run at once per host."""

    def __init__(self, fixtures, delay=0.0):
        self.fixtures, self.delay = fixtures, delay
        self.calls, self.active, self.max_active = [], {}, {}
        self.lock = threading.Lock()

    def __call__(self, url, data=None, headers=None, timeout=30):
        host = S.P.host_key(url)
        with self.lock:
            self.calls.append(url)
            self.active[host] = self.active.get(host, 0) + 1
            self.max_active[host] = max(self.max_active.get(host, 0), self.active[host])
        try:
            if self.delay:
                time.sleep(self.delay)
            if url not in self.fixtures:
                raise ValueError(f"no fixture for {url}")
            return self.fixtures[url]
        finally:
            with self.lock:
                self.active[host] -= 1


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.reg = os.path.join(self.tmp.name, "by-country")
        self.runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(self.reg)
        self._old = (S.REGISTRY_DIR, S.RUNS_DIR, S.FETCH, S.C.tracker_urls)
        S.REGISTRY_DIR, S.RUNS_DIR = self.reg, self.runs
        S.C.tracker_urls = lambda: set()

    def tearDown(self):
        S.REGISTRY_DIR, S.RUNS_DIR, S.FETCH, S.C.tracker_urls = self._old
        self.tmp.cleanup()

    def write_list(self, name, text):
        with open(os.path.join(self.reg, f"{name}.txt"), "w", encoding="utf-8") as f:
            f.write(text)

    def scan(self, comps, loc=None, **kw):
        with redirect_stdout(io.StringIO()):
            return S.scan(comps, "x", 3, ROLES, KW, loc or [], **kw)


class RegistryListTests(Base):
    def test_reads_country_and_unknown(self):
        self.write_list("germany", "# sorted 2026-11-25\n\nhttps://job-boards.greenhouse.io/acme\tAcme GmbH\n"
                                   "not-a-url\tBroken\nhttps://jobs.lever.co/leco\n")
        self.write_list("_unknown", "https://jobs.ashbyhq.com/ash\tAsh\n")
        rows, unknown = S.load_registry("germany")
        self.assertEqual([(r["company"], r["careers_url"]) for r in rows],
                         [("Acme GmbH", "https://job-boards.greenhouse.io/acme"), ("jobs.lever.co", "https://jobs.lever.co/leco")])
        self.assertTrue(all(r["registry"] for r in rows + unknown))
        self.assertEqual([r["company"] for r in unknown], ["Ash"])

    def test_missing_files_are_fine(self):
        self.assertEqual(S.load_registry("germany"), ([], []))
        S.REGISTRY_DIR = os.path.join(self.tmp.name, "does-not-exist")
        self.assertEqual(S.load_registry("germany"), ([], []))

    def test_bad_country_names_never_read_files(self):
        self.write_list("_unknown", "https://jobs.ashbyhq.com/ash\tAsh\n")
        for bad in ("../x", "_unknown", "", "a/b"):
            self.assertEqual(S.load_registry(bad), ([], []), bad)

    def test_dedupe_by_careers_url(self):
        mine = [{"company": "Acme", "country": "germany", "careers_url": "https://job-boards.greenhouse.io/acme"},
                {"company": "Acme again", "country": "any", "careers_url": "https://job-boards.greenhouse.io/acme/"},
                {"company": "NoUrl", "country": "germany", "careers_url": ""}]
        reg = [{"company": "ACME", "country": "germany", "careers_url": "https://Job-Boards.greenhouse.io/acme/",
                "registry": True},
               {"company": "Leco", "country": "germany", "careers_url": "https://jobs.lever.co/leco", "registry": True}]
        unk = [{"company": "Leco2", "country": "_unknown", "careers_url": "https://jobs.lever.co/leco", "registry": True},
               {"company": "Ash", "country": "_unknown", "careers_url": "https://jobs.ashbyhq.com/ash", "registry": True}]
        base, (reg2, unk2) = S.merge_rows(mine, reg, unk)
        self.assertEqual([r["company"] for r in base], ["Acme", "NoUrl"])
        self.assertEqual([r["company"] for r in reg2], ["Leco"])
        self.assertEqual([r["company"] for r in unk2], ["Ash"])

    def test_registry_switch(self):
        self.assertTrue(S.registry_enabled(True, {}))
        self.assertFalse(S.registry_enabled(True, {"SKIP_REGISTRY": "1"}))
        self.assertFalse(S.registry_enabled(False, {}))
        self.assertFalse(S.registry_enabled(None, {}))


class ParallelTests(Base):
    def test_unsupported_registry_row_is_skipped_but_watchlist_tries_generic(self):
        S.FETCH = Fake({"https://acme.example/careers": "<html>no jobs</html>"})
        comps = [{"company": "Mine", "country": "x", "careers_url": "https://acme.example/careers"},
                 {"company": "Reg", "country": "x", "careers_url": "https://other.example/jobs", "registry": True}]
        _, status, counts = self.scan(comps)
        self.assertIn("jsonld", status["Mine"])
        self.assertIn("skipped (system not supported yet)", status["Reg"])
        self.assertEqual(counts["companies_read"]["skipped"], 1)
        self.assertEqual(counts["companies_read"]["read"], 1)
        self.assertEqual(S.FETCH.calls, ["https://acme.example/careers"])

    def test_per_host_limit_and_parallel(self):
        fx = {gh_url(f"c{i}"): gh_feed(f"c{i}", [("AI Engineer", "Berlin")]) for i in range(12)}
        fake = S.FETCH = Fake(fx, delay=0.1)
        comps = [{"company": f"C{i}", "country": "x", "careers_url": f"https://job-boards.greenhouse.io/c{i}"}
                 for i in range(12)]
        jobs, status, _ = self.scan(comps, share=4, workers=12)  # greenhouse limit 8 // 4 = 2
        self.assertEqual(len(jobs), 12)
        self.assertEqual(fake.max_active["greenhouse.io"], 2)
        # results keep the company order even though they finish in any order
        self.assertEqual([j["url"].split("/")[3] for j in jobs], [f"c{i}" for i in range(12)])

    def test_fetch_is_restored_after_scan(self):
        fake = S.FETCH = Fake({})
        before = S.X.FETCH
        self.scan([{"company": "A", "country": "x", "careers_url": "https://job-boards.greenhouse.io/a"}])
        self.assertIs(S.FETCH, fake)
        self.assertIs(S.X.FETCH, before)

    def test_429_slows_host_and_retries(self):
        import urllib.error
        hits = []

        def flaky(url, data=None, headers=None, timeout=30):
            hits.append(url)
            if len(hits) == 1:
                raise urllib.error.HTTPError(url, 429, "slow down", {"Retry-After": "0"}, None)
            return gh_feed("a", [("AI Engineer", "Berlin")])

        S.FETCH = flaky
        jobs, status, _ = self.scan([{"company": "A", "country": "x",
                                      "careers_url": "https://job-boards.greenhouse.io/a"}])
        self.assertEqual(len(hits), 2)
        self.assertEqual(len(jobs), 1)
        self.assertIn("ok", status["A"])

    def test_unexpected_error_marks_company_failed_not_the_run(self):
        def boom(url, **k):
            if "bad" in url:
                raise KeyError("oops")
            return gh_feed("good", [("AI Engineer", "Berlin")])

        S.FETCH = boom
        jobs, status, counts = self.scan([
            {"company": "Bad", "country": "x", "careers_url": "https://job-boards.greenhouse.io/bad"},
            {"company": "Good", "country": "x", "careers_url": "https://job-boards.greenhouse.io/good"}])
        self.assertIn("failed (KeyError", status["Bad"])
        self.assertEqual(len(jobs), 1)
        self.assertEqual(counts["companies_read"]["failed"], 1)

    def test_time_budget_stops_cleanly(self):
        fx = {gh_url(f"c{i}"): gh_feed(f"c{i}", [("AI Engineer", "Berlin")]) for i in range(6)}
        S.FETCH = Fake(fx, delay=0.3)
        comps = [{"company": f"C{i}", "country": "x", "careers_url": f"https://job-boards.greenhouse.io/c{i}"}
                 for i in range(6)]
        t0 = time.monotonic()
        jobs, status, counts = self.scan(comps, budget_s=0.1, workers=1)
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertTrue(counts["budget_hit"])
        self.assertGreaterEqual(counts["companies_read"]["not_read"], 4)
        self.assertEqual(counts["companies_read"]["read"] + counts["companies_read"]["not_read"], 6)
        self.assertEqual(len(jobs), counts["companies_read"]["read"])
        self.assertTrue(any("time budget" in v for v in status.values()))

    def test_queued_companies_do_not_start_after_budget(self):
        fx = {gh_url(f"q{i}"): gh_feed(f"q{i}", [("AI Engineer", "Berlin")]) for i in range(6)}
        S.FETCH = fake = Fake(fx, delay=0.3)
        comps = [{"company": f"Q{i}", "country": "x", "careers_url": f"https://job-boards.greenhouse.io/q{i}"}
                 for i in range(6)]
        _, _, counts = self.scan(comps, budget_s=0.1, workers=1)  # pool queues 2 per worker
        self.assertEqual(len(fake.calls), 1)  # only the one already running when the budget ran out
        self.assertEqual(counts["companies_read"]["not_read"], 5)

    def test_zero_budget_reads_nothing(self):
        S.FETCH = Fake({})
        _, status, counts = self.scan(
            [{"company": "A", "country": "x", "careers_url": "https://job-boards.greenhouse.io/a"}], budget_s=0)
        self.assertEqual(counts["companies_read"]["not_read"], 1)
        self.assertEqual(S.FETCH.calls, [])


class UnknownOncePerDayTests(Base):
    UNK = [{"company": "U1", "country": "_unknown", "careers_url": "https://job-boards.greenhouse.io/u1", "registry": True},
           {"company": "U2", "country": "_unknown", "careers_url": "https://job-boards.greenhouse.io/u2", "registry": True},
           {"company": "U3", "country": "_unknown", "careers_url": "https://nothing.example/jobs", "registry": True}]

    def fixtures(self):
        return {gh_url("u1"): gh_feed("u1", [("AI Engineer", "Berlin"), ("Sales Lead", "Berlin")]),
                gh_url("u2"): gh_feed("u2", [("LLM Engineer", "Sydney"), ("AI Engineer", "Remote")])}

    def test_first_country_reads_others_reuse(self):
        fake = S.FETCH = Fake(self.fixtures())
        jobs_de, status, counts = self.scan([], ["Berlin"], unknown=self.UNK)
        self.assertEqual(sorted(j["location"] for j in jobs_de), ["Berlin", "Remote"])
        self.assertEqual(len(fake.calls), 2)
        self.assertFalse(counts["unknown"]["reused"])
        self.assertEqual(counts["unknown"]["read"], 2)
        self.assertEqual(counts["unknown"]["skipped"], 1)
        self.assertEqual(counts["wrong_role"], 1)
        self.assertIn("_unknown (registry)", status)
        cache = S.unknown_cache_path(TODAY)
        self.assertTrue(os.path.exists(cache))
        with open(cache, encoding="utf-8") as f:
            raw = json.load(f)
        self.assertEqual(len(raw["jobs"]), 3)  # role matches only, every location

        S.FETCH = Fake({})  # no network for the second country
        jobs_au, status, counts = self.scan([], ["Sydney"], unknown=self.UNK)
        self.assertEqual(S.FETCH.calls, [])
        self.assertTrue(counts["unknown"]["reused"])
        self.assertEqual(sorted(j["location"] for j in jobs_au), ["Remote", "Sydney"])
        self.assertIn("reused", status["_unknown (registry)"])

    def test_cache_from_other_roles_is_read_again(self):
        S.FETCH = Fake(self.fixtures())
        self.scan([], [], unknown=self.UNK)
        S.FETCH = fake = Fake(self.fixtures())
        with redirect_stdout(io.StringIO()):
            S.scan([], "x", 3, ["Sales Lead"], [], [], unknown=self.UNK)
        self.assertEqual(len(fake.calls), 2)

    def test_all_failed_is_not_cached(self):
        S.FETCH = Fake({})
        _, _, counts = self.scan([], [], unknown=self.UNK)
        self.assertEqual(counts["unknown"]["failed"], 2)
        self.assertFalse(os.path.exists(S.unknown_cache_path(TODAY)))

    def test_nothing_read_because_budget_used_up_is_not_cached(self):
        S.FETCH = fake = Fake(self.fixtures())
        pool = S.P.Pool(workers=2, fetch=fake)
        data, reused = S.unknown_jobs(pool, self.UNK, ROLES, KW, TODAY, deadline=time.monotonic() - 1)
        self.assertEqual(fake.calls, [])
        self.assertEqual(data["meta"]["not_read"], 2)
        self.assertFalse(os.path.exists(S.unknown_cache_path(TODAY)))  # the next country reads it

    @unittest.skipIf(fcntl is None, "no file locks on this system")
    def test_waits_for_lock_then_gives_up_at_budget(self):
        S.FETCH = fake = Fake(self.fixtures())
        lock = S.unknown_cache_path(TODAY) + ".lock"
        os.makedirs(os.path.dirname(lock), exist_ok=True)
        with open(lock, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)  # another country is reading _unknown
            _, status, counts = self.scan([], [], unknown=self.UNK, budget_s=0.6)
        self.assertEqual(fake.calls, [])
        self.assertIn("lock", status["_unknown (registry)"])
        self.assertTrue(counts["budget_hit"])

    @unittest.skipIf(fcntl is None, "no file locks on this system")
    def test_second_process_reuses_after_lock_released(self):
        S.FETCH = Fake(self.fixtures())
        lock = S.unknown_cache_path(TODAY) + ".lock"
        os.makedirs(os.path.dirname(lock), exist_ok=True)
        f = open(lock, "a+")
        fcntl.flock(f, fcntl.LOCK_EX)

        def other_country_finishes():
            time.sleep(0.3)
            S._save_json_atomic(S.unknown_cache_path(TODAY), {
                "meta": {"roles": ROLES, "keywords": KW, "companies": 3, "read": 2, "fetched": 4, "wrong_role": 1},
                "jobs": [{"title": "AI Engineer", "company": "U1", "location": "Berlin",
                          "url": "https://x/1", "posted_at": D1}]})
            fcntl.flock(f, fcntl.LOCK_UN)
            f.close()

        t = threading.Thread(target=other_country_finishes)
        t.start()
        jobs, _, counts = self.scan([], [], unknown=self.UNK, budget_s=10)
        t.join()
        self.assertEqual(S.FETCH.calls, [])
        self.assertTrue(counts["unknown"]["reused"])
        self.assertEqual([j["url"] for j in jobs], ["https://x/1"])


class OptionalModuleTests(Base):
    def setUp(self):
        super().setUp()
        self._snap = (list(S.MORE), dict(S.READERS), dict(S.CONFIDENCE))

    def tearDown(self):
        S.MORE[:] = self._snap[0]
        S.READERS.clear()
        S.READERS.update(self._snap[1])
        S.CONFIDENCE.clear()
        S.CONFIDENCE.update(self._snap[2])
        super().tearDown()

    def fake_module(self):
        m = types.ModuleType("ats_more_fake")
        m.FETCH = None

        def read_zz(info, company, roles):
            body = json.loads(m.FETCH(f"https://api.zz.example/{info['slug']}"))
            for t in body:
                yield S.job(t, company, "Berlin", f"https://zz.example/{info['slug']}/1", None, "", "", "careers:zz")

        def read_greenhouse(info, company, roles):  # must NOT replace the kit's own reader
            raise AssertionError("optional module took over greenhouse")

        rx = re.compile(r"^https?://([\w-]+)\.zz\.example", re.I)
        m.DETECTORS = [("zz", rx, lambda g: {"slug": g[0]}, "guess")]
        m.READERS = {"zz": read_zz, "greenhouse": read_greenhouse}
        m.CONFIDENCE = {"zz": "guess", "greenhouse": "html"}

        def detect_more(url):
            mm = rx.match(url)
            return ("zz", {"slug": mm.group(1)}) if mm else (None, None)

        m.detect_more = detect_more
        return m

    def test_missing_module_is_fine(self):
        self.assertEqual(S._load_optional(("no_such_module_zz123",)), [])

    def test_broken_module_is_skipped(self):
        d = tempfile.mkdtemp(dir=self.tmp.name)
        with open(os.path.join(d, "ats_broken_zz.py"), "w") as f:
            f.write("import no_such_dependency_zz123\n")
        sys.path.insert(0, d)
        try:
            err = io.StringIO()
            with mock.patch("sys.stderr", err):
                self.assertEqual(S._load_optional(("ats_broken_zz",)), [])
            self.assertIn("not loaded", err.getvalue())
        finally:
            sys.path.remove(d)

    def test_module_readers_merge_and_use_the_pool(self):
        m = self.fake_module()
        S.MORE.append(m)
        S.register_module(m)
        self.assertEqual(S.detect("https://acme.zz.example/careers")[0], "zz")
        self.assertEqual(S.detect("https://job-boards.greenhouse.io/acme")[0], "greenhouse")
        self.assertEqual(S.CONFIDENCE["greenhouse"], "api")
        self.assertEqual(S.CONFIDENCE["zz"], "guess")
        fake = S.FETCH = Fake({"https://api.zz.example/acme": json.dumps(["AI Engineer"]),
                               gh_url("g"): gh_feed("g", [("AI Engineer", "Berlin")])})
        jobs, status, _ = self.scan([
            {"company": "Acme", "country": "x", "careers_url": "https://acme.zz.example/careers", "registry": True},
            {"company": "G", "country": "x", "careers_url": "https://job-boards.greenhouse.io/g"}])
        self.assertEqual(len(jobs), 2)
        self.assertIn("zz: ok (1 matching) [guess", status["Acme"])
        self.assertIn("https://api.zz.example/acme", fake.calls)  # went through FETCH routed by the pool
        self.assertIsNone(m.FETCH)  # restored after the scan


class MainTests(Base):
    def test_main_with_registry_and_skip_env(self):
        self.write_list("germany", "https://job-boards.greenhouse.io/reg\tReg Co\n")
        self.write_list("_unknown", "https://job-boards.greenhouse.io/unk\tUnk Co\n")
        S.FETCH = Fake({gh_url("reg"): gh_feed("reg", [("AI Engineer", "Berlin")]),
                        gh_url("unk"): gh_feed("unk", [("AI Engineer", "Remote")]),
                        gh_url("mine"): gh_feed("mine", [("AI Engineer", "Munich")])})
        saved = {}

        def save_run(name, meta, jobs):
            saved.update(name=name, meta=meta, jobs=jobs)
            return name

        mine = [{"company": "Mine", "country": "germany", "careers_url": "https://job-boards.greenhouse.io/mine"},
                {"company": "Mine dup", "country": "germany", "careers_url": "https://job-boards.greenhouse.io/reg"}]
        with mock.patch.object(S, "load_companies", lambda include_all=False: mine), \
                mock.patch.object(S.C, "save_run", save_run), \
                mock.patch.object(S.C, "target_roles", lambda: ROLES), \
                mock.patch.object(S.C, "title_keywords", lambda: KW), \
                mock.patch.dict(os.environ, {"CAREERS_SCAN_MINUTES": "5"}, clear=False), \
                redirect_stdout(io.StringIO()) as out:
            os.environ.pop("SKIP_REGISTRY", None)
            with mock.patch.object(sys, "argv", ["scan_careers.py", "--country", "germany", "--registry",
                                                 "--all-locations", "--days", "3", "--share", "2"]):
                S.main()
            self.assertEqual(sorted(j["company"] for j in saved["jobs"]), ["Mine", "Mine dup", "Unk Co"])
            self.assertIn("Companies: read 2", out.getvalue())
            self.assertIn("summary", saved["meta"])
            self.assertFalse(saved["meta"]["unknown"]["reused"])

            os.environ["SKIP_REGISTRY"] = "1"
            with mock.patch.object(sys, "argv", ["scan_careers.py", "--country", "germany", "--registry",
                                                 "--all-locations", "--days", "3"]):
                S.main()
            self.assertEqual(sorted(j["company"] for j in saved["jobs"]), ["Mine", "Mine dup"])
            self.assertNotIn("unknown", saved["meta"])
            self.assertIn("SKIP_REGISTRY", out.getvalue())


if __name__ == "__main__":
    unittest.main()


class SessionGateTests(unittest.TestCase):
    """ats_more readers that keep a cookie session (Cornerstone, SuccessFactors classic) obey the per-host limit."""

    def test_session_request_goes_through_gate(self):
        import contextlib
        import ats_more as A
        entered = []

        @contextlib.contextmanager
        def gate(url):
            entered.append(url)
            yield

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b"ok"

        s = A._Session()
        s.opener = types.SimpleNamespace(open=lambda req, timeout=30: Resp())
        old, A.GATE = A.GATE, gate
        try:
            self.assertEqual(s.request("https://acme.csod.com/ux/ats/careersite/1/home"), "ok")
        finally:
            A.GATE = old
        self.assertEqual(entered, ["https://acme.csod.com/ux/ats/careersite/1/home"])

    def test_scan_sets_and_restores_gate(self):
        import ats_more as A
        if A not in S.MORE:
            self.skipTest("ats_more not loaded")
        pool = S.P.Pool(workers=1, share=1)
        before = A.GATE
        with S._routed(lambda *a, **k: "", lambda url: pool.gate(S.P.host_key(url))):
            self.assertIsNotNone(A.GATE)
            with A.GATE("https://acme.csod.com/x"):
                pass
        self.assertIs(A.GATE, before)
