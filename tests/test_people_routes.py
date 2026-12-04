"""Admin People area: the website routes (/people, /api/people/...). A fake runner stands in for the AI and every
folder is a temp dir, so nothing real is touched."""
import io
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

import yaml  # noqa: E402

from webapp import people_admin as PA  # noqa: E402
from webapp import users as U  # noqa: E402
from webapp.app import create_app  # noqa: E402
from webapp.cvjobs import CVJobs  # noqa: E402

ORIGIN = {"Origin": "http://localhost"}
RESUME = ("Jane Tester. Senior software engineer with 7 years in Python and cloud. Built a payments platform "
          "used by 40 clients, led a team of 5 engineers, cut costs by 30 percent and shipped 12 releases. "
          "Skills: Python, Go, AWS, Postgres. Education: BSc Computer Science 2014. " * 2).encode()
OLD = "Carol Old. Engineer for 9 years. Led 4 people. Python and Go. " * 5
CV = {"name": "Carol", "summary": "Engineer", "skills": [{"group": "Code", "items": ["Python"]}], "experience": []}
CHOICES = [{"id": "agy", "name": "AGY", "ready": True, "reason": "", "note": "", "default_model": "",
            "models": [{"id": "m1", "name": "M1"}]}]


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class Base(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(U, "generate_password_hash",
                              lambda pw, method="pbkdf2:sha256:1": _gen_hash(pw, method=method))
        p.start()
        self.addCleanup(p.stop)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.environ["JOBFINDER_SECRET"] = "test-secret-people"
        self.home = os.path.join(self.tmp, "home")
        self.src = os.path.join(self.tmp, "src")
        self.users = os.path.join(self.tmp, "users.json")
        for rel in ("scripts/run_daily.sh", "modes/profile-builder.md", "deploy/profile-prompt.txt",
                    "config/profile.example.yml", "data/tracker.md",
                    "deploy/people-chat-prompt.txt", "deploy/people-refresh-prompt.txt", "modes/resume-update.md",
                    "countries/netherlands.md"):
            write(os.path.join(self.src, rel), "x\n")
        self.kits = {}
        for name, role in (("alice", "admin"), ("zed", "admin"), ("her", "user"), ("carol", "user")):
            kit = os.path.join(self.home, "job-finder" if name == "alice" else "job-finder-" + name)
            os.makedirs(os.path.join(kit, "site"))
            os.makedirs(os.path.join(kit, "config"))
            os.makedirs(os.path.join(kit, "data"))
            U.add_user(name, name + "007", kit, os.path.join(kit, "site"), role, self.users)
            self.kits[name] = kit
        ck = self.kits["carol"]
        write(os.path.join(ck, "data", "resume.md"), OLD)
        write(os.path.join(ck, "data", "cv.json"), json.dumps(CV))
        write(os.path.join(ck, "config", "profile.yml"), yaml.safe_dump({"candidate": {"name": "Carol"}}))
        self.settings = dict(PA.load_settings(self.src), kits_root=self.home, min_free_disk_mb=1)
        p = mock.patch.object(PA.PeopleJobs, "choices", lambda s, kit: CHOICES)
        p.start()
        self.addCleanup(p.stop)
        # the routes call safe_kit() without a home folder; point it at the temp home (see report notes)
        real_safe = PA.safe_kit
        p2 = mock.patch.object(PA, "safe_kit", lambda kit, home=None: real_safe(kit, home=home or self.home))
        p2.start()
        self.addCleanup(p2.stop)

    def runner(self, kit_dir, prompt, env, on_line=None):
        if os.path.isdir(os.path.join(kit_dir, "data", ".pending")):
            write(os.path.join(kit_dir, "data/.pending/cv.json"), json.dumps(
                dict(CV, skills=[{"group": "Code", "items": ["Python", "Rust"]}])))
            write(os.path.join(kit_dir, "data/.pending/changes.md"), "- Added Rust\n")
            return 0, "DONE update"
        write(os.path.join(kit_dir, "config", "profile.yml"), yaml.safe_dump({"candidate": {"name": "Bob"}}))
        return 0, "DONE profile"

    def client(self, login=None, runner=None):
        self.pj = PA.PeopleJobs(runner=runner or self.runner, users_path=self.users, src_root=self.src,
                                home=self.home, settings=self.settings, site_builder=lambda k, s: True)
        app = create_app(self.users, CVJobs(runner=lambda *a, **k: (0, "")), people_jobs=self.pj)
        app.testing = True
        c = app.test_client()
        if login:
            r = c.post("/login", data={"name": login, "password": login + "007"}, headers=ORIGIN)
            self.assertEqual(r.status_code, 302)
        return c

    def wait(self, c, jid, want=("done", "failed", "review", "discarded")):
        for _ in range(2000):
            s = c.get(f"/api/people/job/{jid}").get_json()
            if s and s.get("state") in want:
                return s
            time.sleep(0.005)
        self.fail("job did not finish")

    def create(self, c, **over):
        data = {"name": "bob", "password": "bobpass99", "role": "user", "copy_env": "0",
                "resume": (io.BytesIO(RESUME), "cv.txt")}
        data.update(over)
        data = {k: v for k, v in data.items() if v is not None}
        return c.post("/api/people", data=data, headers=ORIGIN, content_type="multipart/form-data")


class TestAccess(Base):
    def test_logged_out(self):
        c = self.client()
        self.assertIn(c.get("/people").status_code, (302, 401, 403))
        self.assertEqual(c.get("/api/people").status_code, 401)
        self.assertEqual(c.get("/api/people/job/abc").status_code, 401)
        self.assertEqual(c.post("/api/people/carol/chat", json={"message": "hi"}, headers=ORIGIN).status_code, 401)

    def test_non_admin_forbidden(self):
        c = self.client("her")
        self.assertIn(c.get("/people").status_code, (302, 403))
        self.assertEqual(c.get("/api/people").status_code, 403)
        self.assertEqual(self.create(c).status_code, 403)
        self.assertEqual(c.post("/api/people/carol/chat", json={"message": "hello"}, headers=ORIGIN).status_code, 403)
        self.assertEqual(c.get("/api/people/carol/history").status_code, 403)
        self.assertFalse(os.path.exists(os.path.join(self.home, "job-finder-bob")))

    def test_post_without_origin_is_refused(self):
        c = self.client("alice")
        r = c.post("/api/people", data={"name": "bob", "password": "bobpass99", "role": "user",
                                         "resume": (io.BytesIO(RESUME), "cv.txt")},
                   content_type="multipart/form-data")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(c.post("/api/people/carol/chat", json={"message": "hello"}).status_code, 403)
        self.assertFalse(os.path.exists(os.path.join(self.home, "job-finder-bob")))


class TestPages(Base):
    def test_pages_render_for_admin(self):
        c = self.client("alice")
        r = c.get("/people")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        for needle in ('id="addform"', 'id="resume"', "/people/carol", "data-max"):
            self.assertIn(needle, html)
        r = c.get("/people/carol")
        self.assertEqual(r.status_code, 200)
        self.assertIn('data-person="carol"', r.get_data(as_text=True))
        self.assertEqual(c.get("/people/nobody").status_code, 404)
        self.assertEqual(c.get("/people/..%2Fetc").status_code, 404)

    def test_list_api(self):
        c = self.client("alice")
        d = c.get("/api/people").get_json()
        self.assertEqual({p["name"] for p in d["people"]}, {"alice", "zed", "her", "carol"})
        self.assertEqual(d["settings"]["max_bytes"], self.settings["upload_max_bytes"])
        self.assertEqual(d["settings"]["pw_min"], 8)
        self.assertIn("pdf", d["settings"]["types"])
        self.assertFalse(d["busy"])
        self.assertNotIn("password", json.dumps(d))


class TestCreate(Base):
    def test_create_flow_then_new_user_can_sign_in(self):
        c = self.client("alice")
        r = self.create(c)
        self.assertEqual(r.status_code, 202, r.get_data(as_text=True))
        s = self.wait(c, r.get_json()["id"])
        self.assertEqual(s["state"], "done", s)
        self.assertEqual(U.check_login("bob", "bobpass99", self.users)["role"], "user")
        self.assertTrue(os.path.isdir(os.path.join(self.home, "job-finder-bob")))
        self.assertNotIn("bobpass99", json.dumps(s))

    def test_bad_input_is_400_with_field(self):
        c = self.client("alice")
        for over, field in (({"name": "../evil"}, "name"), ({"name": "Bad Name"}, "name"),
                            ({"password": "short"}, "password")):
            r = self.create(c, **over)
            self.assertEqual(r.status_code, 400, over)
            j = r.get_json()
            self.assertTrue(j["error"])
            self.assertEqual(j.get("field"), field)
        self.assertEqual(self.create(c, role="root").status_code, 400)
        self.assertEqual(self.create(c, resume=None).status_code, 400)
        self.assertEqual(self.create(c, resume=(io.BytesIO(b"MZ\x90" + b"\x00" * 400), "cv.pdf")).status_code, 400)
        self.assertEqual(self.create(c, resume=(io.BytesIO(b"too short"), "cv.txt")).status_code, 400)
        self.assertEqual(self.create(c, agent="rm").status_code, 400)
        self.assertEqual(self.create(c, agent="agy", model="--bad").status_code, 400)
        self.assertFalse(os.path.exists(os.path.join(self.home, "job-finder-bob")))
        self.assertNotIn("bob", U.load_users(self.users)["users"])

    def test_name_taken_and_busy_are_409(self):
        c = self.client("alice")
        self.assertEqual(self.create(c, name="carol").status_code, 409)
        entered, gate = threading.Event(), threading.Event()
        self.addCleanup(gate.set)

        def slow(k, p, e, on_line=None):
            entered.set()
            gate.wait(10)
            return self.runner(k, p, e, on_line)

        c = self.client("alice", runner=slow)
        r = self.create(c)
        self.assertEqual(r.status_code, 202)
        self.assertTrue(entered.wait(5))
        self.assertEqual(self.create(c, name="eve").status_code, 409)
        self.assertTrue(c.get("/api/people").get_json()["busy"])
        gate.set()
        self.wait(c, r.get_json()["id"])

    def test_agent_and_model_reach_the_runner(self):
        seen = {}

        def runner(k, p, env, on_line=None):
            seen.update(agent=env.get("PEOPLE_AGENT"), model=env.get("PEOPLE_MODEL"))
            return self.runner(k, p, env, on_line)

        c = self.client("alice", runner=runner)
        r = self.create(c, agent="agy", model="m1")
        self.assertEqual(r.status_code, 202)
        self.wait(c, r.get_json()["id"])
        self.assertEqual(seen, {"agent": "agy", "model": "m1"})


class TestUploadLimit(Base):
    def test_6mb_upload_is_413_but_other_routes_keep_their_limit(self):
        c = self.client("alice")
        big = io.BytesIO(b"a" * (6 * 1024 * 1024))
        r = self.create(c, resume=(big, "cv.txt"))
        self.assertEqual(r.status_code, 413)
        self.assertTrue(r.get_json()["error"])
        # every other route keeps the 64 KB form limit (a 100 KB form field is refused)
        r = c.post("/login", data={"name": "alice", "password": "x" * 100000}, headers=ORIGIN)
        self.assertEqual(r.status_code, 413)
        r = c.post("/api/people/carol/chat", data=json.dumps({"message": "x" * 100000}), headers=ORIGIN,
                   content_type="application/json")
        self.assertIn(r.status_code, (400, 413))                        # chat text is capped at 2000 chars
        self.assertFalse(os.path.exists(os.path.join(self.home, "job-finder-bob")))

    def test_upload_just_under_limit_is_accepted_by_size(self):
        c = self.client("alice")
        ok = io.BytesIO((b"hello world " * 400000)[:4 * 1024 * 1024])
        r = c.post("/api/people/carol/resume", data={"resume": (ok, "cv.txt")}, headers=ORIGIN,
                   content_type="multipart/form-data")
        self.assertIn(r.status_code, (202, 400))                        # never 413 below the limit
        self.assertNotEqual(r.status_code, 413)


class TestPersonRoutes(Base):
    def test_chat_review_accept_history_restore(self):
        c = self.client("alice")
        r = c.post("/api/people/carol/chat", json={"message": "she now also knows Rust"}, headers=ORIGIN)
        self.assertEqual(r.status_code, 202, r.get_data(as_text=True))
        jid = r.get_json()["id"]
        s = self.wait(c, jid)
        self.assertEqual(s["state"], "review", s)
        self.assertIn("Rust", json.dumps(s["review"]))
        r = c.post(f"/api/people/job/{jid}/accept", headers=ORIGIN)
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["ok"])
        self.assertIn("Rust", open(os.path.join(self.kits["carol"], "data", "cv.json")).read())
        h = c.get("/api/people/carol/history").get_json()
        self.assertTrue(h["chat"])
        self.assertIn(j["backup"], [b["id"] for b in h["backups"]])
        # undo
        r = c.post("/api/people/carol/restore", json={"backup": j["backup"]}, headers=ORIGIN)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["ok"])
        self.assertNotIn("Rust", open(os.path.join(self.kits["carol"], "data", "cv.json")).read())
        self.assertEqual(c.post(f"/api/people/job/{jid}/accept", headers=ORIGIN).status_code, 409)   # already done

    def test_discard(self):
        c = self.client("alice")
        jid = c.post("/api/people/carol/chat", json={"message": "add Rust"}, headers=ORIGIN).get_json()["id"]
        self.assertEqual(self.wait(c, jid)["state"], "review")
        r = c.post(f"/api/people/job/{jid}/discard", headers=ORIGIN)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["ok"])
        self.assertEqual(open(os.path.join(self.kits["carol"], "data", "resume.md")).read(), OLD)
        self.assertEqual(c.post(f"/api/people/job/{jid}/discard", headers=ORIGIN).status_code, 409)

    def test_resume_upload_goes_to_review(self):
        c = self.client("alice")
        r = c.post("/api/people/carol/resume", data={"resume": (io.BytesIO(RESUME), "new.txt")}, headers=ORIGIN,
                   content_type="multipart/form-data")
        self.assertEqual(r.status_code, 202, r.get_data(as_text=True))
        self.assertEqual(self.wait(c, r.get_json()["id"])["state"], "review")
        self.assertEqual(open(os.path.join(self.kits["carol"], "data", "resume.md")).read(), OLD)   # not live yet

    def test_bad_requests(self):
        c = self.client("alice")
        self.assertEqual(c.post("/api/people/nobody/chat", json={"message": "hello"}, headers=ORIGIN).status_code, 404)
        self.assertEqual(c.post("/api/people/nobody/resume", data={"resume": (io.BytesIO(RESUME), "a.txt")},
                                headers=ORIGIN, content_type="multipart/form-data").status_code, 404)
        self.assertEqual(c.get("/api/people/nobody/history").status_code, 404)
        self.assertEqual(c.post("/api/people/carol/chat", json={"message": ""}, headers=ORIGIN).status_code, 400)
        self.assertEqual(c.post("/api/people/carol/chat", json={"message": "x" * 3000}, headers=ORIGIN).status_code, 400)
        self.assertEqual(c.post("/api/people/carol/chat", json={"message": "hi there", "agent": "rm"},
                                headers=ORIGIN).status_code, 400)
        self.assertEqual(c.post("/api/people/carol/resume", data={"resume": (io.BytesIO(b"MZ" + b"\0" * 300), "a.docx")},
                                headers=ORIGIN, content_type="multipart/form-data").status_code, 400)
        self.assertEqual(c.post("/api/people/carol/restore", json={"backup": "../../etc"}, headers=ORIGIN).status_code, 400)
        self.assertEqual(c.post("/api/people/nobody/restore", json={"backup": "20260101-000000"},
                                headers=ORIGIN).status_code, 404)
        self.assertEqual(c.get("/api/people/job/doesnotexist").status_code, 404)
        self.assertEqual(c.post("/api/people/job/doesnotexist/accept", headers=ORIGIN).status_code, 404)

    def test_second_pending_review_and_busy_are_409(self):
        c = self.client("alice")
        jid = c.post("/api/people/carol/chat", json={"message": "add Rust"}, headers=ORIGIN).get_json()["id"]
        self.assertEqual(self.wait(c, jid)["state"], "review")
        self.assertEqual(c.post("/api/people/carol/chat", json={"message": "more"}, headers=ORIGIN).status_code, 409)

    def test_another_admins_job_is_404(self):
        c = self.client("alice")
        jid = c.post("/api/people/carol/chat", json={"message": "add Rust"}, headers=ORIGIN).get_json()["id"]
        self.wait(c, jid)
        z = c.application.test_client()
        z.post("/login", data={"name": "zed", "password": "zed007"}, headers=ORIGIN)
        self.assertEqual(z.get(f"/api/people/job/{jid}").status_code, 404)
        self.assertEqual(z.post(f"/api/people/job/{jid}/accept", headers=ORIGIN).status_code, 404)
        self.assertEqual(z.post(f"/api/people/job/{jid}/discard", headers=ORIGIN).status_code, 404)
        self.assertEqual(c.get(f"/api/people/job/{jid}").status_code, 200)


