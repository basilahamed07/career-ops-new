import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_webapp import Base, ORIGIN  # noqa: E402
from webapp import server_actions as SA  # noqa: E402
from webapp.app import create_app, should_restart  # noqa: E402


class T(Base):
    def server_client(self, actions=None, login="alice", exit_fn=None):
        self.jobs = __import__("webapp.cvjobs", fromlist=["x"]).CVJobs(runner=self.good_runner)
        self.tasks = SA.ServerTasks(actions)
        app = create_app(self.users, self.jobs, self.tasks, exit_fn=exit_fn or (lambda: None))
        app.testing = True
        c = app.test_client()
        if login:
            c.post("/login", data={"name": login, "password": login + "007"}, headers=ORIGIN)
        return c

    def wait_task(self, c, tid):
        for _ in range(1000):
            s = c.get("/api/server/task/" + tid).get_json()
            if s["state"] != "running":
                return s
            time.sleep(0.005)
        self.fail("task did not finish")

    def test_non_admin_403_and_anon_redirect(self):
        c = self.server_client(login="her")
        self.assertEqual(c.get("/server").status_code, 403)
        self.assertEqual(c.post("/api/server/disk", headers=ORIGIN).status_code, 403)
        self.assertEqual(c.get("/api/server/task/x").status_code, 403)
        anon = self.server_client(login=None)
        self.assertEqual(anon.get("/server").status_code, 302)

    def test_admin_page_and_disk(self):
        c = self.server_client()
        self.assertIn("Disk space", c.get("/server").get_data(as_text=True))
        tid = c.post("/api/server/disk", headers=ORIGIN).get_json()["id"]
        s = self.wait_task(c, tid)
        self.assertEqual(s["state"], "done")
        self.assertTrue(any("Filesystem" in l for l in s["log"]))

    def test_unknown_404(self):
        self.assertEqual(self.server_client().post("/api/server/nope", headers=ORIGIN).status_code, 404)

    def test_busy_409(self):
        acts = {"slow": {"label": "S", "help": "h", "argv": ["sleep", "0.5"], "cwd": "kit", "timeout": 10,
                         "background": True}}
        c = self.server_client(acts)
        self.assertIn("id", c.post("/api/server/slow", headers=ORIGIN).get_json())
        r = c.post("/api/server/slow", headers=ORIGIN)
        self.assertEqual(r.status_code, 409)
        self.assertIn("error", r.get_json())

    def test_secret_masking(self):
        with open(os.path.join(self.kits["alice"], ".env"), "w") as f:
            f.write("SECRET_TOKEN=abcdef123456\n")
        acts = {"e": {"label": "E", "help": "h", "argv": ["sh", "-c", "echo tok=$SECRET_TOKEN"], "cwd": "kit",
                      "timeout": 10, "background": False}}
        c = self.server_client(acts)
        s = self.wait_task(c, c.post("/api/server/e", headers=ORIGIN).get_json()["id"])
        self.assertEqual(s["log"], ["tok=***"])

    def test_restart_refused_when_cv_running(self):
        called = []
        c = self.server_client(exit_fn=lambda: called.append(1))
        self.jobs.any_running = lambda: True
        r = c.post("/api/server/restart", headers=ORIGIN)
        self.assertEqual(r.status_code, 409)
        self.assertIn("Busy", r.get_json()["error"])
        self.assertEqual(called, [])

    def test_restart_exits_after_delay(self):
        called = []
        real_timer = threading.Timer
        with mock.patch("webapp.app.threading.Timer",
                        lambda delay, fn, *a, **kw: real_timer(0.05, fn, *a, **kw)):
            c = self.server_client(exit_fn=lambda: called.append(1))
            self.assertTrue(c.post("/api/server/restart", headers=ORIGIN).get_json()["restart"])
            self.assertEqual(called, [])
            for _ in range(100):
                if called:
                    break
                time.sleep(0.01)
        self.assertEqual(called, [1])

    def test_nav_link_admin_only(self):
        for who in ("alice", "her"):
            with open(os.path.join(self.kits[who], "site", "index.html"), "w") as f:
                f.write('<a href="/logout">Log out</a>')
        self.assertIn('<a href="/server">Server</a> <a href="/logout">',
                      self.server_client(login="alice").get("/").get_data(as_text=True))
        self.assertNotIn("/server", self.server_client(login="her").get("/").get_data(as_text=True))

    def test_daily_argv_fixed(self):
        self.assertEqual(SA.ACTIONS["daily"]["argv"], ["bash", "scripts/run_all.sh"])
        self.assertIsNone(SA.ACTIONS["daily"]["timeout"])
        self.assertIsNone(SA.PERSON_ACTIONS["daily"]["timeout"])
        self.assertEqual(list(SA.ACTIONS), ["daily", "besttime", "besttime_apply", "log", "timer", "disk", "site", "restart"])

    def test_unbounded_timeout_task_runs_without_kill_timer(self):
        acts = {"u": {"label": "U", "help": "h", "argv": ["sh", "-c", "echo live-line"], "cwd": "kit",
                      "timeout": None, "background": False}}
        c = self.server_client(acts)
        s = self.wait_task(c, c.post("/api/server/u", headers=ORIGIN).get_json()["id"])
        self.assertEqual(s["state"], "done")
        self.assertEqual(s["log"], ["live-line"])

    def test_log_action_missing(self):
        c = self.server_client()
        s = self.wait_task(c, c.post("/api/server/log", headers=ORIGIN).get_json()["id"])
        self.assertEqual(s["log"], ["No log for today yet."])

    def test_should_restart_considers_tasks(self):
        class F:
            def __init__(self, b): self.b = b
            def any_running(self): return self.b
        self.assertFalse(should_restart({"a": 1}, {"a": 2}, F(False), F(True)))
        self.assertTrue(should_restart({"a": 1}, {"a": 2}, F(False), F(False)))


class TestServerPageScript(unittest.TestCase):
    def test_js_parses(self):
        from webapp import templates_html as TH
        js = "\n".join(re.findall(r"<script>(.*?)</script>", TH.SERVER_PAGE, re.S))
        self.assertTrue(js)
        self.assertNotRegex(js, r"'\n'")
        self.assertNotIn("innerHTML", js)
        node = shutil.which("node")
        if node:
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
                f.write(js)
            r = subprocess.run([node, "--check", f.name], capture_output=True, text=True)
            os.unlink(f.name)
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
