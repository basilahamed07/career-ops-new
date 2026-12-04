"""Offline tests: Applied / Not interested buttons, hidden applied jobs, the 'last 7 days' page, the tracker pills."""
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from werkzeug.security import generate_password_hash as _gen_hash

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build_site as S  # noqa: E402
import common as C  # noqa: E402
import tracker as T  # noqa: E402
from webapp import track as TR  # noqa: E402
from webapp import users as U  # noqa: E402
from webapp.app import create_app  # noqa: E402
from webapp.cvjobs import CVJobs  # noqa: E402

ORIGIN = {"Origin": "http://localhost"}
TODAY = dt.date.today()


def day(n):
    return (TODAY - dt.timedelta(days=n)).isoformat()


def job(n, bucket="apply", score=4.0, **k):
    return dict({"title": f"Role {n}", "company": f"Co{n}", "url": f"https://x.com/jobs/{n}", "bucket": bucket,
                 "score": score}, **k)


def write_report(kit, date, country, jobs):
    d = os.path.join(kit, "reports", "daily")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{date}-{country}.json"), "w") as f:
        json.dump({"country": country, "date": date, "jobs": jobs}, f)


def wait_idle(rb):
    for _ in range(600):
        if rb.idle():
            return
        time.sleep(0.005)
    raise AssertionError("rebuild did not finish")


class SiteBase(unittest.TestCase):
    """Point the scripts at a throw-away kit folder."""

    def setUp(self):
        self.kit = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.kit, True)
        old = (C.ROOT, T.FILE, T.HIST)
        C.ROOT = self.kit
        T.FILE = os.path.join(self.kit, "data", "tracker.md")
        T.HIST = os.path.join(self.kit, "data", "tracker-history.jsonl")
        self.addCleanup(lambda: (setattr(C, "ROOT", old[0]), setattr(T, "FILE", old[1]), setattr(T, "HIST", old[2])))


class HiddenTests(SiteBase):
    def test_applied_and_skipped_hidden_in_today(self):
        write_report(self.kit, day(0), "singapore", [job(1), job(2), job(3), job(4)])
        T.track("https://x.com/jobs/1", "applied", job(1), root=self.kit)
        T.track("https://x.com/jobs/2?utm_source=a", "skipped", job(2), root=self.kit)
        T.track("https://x.com/jobs/3", "shortlisted", job(3), root=self.kit)
        out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, out, True)
        sys.argv = ["build_site.py", "--out", out]
        S.main()
        today_html = open(os.path.join(out, "today.html"), encoding="utf-8").read()
        self.assertNotIn("Role 1<", today_html)
        self.assertNotIn("Role 2<", today_html)
        self.assertIn("Role 3<", today_html)
        self.assertIn("Role 4<", today_html)
        self.assertIn('data-status="applied"', today_html)
        hidden = json.load(open(os.path.join(out, "applied.json")))["hidden"]
        self.assertEqual(sorted(hidden.values()), ["applied", "skipped"])
        self.assertIn("2 jobs waiting in All Jobs", today_html)   # jobs 3 and 4
        self.assertIn('href="all.html"', today_html)
        self.assertTrue(os.path.exists(os.path.join(out, "week.html")))

    def test_card_has_data_and_escapes(self):
        h = S.job_card(job(1, title='<b onclick="x">'), "uae")
        self.assertNotIn("<b onclick", h)
        self.assertIn('data-country="uae"', h)
        self.assertIn('data-key="https://x.com/jobs/1"', h)


class WeekTests(SiteBase):
    def test_merge_dedupe_exclusion_and_window(self):
        write_report(self.kit, day(0), "uae", [job(1, "maybe", 3.1), job(2, "apply", 4.5), job(9, "low", 2.0)])
        write_report(self.kit, day(2), "singapore", [job(2, "apply", 4.0), job(3, "apply", 4.2),
                                                     job(1, "maybe", 3.0, url="https://www.x.com/jobs/1/?utm_source=z")])
        write_report(self.kit, day(7), "uae", [job(50)])        # too old
        write_report(self.kit, day(6), "uae", [job(60)])        # still inside
        groups = S.week_jobs(hidden={T.norm_url("https://x.com/jobs/3")})
        self.assertEqual([d for d, _ in groups], [day(0), day(6)])
        today_jobs = dict(groups)[day(0)]
        self.assertEqual([j["title"] for j in today_jobs], ["Role 2", "Role 1", "Role 9"])  # apply, maybe, low
        titles = [j["title"] for _, g in groups for j in g]
        self.assertEqual(titles.count("Role 2"), 1)            # de-duplicated, newest day wins
        self.assertEqual(titles.count("Role 1"), 1)
        self.assertNotIn("Role 3", titles)                     # applied: excluded
        self.assertNotIn("Role 50", titles)
        self.assertEqual(today_jobs[0]["country"], "uae")

    def test_week_page_renders_and_in_nav(self):
        write_report(self.kit, day(1), "uae", [job(1, title="<i>x</i>")])
        h = S.build_week(set())
        self.assertIn(day(1), h)
        self.assertNotIn("<i>x</i>", h)
        self.assertIn("Last 7 days", h)
        self.assertIn('href="all.html"', h)
        self.assertIn("Apply</span>", h)
        self.assertIn("Nothing waiting", S.build_week({T.norm_url("https://x.com/jobs/1")}))