class TestPersonScriptRunner(Base):
    def wait_task(self, c, tid):
        for _ in range(1000):
            s = c.get(f"/api/people/task/{tid}").get_json()
            if s and s["state"] != "running":
                return s
            time.sleep(0.005)
        self.fail("person task did not finish")

    def test_run_access_admin_only(self):
        anon = self.client()
        self.assertEqual(anon.post("/api/people/carol/run/daily", headers=ORIGIN).status_code, 401)
        self.assertEqual(anon.get("/api/people/task/abc").status_code, 401)
        non = self.client("her")
        for act in ("daily", "site", "log"):
            self.assertEqual(non.post(f"/api/people/carol/run/{act}", headers=ORIGIN).status_code, 403)
        self.assertEqual(non.get("/api/people/task/abc").status_code, 403)
        adm = self.client("alice")
        self.assertEqual(adm.post("/api/people/carol/run/daily").status_code, 403)  # missing Origin

    def test_admin_can_run_person_scripts_and_check_log(self):
        ck = self.kits["carol"]
        write(os.path.join(ck, "scripts", "run_daily.sh"),
              "#!/usr/bin/env bash\necho ran-for-carol\necho site=$SITE_DIR\n")
        write(os.path.join(ck, "data", "last-run.jsonl"),
              '{"step":"careers:uk","rc":0,"secs":1,"at":"2026-12-03T03:00:00Z"}\n')
        day = time.strftime("%Y-%m-%d", time.gmtime())
        write(os.path.join(ck, "logs", day + ".log"), "line 1\nline 2\n")
        c = self.client("alice")
        hist = c.get("/api/people/carol/history").get_json()
        self.assertEqual(hist["run"]["last_at"], "2026-12-03 03:00 UTC")
        self.assertTrue(hist["run"]["last_ok"])
        r = c.post("/api/people/carol/run/daily", headers=ORIGIN)
        self.assertEqual(r.status_code, 200)
        s = self.wait_task(c, r.get_json()["id"])
        self.assertEqual(s["state"], "done")
        self.assertEqual(s["person"], "carol")
        self.assertIn("ran-for-carol", s["log"])
        self.assertIn("site=" + os.path.join(ck, "site"), s["log"])
        log_r = c.post("/api/people/carol/run/log", headers=ORIGIN)
        ls = self.wait_task(c, log_r.get_json()["id"])
        self.assertEqual(ls["log"], ["line 1", "line 2"])
        self.assertEqual(c.post("/api/people/nobody/run/daily", headers=ORIGIN).status_code, 404)
        self.assertEqual(c.post("/api/people/carol/run/nope", headers=ORIGIN).status_code, 404)


if __name__ == "__main__":
    unittest.main()
