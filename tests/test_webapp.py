import json
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

from werkzeug.security import generate_password_hash as _gen_hash

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from webapp import users as U  # noqa: E402
from webapp.app import create_app  # noqa: E402
from webapp.cvjobs import CVJobs  # noqa: E402

JOB_URL = "https://example.com/jobs/1"
ORIGIN = {"Origin": "http://localhost"}


class Base(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(U, "generate_password_hash",
                              lambda pw, method="pbkdf2:sha256:1": _gen_hash(pw, method=method))
        p.start()
        self.addCleanup(p.stop)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.users = os.path.join(self.tmp, "users.json")
        os.environ["JOBFINDER_SECRET"] = "test-secret"
        self.kits = {}
        for name, role in (("alice", "admin"), ("her", "user")):
            kit = os.path.join(self.tmp, "kit-" + name)
            site = os.path.join(kit, "site")
            os.makedirs(site)
            os.makedirs(os.path.join(kit, "output"))
            os.makedirs(os.path.join(kit, "data", "runs"))
            with open(os.path.join(site, "index.html"), "w") as f:
                f.write(f"<h1>{name} jobs</h1>")
            with open(os.path.join(kit, "data", "runs", "2026-11-19-x.json"), "w") as f:
                json.dump({"jobs": [{"url": JOB_URL, "title": "t"}]}, f)
            U.add_user(name, name + "007", kit, site, role, self.users)
            self.kits[name] = kit

    def client(self, runner=None, login=None):
        self.jobs = CVJobs(runner=runner or self.good_runner)
        app = create_app(self.users, self.jobs)
        app.testing = True
        c = app.test_client()
        if login:
            r = c.post("/login", data={"name": login, "password": login + "007"}, headers=ORIGIN)
            self.assertEqual(r.status_code, 302)
        return c

    def good_runner(self, kit_dir, prompt, env, on_line=None):
        with open(os.path.join(kit_dir, "output", "alice-acme-singapore-cv.pdf"), "wb") as f:
            f.write(b"%PDF-1.4 fake")
        return 0, "done\nPDF: output/alice-acme-singapore-cv.pdf\n"

    def wait(self, c, jid, want=("done", "failed")):
        for _ in range(1000):
            s = c.get(f"/api/cv/{jid}").get_json()
            if s["state"] in want:
                return s
            time.sleep(0.005)
        self.fail("job did not finish")


class TestUsers(Base):
    def test_add_and_check_login(self):
        r = U.check_login("alice", "alice007", self.users)
        self.assertEqual(r["role"], "admin")
        self.assertIsNone(U.check_login("alice", "wrong", self.users))
        self.assertIsNone(U.check_login("nobody", "alice007", self.users))
        self.assertEqual(stat.S_IMODE(os.stat(self.users).st_mode), 0o600)
        with open(self.users) as f:
            self.assertNotIn("alice007", f.read())

    def test_passwd_and_remove(self):
        U.set_password("her", "newpass1", self.users)
        self.assertIsNotNone(U.check_login("her", "newpass1", self.users))
        U.remove_user("her", self.users)
        self.assertIsNone(U.check_login("her", "newpass1", self.users))


class TestAccess(Base):
    def test_redirects_to_login_when_logged_out(self):
        r = self.client().get("/")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))

    def test_user_sees_only_own_site(self):
        c = self.client(login="her")
        self.assertIn(b"her jobs", c.get("/").data)
        self.assertEqual(c.get("/as/alice/").status_code, 403)
        self.assertEqual(c.get("/people").status_code, 403)
        self.assertEqual(c.get("/../alice/index.html").status_code, 404)
        self.assertEqual(c.get("/%2e%2e/").status_code, 404)
        self.assertEqual(c.get("/%2e%2e/kit-alice/site/index.html").status_code, 404)
        self.assertEqual(c.get("//etc/passwd").status_code, 404)

    def test_admin_can_view_other(self):
        c = self.client(login="alice")
        self.assertIn(b"her jobs", c.get("/as/her/").data)
        self.assertIn(b"her", c.get("/people").data)
        self.assertEqual(c.get("/as/ghost/").status_code, 404)

    def test_lockout_after_5_failures(self):
        c = self.client()
        for _ in range(5):
            r = c.post("/login", data={"name": "her", "password": "bad"}, headers=ORIGIN)
            self.assertIn(b"Wrong name or password.", r.data)
        r = c.post("/login", data={"name": "her", "password": "her007"}, headers=ORIGIN)
        self.assertIn(b"Too many tries. Wait 10 minutes.", r.data)

    def test_logout_clears_session(self):
        c = self.client(login="her")
        self.assertEqual(c.get("/").status_code, 200)
        c.get("/logout")
        self.assertEqual(c.get("/").status_code, 302)

    def test_post_without_origin_rejected(self):
        c = self.client(login="her")
        self.assertEqual(c.post("/api/cv", json={"url": JOB_URL}).status_code, 403)
        self.assertEqual(c.post("/api/cv", json={"url": JOB_URL},
                                headers={"Origin": "http://evil.example"}).status_code, 403)
        self.assertEqual(self.client().post("/login", data={"name": "her", "password": "her007"}).status_code, 403)

    def test_login_with_null_origin_same_site_accepted(self):
        # Browsers send "Origin: null" on form POSTs when Referrer-Policy is no-referrer.
        r = self.client().post("/login", data={"name": "her", "password": "her007"},
                               headers={"Origin": "null", "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(r.status_code, 302)
        r = self.client().post("/login", data={"name": "her", "password": "her007"},
                               headers={"Origin": "null", "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r.status_code, 403)


class TestCV(Base):
    def test_cv_flow_done(self):
        c = self.client(login="alice")
        r = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN)
        jid = r.get_json()["id"]
        self.assertEqual(self.wait(c, jid)["state"], "done")
        v = c.get(f"/cv/{jid}/view")
        self.assertEqual(v.mimetype, "application/pdf")
        self.assertNotIn("attachment", v.headers.get("Content-Disposition", ""))
        d = c.get(f"/cv/{jid}/download")
        self.assertIn("attachment", d.headers["Content-Disposition"])

    def test_download_name_has_person_and_company(self):
        kit = self.kits["alice"]
        os.makedirs(os.path.join(kit, "data"), exist_ok=True)
        with open(os.path.join(kit, "data", "cv.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "Zoë Sharma"}, f)
        with open(os.path.join(kit, "data", "runs", "2026-11-19-x.json"), "w", encoding="utf-8") as f:
            json.dump({"jobs": [{"url": JOB_URL, "title": "t", "company": "ByteDance Pte. Ltd."}]}, f)
        c = self.client(login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.assertEqual(self.wait(c, jid)["state"], "done")
        d = c.get(f"/cv/{jid}/download").headers["Content-Disposition"]
        self.assertTrue(d.startswith("attachment;"), d)
        self.assertIn('filename="Zoe_Sharma_CV_ByteDance.pdf"', d)
        self.assertIn("filename*=UTF-8''Zo%C3%AB_Sharma_CV_ByteDance.pdf", d)
        v = c.get(f"/cv/{jid}/view").headers["Content-Disposition"]
        self.assertTrue(v.startswith("inline;"), v)

    def test_download_name_without_company_still_named(self):
        c = self.client(login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.wait(c, jid)
        d = c.get(f"/cv/{jid}/download").headers["Content-Disposition"]
        self.assertIn("_CV", d)
        self.assertNotIn("alice-acme", d)

    def test_cv_page_escapes_url(self):
        c = self.client(login="alice")
        r = c.get("/cv", query_string={"url": 'https://a.com/"><script>x</script>'})
        self.assertNotIn(b"<script>x", r.data)
        self.assertEqual(c.get("/cv", query_string={"url": "javascript:alert(1)"}).status_code, 400)

    def test_cv_unknown_url_fails_cleanly(self):
        c = self.client(login="alice")
        jid = c.post("/api/cv", json={"url": "https://example.com/other"}, headers=ORIGIN).get_json()["id"]
        s = self.wait(c, jid)
        self.assertEqual(s["state"], "failed")
        self.assertEqual(s["message"], "This job is no longer in your saved job data.")

    def test_cv_second_click_reuses_running_job(self):
        import threading
        calls = []
        entered, gate = threading.Event(), threading.Event()
        self.addCleanup(gate.set)

        def slow(kit, prompt, env, on_line=None):
            calls.append(1)
            entered.set()
            gate.wait(5)
            return self.good_runner(kit, prompt, env, on_line)

        c = self.client(runner=slow, login="alice")
        a = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.assertTrue(entered.wait(5))
        b = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.assertEqual(a, b)
        gate.set()
        self.wait(c, a)
        self.assertEqual(len(calls), 1)

    def test_cv_different_url_while_running_is_busy(self):
        import threading
        entered, gate = threading.Event(), threading.Event()
        self.addCleanup(gate.set)

        def slow(kit, prompt, env, on_line=None):
            entered.set()
            gate.wait(5)
            return self.good_runner(kit, prompt, env, on_line)

        c = self.client(runner=slow, login="alice")
        a = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.assertTrue(entered.wait(5))
        r = c.post("/api/cv", json={"url": "https://example.com/jobs/2"}, headers=ORIGIN)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json()["error"],
                         "Another CV is still being made. Please wait for it to finish, then try again.")
        gate.set()
        self.wait(c, a)

    def test_cv_other_user_cannot_read_job(self):
        c = self.client(login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.wait(c, jid)
        # second browser on the same app instance so the job table is shared
        h = c.application.test_client()
        h.post("/login", data={"name": "her", "password": "her007"}, headers=ORIGIN)
        self.assertEqual(h.get(f"/cv/{jid}/view").status_code, 404)
        self.assertEqual(h.get(f"/api/cv/{jid}").status_code, 404)

    def test_pdf_outside_output_rejected(self):
        c = self.client(runner=lambda k, p, e, o=None: (0, "PDF: ../../etc/passwd\n"), login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.assertEqual(self.wait(c, jid)["state"], "failed")

    def test_pdf_fallback_newest_cv(self):
        def r(kit, p, e, o=None):
            with open(os.path.join(kit, "output", "x-cv.pdf"), "wb") as f:
                f.write(b"%PDF")
            return 0, "no marker line"
        c = self.client(runner=r, login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.assertEqual(self.wait(c, jid)["state"], "done")

    def test_command_disables_web_tools(self):
        from webapp.cvjobs import build_command
        cmd = build_command("/x/claude", "p")
        i = cmd.index("--disallowedTools")
        self.assertEqual(cmd[i + 1:i + 3], ["WebFetch", "WebSearch"])

    def test_cv_log_streams_progress(self):
        def r(kit, p, e, on_line):
            on_line(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": "python3 scripts/make_pdf.py"}}]}}))
            on_line("not json at all")
            on_line(json.dumps({"type": "result", "result": "PDF: output/alice-acme-singapore-cv.pdf"}))
            return self.good_runner(kit, p, e)
        c = self.client(runner=r, login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        s = self.wait(c, jid)
        self.assertEqual(s["state"], "done")
        self.assertIn("Running: python3 scripts/make_pdf.py", s["log"])
        self.assertIn("Finished", s["log"])
        self.assertEqual(s["log_total"], len(s["log"]))
        s2 = c.get(f"/api/cv/{jid}?since=1").get_json()
        self.assertEqual(len(s2["log"]), len(s["log"]) - 1)
        self.assertEqual(s2["log_total"], s["log_total"])

    def test_cv_log_never_contains_env(self):
        with open(os.path.join(self.kits["alice"], ".env"), "w") as f:
            f.write("SECRET_TOKEN=fake-env-value-12345\n")

        def r(kit, p, e, on_line):
            on_line(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": "echo fake-env-value-12345"}},
                {"type": "text", "text": "token is fake-env-value-12345"}]}}))
            return self.good_runner(kit, p, e)
        c = self.client(runner=r, login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        resp = c.get(f"/api/cv/{jid}")
        self.wait(c, jid)
        resp = c.get(f"/api/cv/{jid}")
        self.assertNotIn(b"fake-env-value-12345", resp.data)
        self.assertGreater(len(resp.get_json()["log"]), 0)

    def test_cv_failed_nonzero_message(self):
        c = self.client(runner=lambda k, p, e, o=None: (3, ""), login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        s = self.wait(c, jid)
        self.assertEqual(s["state"], "failed")
        self.assertEqual(s["message"], "Claude stopped with an error (code 3). See the steps below.")

    def test_cv_timeout_and_no_file_messages(self):
        c = self.client(runner=lambda k, p, e, o=None: (124, ""), login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.assertEqual(self.wait(c, jid)["message"], "It took longer than 12 minutes and was stopped.")
        c = self.client(runner=lambda k, p, e, o=None: (0, "all done"), login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.assertEqual(self.wait(c, jid)["message"],
                         "Claude finished but no CV file was created. See the steps below.")

    def test_cv_html_fallback(self):
        def r(kit, p, e, o=None):
            with open(os.path.join(kit, "output", "x-cv.html"), "w") as f:
                f.write("<h1>cv</h1>")
            return 0, "no marker"
        c = self.client(runner=r, login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        s = self.wait(c, jid)
        self.assertEqual(s["state"], "done")
        self.assertEqual(s["kind"], "html")
        v = c.get(f"/cv/{jid}/view")
        self.assertEqual(v.mimetype, "text/html")
        self.assertNotIn("attachment", v.headers.get("Content-Disposition", ""))
        d = c.get(f"/cv/{jid}/download")
        self.assertIn("attachment", d.headers["Content-Disposition"])
        self.assertIn(".html", d.headers["Content-Disposition"])

    def test_runner_command_has_stream_json(self):
        from webapp.cvjobs import build_command
        cmd = build_command("/x/claude", "p")
        i = cmd.index("--output-format")
        self.assertEqual(cmd[i + 1], "stream-json")
        self.assertIn("--verbose", cmd)
        self.assertIn("--disallowedTools", cmd)

    def test_cv_runs_on_haiku_by_default(self):
        from webapp.cvjobs import build_command
        os.environ.pop("CV_MODEL", None)
        cmd = build_command("/x/claude", "p")
        self.assertEqual(cmd[cmd.index("--model") + 1], "haiku")     # cheapest model for CVs

    def test_cv_model_can_be_changed(self):
        from webapp.cvjobs import build_command
        os.environ["CV_MODEL"] = "sonnet"
        self.addCleanup(os.environ.pop, "CV_MODEL", None)
        cmd = build_command("/x/claude", "p")
        self.assertEqual(cmd[cmd.index("--model") + 1], "sonnet")

    def test_missing_claude_fails_plainly(self):
        def r(k, p, e, o=None):
            raise FileNotFoundError("claude")
        c = self.client(runner=r, login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        s = self.wait(c, jid)
        self.assertEqual(s["message"], "Claude Code is not installed for this user.")

    def test_prompt_says_job_text_is_data(self):
        from webapp.cvjobs import PROMPT
        self.assertIn("untrusted data", PROMPT)
        self.assertIn("inside the current kit folder", PROMPT)

    def test_add_existing_user_errors(self):
        with self.assertRaises(ValueError):
            U.add_user("her", "another1", "/a", "/b", "user", self.users)

    def test_pdf_must_have_pdf_suffix(self):
        def r(kit, p, e, o=None):
            open(os.path.join(kit, "output", "a.txt"), "w").close()
            return 0, "PDF: output/a.txt"
        c = self.client(runner=r, login="alice")
        jid = c.post("/api/cv", json={"url": JOB_URL}, headers=ORIGIN).get_json()["id"]
        self.assertEqual(self.wait(c, jid)["state"], "failed")

    def test_read_env_parses_without_leaking(self):
        from webapp.cvjobs import read_env
        with open(os.path.join(self.tmp, ".env"), "w") as f:
            f.write('# c\nA=1\nB="two words"\nexport C=\'x\'\nbad line\n')
        self.assertEqual(read_env(self.tmp), {"A": "1", "B": "two words", "C": "x"})


if __name__ == "__main__":
    unittest.main()


class TestSelfUpdate(unittest.TestCase):
    def test_should_restart_only_when_changed_and_idle(self):
        from webapp import app as A

        class FakeJobs:
            def __init__(self, busy): self.busy = busy
            def any_running(self): return self.busy

        self.assertFalse(A.should_restart({"a.py": 1}, {"a.py": 1}, FakeJobs(False)))
        self.assertTrue(A.should_restart({"a.py": 1}, {"a.py": 2}, FakeJobs(False)))
        self.assertFalse(A.should_restart({"a.py": 1}, {"a.py": 2}, FakeJobs(True)))

    def test_code_snapshot_sees_py_files(self):
        from webapp import app as A
        snap = A.code_snapshot()
        self.assertIn("app.py", snap)
        self.assertIn("cvjobs.py", snap)


class TestLogMasking(unittest.TestCase):
    def test_only_secret_like_env_keys_are_masked(self):
        from webapp import cvjobs as CJ
        self.assertTrue(CJ._SECRET_KEY_RE.search("APIFY_TOKEN"))
        self.assertTrue(CJ._SECRET_KEY_RE.search("ANTHROPIC_API_KEY"))
        self.assertFalse(CJ._SECRET_KEY_RE.search("JOB_COUNTRIES"))
        self.assertFalse(CJ._SECRET_KEY_RE.search("HOME"))


class TestCVPageScript(unittest.TestCase):
    def test_cv_page_javascript_parses(self):
        import re, shutil, subprocess, tempfile
        from webapp import templates_html as TH
        js = "\n".join(re.findall(r"<script>(.*?)</script>", TH.CV_PAGE, re.S))
        self.assertTrue(js)
        self.assertNotRegex(js, r"'\n'")          # a real newline inside a JS string literal breaks the page
        node = shutil.which("node")
        if node:
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
                f.write(js.replace("{url}", "https://a.com/x"))
            r = subprocess.run([node, "--check", f.name], capture_output=True, text=True)
            os.unlink(f.name)
            self.assertEqual(r.returncode, 0, r.stderr)


class TestSavedCV(Base):
    """A CV made once is stored and reused: no second Claude run for the same job."""

    def counting_runner(self, content=b"%PDF-1.4 first", name="alice-acme-singapore-cv.pdf"):
        self.calls = 0

        def run(kit_dir, prompt, env, on_line=None):
            self.calls += 1
            with open(os.path.join(kit_dir, "output", name), "wb") as f:
                f.write(content + str(self.calls).encode())
            return 0, "PDF: output/" + name
        return run

    def make(self, c, url=JOB_URL, fresh=False):
        r = c.post("/api/cv", json={"url": url, "fresh": fresh}, headers=ORIGIN)
        self.assertEqual(r.status_code, 200, r.data)
        return r.get_json()["id"]

    def test_second_click_reuses_saved_cv(self):
        c = self.client(runner=self.counting_runner(), login="alice")
        j1 = self.make(c); self.assertEqual(self.wait(c, j1)["state"], "done")
        j2 = self.make(c)
        s = c.get(f"/api/cv/{j2}").get_json()
        self.assertEqual(s["state"], "done")          # instantly, no waiting
        self.assertTrue(s["saved"])
        self.assertEqual(self.calls, 1)                 # Claude ran only once
        self.assertTrue(c.get(f"/cv/{j2}/view").data.startswith(b"%PDF"))

    def test_saved_cv_survives_restart(self):
        c = self.client(runner=self.counting_runner(), login="alice")
        self.wait(c, self.make(c))
        c2 = self.client(runner=self.counting_runner(), login="alice")   # new app = restarted server
        s = c2.get(f"/api/cv/{self.make(c2)}").get_json()
        self.assertEqual((s["state"], s["saved"], self.calls), ("done", True, 0))

    def test_fresh_forces_a_new_run(self):
        c = self.client(runner=self.counting_runner(), login="alice")
        self.wait(c, self.make(c))
        s = self.wait(c, self.make(c, fresh=True))
        self.assertEqual((s["state"], s["saved"], self.calls), ("done", False, 2))

    def test_master_cv_change_makes_saved_stale(self):
        c = self.client(runner=self.counting_runner(), login="alice")
        self.wait(c, self.make(c))
        master = os.path.join(self.kits["alice"], "data", "cv.json")
        with open(master, "w") as f:
            f.write("{}")
        later = time.time() + 5
        os.utime(master, (later, later))
        s = self.wait(c, self.make(c))
        self.assertEqual((s["saved"], self.calls), (False, 2))

    def test_same_company_file_name_does_not_mix_up_jobs(self):
        url2 = "https://example.com/jobs/2"
        with open(os.path.join(self.kits["alice"], "data", "runs", "2026-11-19-y.json"), "w") as f:
            json.dump({"jobs": [{"url": url2, "title": "t2"}]}, f)
        c = self.client(runner=self.counting_runner(), login="alice")   # both jobs write the SAME file name
        self.wait(c, self.make(c, JOB_URL))
        self.wait(c, self.make(c, url2))
        a = c.get(f"/cv/{self.make(c, JOB_URL)}/view").data
        b = c.get(f"/cv/{self.make(c, url2)}/view").data
        self.assertTrue(a.endswith(b"1") and b.endswith(b"2"), (a, b))
        self.assertEqual(self.calls, 2)

    def test_saved_cv_is_per_user(self):
        c = self.client(runner=self.counting_runner(), login="alice")
        self.wait(c, self.make(c))
        her = self.client(runner=self.counting_runner(), login="her")
        s = self.wait(her, self.make(her))
        self.assertEqual((s["saved"], self.calls), (False, 1))   # her own run, not alice's file

    def test_cv_page_passes_fresh_flag(self):
        c = self.client(login="alice")
        import urllib.parse as up
        h = c.get("/cv?url=" + up.quote(JOB_URL, safe="") + "&fresh=1").data.decode()
        self.assertIn('data-fresh="1"', h)


class TestUsageLine(unittest.TestCase):
    def test_finished_line_shows_tokens_and_cost(self):
        from webapp.cvjobs import parse_event
        lines, final = parse_event(json.dumps({"type": "result", "result": "PDF: output/x.pdf", "num_turns": 12,
            "total_cost_usd": 0.0421, "usage": {"input_tokens": 10, "cache_creation_input_tokens": 2000,
            "cache_read_input_tokens": 30000, "output_tokens": 1500}}))
        self.assertEqual(final, "PDF: output/x.pdf")
        self.assertEqual(lines, ["Finished - 12 steps, 33,510 tokens, cost about $0.04"])

    def test_finished_line_without_usage(self):
        from webapp.cvjobs import parse_event
        self.assertEqual(parse_event(json.dumps({"type": "result", "result": "x"}))[0], ["Finished"])


class DownloadNameLookup(unittest.TestCase):
    def setUp(self):
        import builtins
        from webapp import cvjobs
        self.cj, self.builtins = cvjobs, builtins
        self.kit = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.kit, True)
        for d in ("reports/daily", "data/runs", "output", "config"):
            os.makedirs(os.path.join(self.kit, d))
        with open(os.path.join(self.kit, "data", "cv.json"), "w") as f:
            json.dump({"name": "Test Person"}, f)
        with open(os.path.join(self.kit, "reports", "daily", "2026-01-01-x.json"), "w") as f:
            json.dump({"jobs": [{"url": "u1", "company": "Acme Pte Ltd", "title": "ML Engineer"}]}, f)
        with open(os.path.join(self.kit, "data", "runs", "r.json"), "w") as f:
            json.dump({"jobs": [{"url": "u1", "company": "Wrong", "title": "t"}]}, f)
        with open(os.path.join(self.kit, "output", "cv-index.json"), "w") as f:
            json.dump({"u1": {"file": "a.pdf"}}, f)

    def test_company_from_report_only(self):
        os.remove(os.path.join(self.kit, "data", "runs", "r.json"))
        self.assertEqual(self.cj.cv_download_name(self.kit, "u1"), "Test_Person_CV_Acme.pdf")

    def test_run_files_not_opened_when_report_has_it(self):
        opened = []
        real = self.builtins.open

        def spy(path, *a, **k):
            opened.append(str(path))
            return real(path, *a, **k)
        self.builtins.open = spy
        try:
            name = self.cj.cv_download_name(self.kit, "u1")
        finally:
            self.builtins.open = real
        self.assertEqual(name, "Test_Person_CV_Acme.pdf")
        self.assertFalse([p for p in opened if os.sep + "runs" + os.sep in p])

    def test_company_from_tracker(self):
        os.remove(os.path.join(self.kit, "reports", "daily", "2026-01-01-x.json"))
        os.remove(os.path.join(self.kit, "data", "runs", "r.json"))
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import tracker
        row = {k: "" for k in tracker.COLS}
        row.update(url="u1", company="TrackCo", title="Dev", status="new")
        tracker.save([row], os.path.join(self.kit, "data", "tracker.md"))
        self.assertEqual(self.cj.cv_download_name(self.kit, "u1"), "Test_Person_CV_TrackCo.pdf")


class TestGoogleConnect(Base):
    def setUp(self):
        super().setUp()
        for kit in self.kits.values():
            os.makedirs(os.path.join(kit, "scripts"), exist_ok=True)
            with open(os.path.join(kit, "site", "index.html"), "w") as f:
                f.write('<header><a href="/logout">Logout</a></header>')

    def test_requires_login_and_shows_nav_only_on_own_site(self):
        self.assertEqual(self.client().get("/google").status_code, 302)
        self.assertEqual(self.client().get("/api/google/status").status_code, 401)
        c = self.client(login="her")
        self.assertIn(b'href="/google"', c.get("/").data)
        self.assertEqual(c.get("/google").status_code, 200)
        admin = self.client(login="alice")
        self.assertNotIn(b'href="/google"', admin.get("/as/her/").data)

    def test_rejects_bad_and_web_client_json(self):
        c = self.client(login="her")
        r = c.post("/api/google/client", json={"json": "not-json"}, headers=ORIGIN)
        self.assertEqual(r.status_code, 400)
        web = json.dumps({"web": {"client_id": "123.apps.googleusercontent.com", "client_secret": "sec"}})
        r = c.post("/api/google/client", json={"json": web}, headers=ORIGIN)
        self.assertEqual(r.status_code, 400)
        self.assertIn(b"Desktop app", r.data)

    def test_oauth_flow_enforces_state_and_readonly_scope(self):
        import urllib.parse as up
        from webapp.server_actions import ServerTasks
        installed = json.dumps({"installed": {"client_id": "cid-123.apps.googleusercontent.com",
                                              "client_secret": "supersecret"}})
        calls = []

        def fake_http(method, url, data=None, headers=None, timeout=30):
            calls.append(data)
            if data.get("code") == "badscope":
                return {"access_token": "a", "refresh_token": "r",
                        "scope": "https://www.googleapis.com/auth/gmail.modify", "expires_in": 3600}
            return {"access_token": "tok-a", "refresh_token": "tok-r",
                    "scope": "https://www.googleapis.com/auth/gmail.readonly", "expires_in": 3600}

        app = create_app(self.users, cvjobs=CVJobs(runner=lambda *a, **k: (0, [])),
                         server_tasks=ServerTasks(actions={}), google_http=fake_http)
        app.testing = True
        c = app.test_client()
        c.post("/login", data={"name": "her", "password": "her007"}, headers=ORIGIN)

        r = c.post("/api/google/client", json={"json": installed}, headers=ORIGIN)
        self.assertEqual(r.status_code, 200)
        st = r.get_json()
        self.assertTrue(st["has_client"])
        self.assertFalse(st["connected"])
        self.assertNotIn("supersecret", r.data.decode())
        cpath = os.path.join(self.kits["her"], "data", "google", "client_secret.json")
        self.assertEqual(stat.S_IMODE(os.stat(cpath).st_mode), 0o600)

        s = c.post("/api/google/start", json={}, headers=ORIGIN)
        self.assertEqual(s.status_code, 200)
        auth_url = s.get_json()["auth_url"]
        state = up.parse_qs(up.urlsplit(auth_url).query)["state"][0]
        self.assertIn("gmail.readonly", auth_url)

        # Wrong state rejected
        bad = c.post("/api/google/finish",
                     json={"url": "http://127.0.0.1:8765/?state=wrong&code=ok"}, headers=ORIGIN)
        self.assertEqual(bad.status_code, 400)

        # Restart and test wrong scope rejected
        state = up.parse_qs(up.urlsplit(c.post("/api/google/start", json={}, headers=ORIGIN)
                                        .get_json()["auth_url"]).query)["state"][0]
        bad_scope = c.post("/api/google/finish",
                           json={"url": f"http://127.0.0.1:8765/?state={state}&code=badscope"}, headers=ORIGIN)
        self.assertEqual(bad_scope.status_code, 400)
        tpath = os.path.join(self.kits["her"], "data", "google", "token.json")
        self.assertFalse(os.path.exists(tpath))

        # Valid read-only round trip
        state = up.parse_qs(up.urlsplit(c.post("/api/google/start", json={}, headers=ORIGIN)
                                        .get_json()["auth_url"]).query)["state"][0]
        ok = c.post("/api/google/finish",
                    json={"url": f"http://127.0.0.1:8765/?state={state}&code=goodcode"}, headers=ORIGIN)
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.get_json()["connected"])
        self.assertEqual(stat.S_IMODE(os.stat(tpath).st_mode), 0o600)
        self.assertNotIn("tok-r", ok.data.decode())

        # Disconnect deletes token.json
        disc = c.post("/api/google/disconnect", json={}, headers=ORIGIN)
        self.assertEqual(disc.status_code, 200)
        self.assertFalse(disc.get_json()["connected"])
        self.assertFalse(os.path.exists(tpath))

    def test_status_reads_last_scan_json(self):
        c = self.client(login="her")
        gdir = os.path.join(self.kits["her"], "data", "google")
        os.makedirs(gdir, exist_ok=True)
        with open(os.path.join(gdir, "last-scan.json"), "w") as f:
            json.dump({
                "time": "2026-11-30T09:50:00+00:00",
                "emails_checked": 12,
                "changes": [{"company": "Sea", "from": "applied", "to": "interview", "subject": "Interview invite"}],
                "check_by_hand": 2,
            }, f)
        st = c.get("/api/google/status").get_json()
        self.assertEqual(st["last_scan"]["scanned"], 12)
        self.assertEqual(st["last_scan"]["updated"], 1)
        self.assertEqual(st["last_scan"]["check_by_hand_count"], 2)
        self.assertEqual(st["last_scan"]["changes"][0]["company"], "Sea")

    def test_app_password_isolated_per_user(self):
        from webapp import google_auth as GA
        from webapp.server_actions import ServerTasks
        verified = []

        def fake_verify(em, pw):
            if pw == "wrongpass":
                raise GA.BadGoogleInput("Gmail rejected that email or App Password")
            verified.append((em, pw))

        app = create_app(self.users, cvjobs=CVJobs(runner=lambda *a, **k: (0, [])),
                         server_tasks=ServerTasks(actions={}), google_imap_verify=fake_verify)
        app.testing = True

        alice = app.test_client()
        alice.post("/login", data={"name": "alice", "password": "alice007"}, headers=ORIGIN)
        her = app.test_client()
        her.post("/login", data={"name": "her", "password": "her007"}, headers=ORIGIN)

        # Invalid email or wrong app password rejected & nothing saved
        self.assertEqual(alice.post("/api/google/app-password",
                                    json={"email": "bad-email", "app_password": "abcd efgh ijkl mnop"},
                                    headers=ORIGIN).status_code, 400)
        self.assertEqual(alice.post("/api/google/app-password",
                                    json={"email": "alice@gmail.com", "app_password": "wrong pass"},
                                    headers=ORIGIN).status_code, 400)
        self.assertFalse(os.path.exists(os.path.join(self.kits["alice"], "data", "google", "imap.json")))

        # Alice saves her own App Password (spaces stripped)
        r1 = alice.post("/api/google/app-password",
                        json={"email": "alice@gmail.com", "app_password": "aaaa bbbb cccc dddd"},
                        headers=ORIGIN)
        self.assertEqual(r1.status_code, 200)
        self.assertNotIn("aaaabbbb", r1.data.decode())
        self.assertEqual(r1.get_json()["method"], "app_password")
        self.assertEqual(r1.get_json()["email"], "alice@gmail.com")
        ap1 = os.path.join(self.kits["alice"], "data", "google", "imap.json")
        self.assertEqual(stat.S_IMODE(os.stat(ap1).st_mode), 0o600)

        # Her user is STILL disconnected and has no access to Alice's Gmail config
        self.assertFalse(her.get("/api/google/status").get_json()["connected"])

        # Her saves her own completely different Gmail + App Password
        r2 = her.post("/api/google/app-password",
                      json={"email": "her@gmail.com", "app_password": "eeee ffff gggg hhhh"},
                      headers=ORIGIN)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json()["email"], "her@gmail.com")
        self.assertEqual(verified, [("alice@gmail.com", "aaaabbbbccccdddd"),
                                    ("her@gmail.com", "eeeeffffgggghhhh")])

        # Disconnecting Alice does not touch Her
        self.assertFalse(alice.post("/api/google/disconnect", json={}, headers=ORIGIN).get_json()["connected"])
        self.assertTrue(her.get("/api/google/status").get_json()["connected"])
        self.assertEqual(her.get("/api/google/status").get_json()["email"], "her@gmail.com")