class TrackerPageTests(SiteBase):
    def test_pills_and_summary(self):
        T.track("https://x.com/a", "applied", {"company": "A", "title": "t"}, root=self.kit)
        T.track("https://x.com/b", "interview", {"company": "B", "title": "t"}, root=self.kit)
        T.track("https://x.com/c", "rejected", {"company": "C", "title": "t"}, root=self.kit)
        h = S.build_tracker()
        self.assertIn("pill s-applied", h)
        self.assertIn("<span>Interviews</span><b>1</b>", h)
        self.assertIn("<span>Rejected</span><b>1</b>", h)
        self.assertIn("<span>Applied this week</span><b>1</b>", h)
        self.assertIn('data-st="shortlisted"', h)

    def test_home_dashboard_and_shortlisted_spotlight(self):
        write_report(self.kit, day(0), "singapore", [job(1)])
        T.track("https://x.com/jobs/a", "applied", {"company": "Alpha", "title": "AI Eng"}, root=self.kit)
        T.track("https://x.com/jobs/b", "interview", {"company": "BetaCo", "title": "LLM Eng"}, root=self.kit)
        T.track("https://x.com/jobs/c", "rejected", {"company": "Gamma", "title": "ML Eng"}, root=self.kit)
        os.makedirs(os.path.join(self.kit, "data", "google"), exist_ok=True)
        with open(os.path.join(self.kit, "data", "google", "imap.json"), "w") as f:
            json.dump({"email": "u@gmail.com", "app_password": "abcd"}, f)
        with open(os.path.join(self.kit, "data", "google", "last-scan.json"), "w") as f:
            json.dump({"time": "2026-11-30T11:00:00+00:00", "changes": [
                {"company": "BetaCo", "to": "interview", "sentiment": "positive", "date": "2026-11-30"}
            ]}, f)
        idx = S.build_dashboard_page(set())
        self.assertIn("Positive / Shortlisted", idx)
        self.assertIn("BetaCo", idx)
        self.assertIn("LLM Eng", idx)
        self.assertIn("Gmail Auto-Sync", idx)
        self.assertIn("Latest Gmail Updates", idx)


