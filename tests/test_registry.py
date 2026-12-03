"""Offline tests for the company registry: scripts/places.py, import_registry.py, sort_registry.py.

Run:  python -m unittest discover -s tests
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import import_registry as IR  # noqa: E402
import places as P  # noqa: E402
import pool as PL  # noqa: E402
import sort_registry as SR  # noqa: E402

M = P.load()


def jload(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def wtext(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def iso(loc):
    return sorted(M.countries(loc))


class PlacesTest(unittest.TestCase):
    def test_spec_examples(self):
        self.assertEqual(iso("Berlin"), ["DE"])
        self.assertEqual(iso("Remote"), [])
        self.assertEqual(iso(""), [])
        self.assertEqual(iso("London; Singapore"), ["GB", "SG"])
        self.assertEqual(iso("London, ON"), ["CA"])
        self.assertEqual(iso("Cambridge, MA"), ["US"])
        self.assertEqual(iso("Birmingham, AL"), ["US"])
        self.assertEqual(iso("Reading, PA"), ["US"])
        self.assertEqual(iso("London"), ["GB"])
        self.assertEqual(iso("São Paulo, Brazil"), ["BR"])
        self.assertEqual(iso("Remote - Canada"), ["CA"])
        self.assertEqual(iso("Remote, Germany"), ["DE"])

    def test_codes_settled_by_city(self):
        self.assertEqual(iso("Toronto, CA"), ["CA"])
        self.assertEqual(iso("San Francisco, CA"), ["US"])
        self.assertEqual(iso("Berlin, DE"), ["DE"])
        self.assertEqual(iso("Bangalore, IN"), ["IN"])
        self.assertEqual(iso("Perth, WA"), ["AU"])
        self.assertEqual(iso("Seattle, WA"), ["US"])
        self.assertEqual(iso("Amsterdam, NL"), ["NL"])

    def test_no_country(self):
        for loc in ("Anywhere", "Remote - Europe", "EMEA", "Latin America", "North America", "Multiple Locations"):
            self.assertEqual(iso(loc), [], loc)

    def test_misc(self):
        self.assertEqual(iso("Remote (US)"), ["US"])
        self.assertEqual(iso("Remote in USA"), ["US"])
        self.assertEqual(iso("New York, NY / Remote"), ["US"])
        self.assertEqual(iso("Atlanta, Georgia"), ["US"])
        self.assertEqual(iso("Bengaluru, Karnataka, India"), ["IN"])
        self.assertEqual(iso("Sydney, NSW, Australia"), ["AU"])
        self.assertEqual(iso("Dubai, UAE"), ["AE"])
        self.assertEqual(iso("Remote (Canada or US)"), ["CA", "US"])
        self.assertEqual(iso("Melbourne, Victoria"), ["AU"])

    def test_kit_mapping_from_country_files(self):
        self.assertEqual(M.kit_country("DE"), "germany")
        self.assertEqual(M.kit_country("GB"), "uk")
        self.assertEqual(M.kit_country("US"), "usa")
        self.assertIsNone(M.kit_country("BR"))

    def test_shipped_file_matches_build(self):
        with open(P.PLACES_FILE, encoding="utf-8") as f:
            shipped = json.load(f)
        built = P.build()
        self.assertEqual(shipped["kit"], built["kit"])
        self.assertEqual(len(shipped["cities"]), len(built["cities"]))


# ── import ───────────────────────────────────────────────────────────────
ROWS = {
    "greenhouse/a.ndjson": [
        {"ats": "greenhouse", "region": "us", "board": "acme", "careers_url": "https://job-boards.greenhouse.io/acme",
         "name": "Acme", "website": "acme.com", "source": "community", "contribution": "x", "added": "2026-11-08"},
        {"ats": "greenhouse", "region": "us", "board": "gone", "careers_url": "https://job-boards.greenhouse.io/gone",
         "name": "Gone", "source": "community", "contribution": "x", "added": "2026-11-08", "retired": True,
         "retired_reason": "policy"},
    ],
    "join/b.ndjson": [
        {"ats": "join", "board": "beta", "careers_url": "https://join.com/companies/beta", "name": "Beta",
         "source": "ats-directory", "contribution": "y", "added": "2026-11-10"},
    ],
}


def write_src(root, rows):
    for rel, items in rows.items():
        p = os.path.join(root, "employers", "boards", rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            for r in items:
                f.write(json.dumps(r) + "\n")
            f.write("\nnot json\n")  # a bad line is skipped


class ImportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "src")
        write_src(self.src, ROWS)
        self.out = os.path.join(self.tmp, "reg", "companies.jsonl")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _import(self):
        import scan_careers as S
        rows, stats = IR.merge(IR.load_companies(self.out), IR.read_rows(self.src), S.detect)
        IR.save_companies(rows, self.out)
        IR.write_attribution("abc1234", rows, os.path.join(os.path.dirname(self.out), "ATTRIBUTION.md"))
        return rows, stats

    def test_fields_retired_and_readable(self):
        rows, stats = self._import()
        by = {r["careers_url"]: r for r in IR.load_companies(self.out)}
        self.assertEqual(stats["retired"], 1)
        self.assertNotIn("https://job-boards.greenhouse.io/gone", by)
        acme = by["https://job-boards.greenhouse.io/acme"]
        self.assertEqual(set(acme), {"name", "ats", "careers_url", "website", "source", "added", "readable"})
        self.assertEqual(acme["website"], "acme.com")
        self.assertTrue(acme["readable"])
        self.assertTrue(by["https://join.com/companies/beta"]["readable"])  # JOIN has a reader (ats_more2)
        import scan_careers as S
        odd = IR.clean_row({"careers_url": "https://gamma.example-unsupported-ats.test/jobs", "name": "Gamma"},
                           S.detect)
        self.assertFalse(odd["readable"])
        with open(os.path.join(os.path.dirname(self.out), "ATTRIBUTION.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("Employer list from career-ops (github.com/career-ops-hq/career-ops), CC BY 4.0", text)
        self.assertIn("abc1234", text)

    def test_rerun_adds_and_keeps(self):
        self._import()
        ROWS2 = {"lever/c.ndjson": [{"ats": "lever", "region": "us", "board": "gamma",
                                     "careers_url": "https://jobs.lever.co/gamma", "name": "Gamma",
                                     "source": "community", "contribution": "z", "added": "2026-11-20"}]}
        shutil.rmtree(self.src)
        write_src(self.src, ROWS2)
        rows, stats = self._import()
        urls = {r["careers_url"] for r in rows}
        self.assertIn("https://jobs.lever.co/gamma", urls)
        self.assertIn("https://job-boards.greenhouse.io/acme", urls)  # kept although not in the new source
        self.assertEqual(stats["added"], 1)
        self.assertEqual(stats["kept_old"], 2)

    def test_local_commit_from_git_files(self):
        g = os.path.join(self.src, ".git", "refs", "heads")
        os.makedirs(g)
        wtext(os.path.join(self.src, ".git", "HEAD"), "ref: refs/heads/main\n")
        wtext(os.path.join(g, "main"), "0a5af57deadbeef\n")
        self.assertEqual(IR._local_commit(self.src), "0a5af57deadbeef")


# ── sort ─────────────────────────────────────────────────────────────────
JOBS = {
    "https://x/berlin": ["Berlin"],
    "https://x/remote": ["Remote"],
    "https://x/empty": [""],
    "https://x/lonsg": ["London; Singapore"],
    "https://x/londonon": ["London, ON"],
    "https://x/cambridge": ["Cambridge, MA"],
    "https://x/saopaulo": ["São Paulo, Brazil"],
    "https://x/remoteca": ["Remote - Canada"],
    "https://x/mixed": ["Remote", "Munich, Germany"],
    "https://x/zero": [],
}


def fake_detect(url):
    if url.startswith("https://x/") or url.startswith("https://y/"):
        return "fake", {"url": url}
    return None, None


class Reader:
    def __init__(self, jobs, fail=(), delay=0.0):
        self.jobs, self.fail, self.delay, self.calls = jobs, set(fail), delay, []
        self.lock = threading.Lock()

    def __call__(self, info, company, kw):
        with self.lock:
            self.calls.append(info["url"])
        if self.delay:
            time.sleep(self.delay)
        if info["url"] in self.fail:
            raise urllib.error.URLError("boom")
        for loc in self.jobs.get(info["url"], []):
            yield {"title": "Engineer", "company": company, "location": loc, "url": info["url"] + "/1"}


def write_companies(reg, urls, extra=()):
    os.makedirs(reg, exist_ok=True)
    rows = [{"name": u.rsplit("/", 1)[1].title(), "ats": "fake", "careers_url": u, "website": "", "source": "t",
             "added": "2026-11-01", "readable": True} for u in urls]
    rows += list(extra)
    IR.save_companies(rows, os.path.join(reg, "companies.jsonl"))


def read_list(reg, name):
    p = os.path.join(reg, "by-country", f"{name}.txt")
    with open(p, encoding="utf-8") as f:
        return [l.rstrip("\n").split("\t") for l in f if l.strip() and not l.startswith("#")]


class SortTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.reg = os.path.join(self.tmp, "registry")
        self.old = (SR.DETECT, SR.READERS)
        SR.DETECT = fake_detect

    def tearDown(self):
        SR.DETECT, SR.READERS = self.old
        shutil.rmtree(self.tmp)

    def run_sort(self, reader, **kw):
        SR.READERS = {"fake": reader}
        kw.setdefault("all_", True)
        return SR.run(reg_dir=self.reg, matcher=M, out=lambda *_: None, **kw)

    def urls_in(self, name):
        return sorted(r[0] for r in read_list(self.reg, name))

    def test_lists(self):
        join = {"ats": "join", "name": "Joiny", "careers_url": "https://join.com/companies/j", "website": "",
                "source": "t", "added": "", "readable": False}
        write_companies(self.reg, JOBS, extra=[join])
        st = self.run_sort(Reader(JOBS))
        self.assertEqual(self.urls_in("germany"), ["https://x/berlin", "https://x/mixed"])
        self.assertEqual(self.urls_in("_unknown"), ["https://x/empty", "https://x/remote"])
        self.assertEqual(self.urls_in("uk"), ["https://x/lonsg"])
        self.assertEqual(self.urls_in("singapore"), ["https://x/lonsg"])
        self.assertEqual(self.urls_in("canada"), ["https://x/londonon", "https://x/remoteca"])
        self.assertEqual(self.urls_in("usa"), ["https://x/cambridge"])
        self.assertEqual(read_list(self.reg, "_other"), [["https://x/saopaulo", "Saopaulo", "BR"]])
        self.assertEqual(self.urls_in("_dormant"), ["https://x/zero"])
        self.assertEqual(self.urls_in("france"), [])  # every kit country gets a file, even empty
        self.assertEqual(st["skipped_not_readable"], {"join": 1})
        self.assertEqual(st["read_ok"], 9)
        self.assertEqual(st["dormant"], 1)
        saved = jload(os.path.join(self.reg, "sort-status.json"))
        self.assertEqual(saved["lists"]["germany"], 2)

    def test_failed_fetch_keeps_old_lists(self):
        write_companies(self.reg, ["https://x/berlin", "https://x/remote"])
        self.run_sort(Reader(JOBS))
        self.assertEqual(self.urls_in("germany"), ["https://x/berlin"])
        st = self.run_sort(Reader(JOBS, fail={"https://x/berlin"}))
        self.assertEqual(st["failed"], 1)
        self.assertEqual(self.urls_in("germany"), ["https://x/berlin"])
        state = jload(os.path.join(self.reg, "sort-state.json"))
        self.assertTrue(state["https://x/berlin"]["failed"])
        self.assertIn("boom", state["https://x/berlin"]["error"])

    def test_never_sorted_failure_not_listed(self):
        write_companies(self.reg, ["https://x/berlin"])
        self.run_sort(Reader(JOBS, fail={"https://x/berlin"}))
        self.assertEqual(self.urls_in("germany"), [])

    def test_rolling_seventh_oldest_first(self):
        urls = [f"https://y/c{i:02d}" for i in range(14)]
        write_companies(self.reg, urls)
        jobs = {u: ["Berlin"] for u in urls}
        seen = []
        for night in range(7):
            r = Reader(jobs)
            st = self.run_sort(r, all_=False)
            self.assertEqual(st["picked"], 2)
            self.assertEqual(len(r.calls), 2)
            seen += r.calls
        self.assertEqual(sorted(seen), urls)  # every company once in 7 nights
        r = Reader(jobs)
        self.run_sort(r, all_=False)
        self.assertEqual(sorted(r.calls), sorted(seen[:2]))  # night 8: the oldest again

    def test_time_budget_stops_and_resumes(self):
        urls = [f"https://y/c{i:02d}" for i in range(8)]
        write_companies(self.reg, urls)
        jobs = {u: ["Paris"] for u in urls}
        r = Reader(jobs, delay=0.1)
        st = self.run_sort(r, budget_s=0.25, pool=PL.Pool(workers=1, budget_s=0.25))
        self.assertTrue(st["budget_hit"])
        self.assertGreater(st["not_started"], 0)
        first = set(r.calls)
        self.assertLess(len(first), 8)
        state = jload(os.path.join(self.reg, "sort-state.json"))
        self.assertEqual(set(state), first)  # progress saved, untouched ones not marked
        r2 = Reader(jobs)
        self.run_sort(r2, all_=False, fraction=1, limit=8 - len(first))
        self.assertEqual(set(r2.calls), set(urls) - first)  # next night starts with the ones not read
        self.assertEqual(len(self.urls_in("france")), 8)

    def test_zero_budget_means_no_limit(self):
        write_companies(self.reg, ["https://x/berlin", "https://x/remote"])
        r = Reader(JOBS)
        st = self.run_sort(r, budget_s=0)
        self.assertFalse(st["budget_hit"])
        self.assertEqual(len(r.calls), 2)

    def test_real_reader_goes_through_pool(self):
        """detect + READERS from scan_careers; HTTP goes through Pool.fetch."""
        SR.DETECT, SR.READERS = None, None
        url = "https://job-boards.greenhouse.io/acme"
        write_companies(self.reg, [], extra=[{"name": "Acme", "ats": "greenhouse", "careers_url": url,
                                             "website": "", "source": "t", "added": "", "readable": True}])
        calls = []

        def fake_http(u, data=None, headers=None, timeout=30):
            calls.append(u)
            return json.dumps({"jobs": [{"title": "ML Engineer", "location": {"name": "Zurich, Switzerland"},
                                         "absolute_url": url + "/jobs/1"}]})
        import scan_careers as S
        before = S.FETCH
        SR.run(reg_dir=self.reg, matcher=M, out=lambda *_: None, all_=True, pool=PL.Pool(workers=2, fetch=fake_http))
        self.assertEqual(S.FETCH, before)  # restored
        self.assertTrue(calls and "boards-api.greenhouse.io/v1/boards/acme" in calls[0])
        self.assertEqual(self.urls_in("switzerland"), [url])

    def test_lock(self):
        lock = os.path.join(self.tmp, ".sort.lock")
        with SR.sort_lock(lock) as a:
            self.assertTrue(a)
            with SR.sort_lock(lock) as b:
                self.assertFalse(b)
        with SR.sort_lock(lock) as c:
            self.assertTrue(c)

    def test_rebuild_lists_without_reading(self):
        write_companies(self.reg, ["https://x/saopaulo"])
        self.run_sort(Reader(JOBS))
        os.remove(os.path.join(self.reg, "by-country", "_other.txt"))
        lists = SR.rebuild_lists(self.reg, matcher=M)
        self.assertEqual(len(lists["_other"]), 1)
        self.assertTrue(os.path.exists(os.path.join(self.reg, "by-country", "_other.txt")))


if __name__ == "__main__":
    unittest.main()