class TrackFunctionTests(SiteBase):
    def test_adds_missing_updates_and_logs(self):
        r = T.track("https://x.com/jobs/1", "applied", job(1, country="uae"), root=self.kit)
        self.assertEqual((r["status"], r["company"], r["country"], r["score"]), ("applied", "Co1", "uae", "4.0"))
        T.track("https://x.com/jobs/1/", "new", root=self.kit)
        rows = T.load(os.path.join(self.kit, "data", "tracker.md"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "new")
        hist = open(os.path.join(self.kit, "data", "tracker-history.jsonl")).read()
        self.assertIn("new → applied", hist)
        self.assertIn("applied → new", hist)


class ApiTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(U, "generate_password_hash",
                              lambda pw, method="pbkdf2:sha256:1": _gen_hash(pw, method=method))
        p.start()
        self.addCleanup(p.stop)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.users = os.path.join(self.tmp, "users.json")
        os.environ["JOBFINDER_SECRET"] = "test-secret"
        self.kits, self.sites = {}, {}
        for name in ("alice", "her"):
            kit = os.path.join(self.tmp, "kit-" + name)
            site = os.path.join(kit, "site")
            os.makedirs(site)
            os.makedirs(os.path.join(kit, "data"))
            U.add_user(name, name + "007", kit, site, "user", self.users)
            self.kits[name], self.sites[name] = kit, site
        self.built = []
        self.rebuilder = TR.SiteRebuilder(runner=lambda k, s: self.built.append((k, s)))
        app = create_app(self.users, CVJobs(runner=lambda *a, **k: (0, "")), rebuilder=self.rebuilder)
        app.testing = True
        self.c = app.test_client()

    def login(self, name="alice"):
        r = self.c.post("/login", data={"name": name, "password": name + "007"}, headers=ORIGIN)
        self.assertEqual(r.status_code, 302)

    def post(self, data, headers=ORIGIN):
        return self.c.post("/api/track", json=data, headers=headers)

    def test_login_required(self):
        r = self.post({"url": "https://x.com/1", "status": "applied"})
        self.assertEqual(r.status_code, 401)
        self.assertFalse(os.path.exists(os.path.join(self.kits["alice"], "data", "tracker.md")))

    def test_origin_checked(self):
        self.login()
        r = self.post({"url": "https://x.com/1", "status": "applied"}, headers={"Origin": "http://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_bad_input_rejected(self):
        self.login()
        for bad in ({"url": "https://x.com/1", "status": "offer"}, {"url": "https://x.com/1", "status": "bogus"},
                    {"url": "javascript:alert(1)", "status": "applied"}, {"url": "ftp://x.com/1", "status": "applied"},
                    {"url": 5, "status": "applied"}, {"status": "applied"}, ["x"]):
            self.assertEqual(self.post(bad).status_code, 400, bad)
        self.assertEqual(self.c.post("/api/track", data="nope", headers=ORIGIN).status_code, 400)
        self.assertFalse(os.path.exists(os.path.join(self.kits["alice"], "data", "tracker.md")))

    def test_applied_writes_own_kit_only_then_undo(self):
        self.login("alice")
        body = {"url": "https://x.com/jobs/7?utm_source=a", "status": "applied", "title": "ML Eng | X",
                "company": "Acme", "country": "uae", "score": "4.1"}
        r = self.post(body)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["status"], "applied")
        rows = T.load(os.path.join(self.kits["alice"], "data", "tracker.md"))
        self.assertEqual([(x["company"], x["status"], x["score"], x["country"]) for x in rows],
                         [("Acme", "applied", "4.1", "uae")])
        self.assertFalse(os.path.exists(os.path.join(self.kits["her"], "data", "tracker.md")))
        applied = json.load(open(os.path.join(self.sites["alice"], "applied.json")))["hidden"]
        self.assertEqual(applied, {"https://x.com/jobs/7": "applied"})
        wait_idle(self.rebuilder)
        self.assertEqual(self.built[0], (self.kits["alice"], self.sites["alice"]))
        # undo
        r = self.post({"url": "https://x.com/jobs/7", "status": "new"})
        self.assertEqual(r.status_code, 200)
        rows = T.load(os.path.join(self.kits["alice"], "data", "tracker.md"))
        self.assertEqual([x["status"] for x in rows], ["new"])
        self.assertEqual(json.load(open(os.path.join(self.sites["alice"], "applied.json")))["hidden"], {})
        hist = open(os.path.join(self.kits["alice"], "data", "tracker-history.jsonl")).read()
        self.assertIn("new → applied", hist)
        self.assertIn("applied → new", hist)

    def test_not_interested_is_skipped(self):
        self.login("her")
        self.assertEqual(self.post({"url": "https://x.com/jobs/8", "status": "skipped", "company": "Z"}).status_code, 200)
        rows = T.load(os.path.join(self.kits["her"], "data", "tracker.md"))
        self.assertEqual(rows[0]["status"], "skipped")
        self.assertFalse(os.path.exists(os.path.join(self.kits["alice"], "data", "tracker.md")))


class RebuilderTests(unittest.TestCase):
    def test_no_two_builds_at_once_and_requests_merge(self):
        active, peak, calls = [0], [0], []
        started, gate = threading.Event(), threading.Event()

        def runner(k, s):
            active[0] += 1
            peak[0] = max(peak[0], active[0])
            calls.append(1)
            started.set()
            gate.wait(2)
            active[0] -= 1

        rb = TR.SiteRebuilder(runner=runner)
        rb.request("/k", "/s")
        self.assertTrue(started.wait(2))
        for _ in range(4):
            rb.request("/k", "/s")
        gate.set()
        wait_idle(rb)
        self.assertEqual(peak[0], 1)
        self.assertEqual(len(calls), 2)   # the running one + one merged follow-up

    def test_failing_build_does_not_stick(self):
        def boom(k, s):
            raise RuntimeError("x")
        rb = TR.SiteRebuilder(runner=boom)
        rb.request("/k", "/s")
        wait_idle(rb)
        self.assertTrue(rb.idle())


if __name__ == "__main__":
    unittest.main()


class ReviewFixTests(SiteBase):
    def tf(self):
        return os.path.join(self.kit, "data", "tracker.md")

    def test_same_job_other_link_saves_clicked_url(self):
        T.track("https://a.com/1", "new", {"company": "Acme", "title": "ML Eng"}, root=self.kit)
        r = T.track("https://b.com/other", "applied", {"company": "Acme", "title": "ML Eng"}, root=self.kit)
        self.assertTrue(r["created"])
        self.assertEqual(r["previous"], "new")
        rows = T.load(self.tf())
        self.assertEqual({x["url"]: x["status"] for x in rows},
                         {"https://a.com/1": "applied", "https://b.com/other": "applied"})
        self.assertIn("https://b.com/other", open(self.tf()).read())   # what tracker_urls() scans
        self.assertEqual(S.hidden_keys(S.tracker_status()), {"https://a.com/1", "https://b.com/other"})
        # undo removes only the created row and restores the other one
        self.assertTrue(T.untrack("https://b.com/other", "new", root=self.kit))
        rows = T.load(self.tf())
        self.assertEqual([(x["url"], x["status"]) for x in rows], [("https://a.com/1", "new")])

    def test_applied_json_unique_tmp_and_concurrent(self):
        out = os.path.join(self.kit, "site")
        os.makedirs(out)
        errs = []

        def w():
            try:
                for _ in range(40):
                    S.write_applied_json(out, {"https://x.com/1": "applied"})
            except Exception as e:  # pragma: no cover
                errs.append(e)
        ts = [threading.Thread(target=w) for _ in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errs, [])
        self.assertEqual(sorted(os.listdir(out)), ["applied.json"])

    def test_locked_serialises_processes(self):
        import subprocess
        code = ("import sys,time;sys.path.insert(0,%r);import tracker as T;T.FILE=%r\n"
                "with T.locked():\n    print('got',flush=True);time.sleep(0.25)\n") % (os.path.join(ROOT, "scripts"), self.tf())
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        p.stdout.readline()
        t0 = time.monotonic()
        with T.locked(timeout=10):
            self.assertGreater(time.monotonic() - t0, 0.12)
            with T.locked():   # re-entrant
                pass
        p.wait()
        p2 = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        p2.stdout.readline()
        try:
            with self.assertRaises(TimeoutError):
                with T.locked(timeout=0.05):
                    pass
        finally:
            p2.wait()

    def test_nav_prefix_in_report_pages(self):
        d = os.path.join(self.kit, "reports", "daily")
        os.makedirs(d)
        with open(os.path.join(d, "2026-01-01-uae.md"), "w") as f:
            f.write("# Hi\n")
        out = os.path.join(self.kit, "site")
        S.build_history(out)
        with open(os.path.join(out, "reports", "2026-01-01-uae.html")) as f:
            page = f.read()
        self.assertIn('href="../index.html"', page)
        self.assertIn('href="../today.html"', page)
        self.assertIn('href="../all.html"', page)
        self.assertNotIn('href="index.html"', page)


class ReviewApiTests(ApiTests):
    def tracker_rows(self):
        return T.load(os.path.join(self.kits["alice"], "data", "tracker.md"))

    def test_undo_restores_previous_status_and_removes_created(self):
        self.login()
        r = self.post({"url": "https://x.com/jobs/9", "status": "applied", "company": "C", "title": "T"}).get_json()
        self.assertEqual((r["previous"], r["created"]), ("new", True))
        self.assertEqual(self.post({"url": "https://x.com/jobs/9", "status": "untrack", "restore": "new"}).status_code, 200)
        self.assertEqual(self.tracker_rows(), [])
        T.track("https://x.com/jobs/10", "ready", {"company": "D", "title": "U"}, root=self.kits["alice"])
        r = self.post({"url": "https://x.com/jobs/10", "status": "skipped"}).get_json()
        self.assertEqual((r["previous"], r["created"]), ("ready", False))
        self.post({"url": "https://x.com/jobs/10", "status": "ready"})
        self.assertEqual(self.tracker_rows()[0]["status"], "ready")
        self.assertEqual(self.post({"url": "https://x.com/jobs/10", "status": "untrack", "restore": "bogus"}).status_code, 400)

    def test_admin_view_refused(self):
        self.login()
        r = self.post({"url": "https://x.com/jobs/11", "status": "applied", "page": "/as/her/index.html"})
        self.assertEqual(r.status_code, 403)
        r = self.post({"url": "https://x.com/jobs/11", "status": "applied"},
                      headers={"Origin": "http://localhost", "Referer": "http://localhost/as/her/"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.tracker_rows(), [])

    def test_applied_json_failure_still_ok(self):
        self.login()
        orig = TR.B.write_applied_json
        TR.B.write_applied_json = lambda *a, **k: (_ for _ in ()).throw(OSError("busy"))
        try:
            r = self.post({"url": "https://x.com/jobs/12", "status": "applied", "company": "E"})
        finally:
            TR.B.write_applied_json = orig
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.tracker_rows()[0]["status"], "applied")
