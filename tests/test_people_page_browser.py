"""End-to-end test of the People pages: the REAL page JavaScript (fetched from a real running server) is run by
Node with a tiny stand-in for the browser page (File, FormData and fetch come from Node 20). A fake AI does the
work, so nothing is paid for. Skipped when Node is not installed."""
import html as H
import http.cookiejar
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from unittest import mock

from werkzeug.security import generate_password_hash as _gen_hash

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from werkzeug.serving import make_server  # noqa: E402

import yaml  # noqa: E402

from webapp import people_admin as PA  # noqa: E402
from webapp import users as U  # noqa: E402
from webapp.app import create_app  # noqa: E402
from webapp.cvjobs import CVJobs  # noqa: E402

NODE = shutil.which("node")
RESUME = ("Jane Tester. Senior software engineer with 7 years in Python and cloud. Built a payments platform "
          "used by 40 clients, led a team of 5 engineers, cut costs by 30 percent and shipped 12 releases. "
          "Skills: Python, Go, AWS, Postgres. Education: BSc Computer Science 2014. " * 2)
OLD = "Carol Old. Engineer for 9 years. Led 4 people. Python and Go. " * 5
CV = {"name": "Carol", "summary": "Engineer", "skills": [{"group": "Code", "items": ["Python"]}], "experience": []}
CHOICES = [{"id": "agy", "name": "AGY", "ready": True, "reason": "", "note": "AGY runs with all permissions",
            "default_model": "", "models": [{"id": "m1", "name": "M1"}]}]

NODE_HARNESS = r"""
const [BASE, COOKIE, SCRIPT_FILE, SCENARIO] = process.argv.slice(2);
const fs = require('fs');
const DATA = JSON.parse(fs.readFileSync(SCRIPT_FILE + '.data', 'utf8'));
const store = {};
const els = new Proxy(store, { get: (t, k) => (typeof k === 'string' ? el(k) : t[k]) });
function el(id) {
  if (!store[id]) store[id] = { id, className: '', textContent: '', dataset: {}, src: '', href: '', type: '',
    scrollTop: 0, scrollHeight: 0, children: [], value: '', checked: false, disabled: false, files: [], handlers: {},
    addEventListener(t, f) { this.handlers[t] = f; },
    appendChild(c) { this.children.push(c); return c; }, replaceChildren(...c) { this.children = c; } };
  return store[id];
}
global.document = { getElementById: el,
  createElement: (t) => ({ tag: t, children: [], textContent: '', className: '', dataset: {}, handlers: {},
    addEventListener(e, f) { this.handlers[e] = f; }, appendChild(c) { this.children.push(c); return c; } }) };
Object.assign(el('main').dataset, DATA.main);
for (const k of ['wait', 'fail', 'ok', 'review']) el(k).className = 'hide';
const realFetch = fetch, seen = [], bodies = [];
global.fetch = (path, opts = {}) => {
  seen.push((opts.method || 'GET') + ' ' + path.split('?')[0]);
  if (opts.body && typeof opts.body !== 'string') {
    const o = {}; for (const [k, v] of opts.body.entries()) o[k] = (typeof v === 'string') ? v : ('FILE:' + v.name + ':' + v.size);
    bodies.push(o);
  }
  opts.headers = Object.assign({}, opts.headers || {}, { Cookie: COOKIE, Origin: BASE });
  return realFetch(BASE + path, opts);
};
const mkfile = (name, text) => new File([text], name);
const realSetTimeout = global.setTimeout;
global.setTimeout = (fn, ms, ...a) => realSetTimeout(fn, ms >= 200 ? 25 : ms, ...a);
eval(fs.readFileSync(SCRIPT_FILE, 'utf8'));
const t0 = Date.now();
let stage = 0, doneAt = 0;
function out(state, extra) {
  const li = (els.backups ? els.backups.children : []);
  const restores = li.map(x => x.children.filter(c => /restore/.test(c.className)).map(c => c.dataset.id)).flat();
  console.log(JSON.stringify(Object.assign({ state, requests: seen, bodies, log: els.log ? els.log.textContent : '',
    msg: els.msg ? els.msg.textContent : '', okmsg: els.okmsg ? els.okmsg.textContent : '',
    rsum: els.rsum ? els.rsum.children.map(c => c.textContent) : [], rchanges: els.rchanges ? els.rchanges.children.length : 0,
    steps: els.steps ? els.steps.children.map(c => c.textContent) : [], restores,
    anote: els.anote ? els.anote.textContent : '', addDisabled: els.add ? els.add.disabled : null,
    plist: els.plist ? els.plist.children.length : 0 }, extra || {})));
  process.exit(0);
}
function ready() { return els.agent && els.agent.children.length > 0; }
(function check() {
  if (Date.now() - t0 > 40000) return out('timeout');
  const failed = els.fail.className === '', ok = els.ok.className === '', review = els.review.className === '';
  if (stage === 0) {
    if (!ready()) return setTimeout(check, 15);
    stage = 1;
    els.agent.value = '';
    els.country.value = 'netherlands'; els.needsvisa.checked = true;
    if (SCENARIO === 'hub-create' || SCENARIO === 'hub-nocopy') {
      els.name.value = 'Bob'; els.password.value = 'bobpass99'; els.role.value = 'user';
      els.copyenv.checked = SCENARIO === 'hub-create';
      els.resume.files = [mkfile('cv.txt', DATA.resume)]; els.add.handlers.click();
    } else if (SCENARIO === 'hub-short-password') {
      els.name.value = 'bob'; els.password.value = 'abc'; els.resume.files = [mkfile('cv.txt', DATA.resume)];
      els.add.handlers.click();
    } else if (SCENARIO === 'hub-big-file') {
      els.name.value = 'bob'; els.password.value = 'bobpass99';
      els.resume.files = [mkfile('cv.txt', 'a'.repeat(Number(DATA.main.max) + 10))]; els.add.handlers.click();
    } else if (SCENARIO === 'hub-bad-type') {
      els.name.value = 'bob'; els.password.value = 'bobpass99'; els.resume.files = [mkfile('cv.exe', DATA.resume)];
      els.add.handlers.click();
    } else if (SCENARIO === 'chat-accept' || SCENARIO === 'chat-discard') {
      els.chatmsg.value = 'She now also knows Rust'; els.send.handlers.click();
    } else if (SCENARIO === 'upload-discard') {
      els.newresume.files = [mkfile('new.txt', DATA.resume)]; els.upload.handlers.click();
    } else if (SCENARIO === 'chat-empty') {
      els.chatmsg.value = '   '; els.send.handlers.click();
    }
    return setTimeout(check, 15);
  }
  if (stage === 1) {
    if (failed) return out('fail');
    if (review) {
      if (SCENARIO === 'chat-accept') { stage = 2; els.accept.handlers.click(); }
      else if (SCENARIO === 'chat-discard' || SCENARIO === 'upload-discard') { stage = 2; els.discard.handlers.click(); }
      else return out('review');
      return setTimeout(check, 15);
    }
    if (ok) { stage = 3; doneAt = Date.now(); return setTimeout(check, 15); }
    return setTimeout(check, 15);
  }
  if (stage === 2) {
    if (failed) return out('fail');
    if (ok) { stage = 3; doneAt = Date.now(); }
    return setTimeout(check, 15);
  }
  if (stage === 3) {                      // let the follow-up fetches (history, backups) finish
    const needPlist = SCENARIO === 'hub-create' && (!els.plist || els.plist.children.length === 0);
    const needRestore = SCENARIO === 'chat-accept' &&
      !(els.backups && els.backups.children.some(x => x.children.some(c => /restore/.test(c.className))));
    if ((needPlist || needRestore || Date.now() - doneAt < 120) && Date.now() - doneAt < 3000) {
      return setTimeout(check, 15);
    }
    return out('ok');
  }
})();
"""


@unittest.skipUnless(NODE, "node not installed")
class TestPeoplePagesInBrowser(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(U, "generate_password_hash",
                              lambda pw, method="pbkdf2:sha256:1": _gen_hash(pw, method=method))
        p.start()
        self.addCleanup(p.stop)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.environ["JOBFINDER_SECRET"] = "test-secret-people-browser"
        self.home = os.path.join(self.tmp, "home")
        self.src = os.path.join(self.tmp, "src")
        self.users = os.path.join(self.tmp, "users.json")
        for rel in ("scripts/run_daily.sh", "modes/profile-builder.md", "deploy/profile-prompt.txt",
                    "config/profile.example.yml", "data/tracker.md",
                    "deploy/people-chat-prompt.txt", "deploy/people-refresh-prompt.txt", "modes/resume-update.md",
                    "countries/netherlands.md"):
            os.makedirs(os.path.dirname(os.path.join(self.src, rel)), exist_ok=True)
            open(os.path.join(self.src, rel), "w").write("x\n")
        shutil.copy(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "profile.example.yml"),
                    os.path.join(self.src, "config", "profile.example.yml"))   # a real profile, so country settings can be applied
        self.kits = {}
        for name, role in (("alice", "admin"), ("carol", "user")):
            kit = os.path.join(self.home, "job-finder" if name == "alice" else "job-finder-" + name)
            for d in ("site", "config", "data"):
                os.makedirs(os.path.join(kit, d))
            open(os.path.join(kit, "site", "index.html"), "w").write("<h1>jobs</h1>")
            U.add_user(name, name + "007", kit, os.path.join(kit, "site"), role, self.users)
            self.kits[name] = kit
        ck = self.kits["carol"]
        open(os.path.join(ck, "data", "resume.md"), "w").write(OLD)
        open(os.path.join(ck, "data", "cv.json"), "w").write(json.dumps(CV))
        open(os.path.join(ck, "config", "profile.yml"), "w").write(yaml.safe_dump({"candidate": {"name": "Carol"}}))

    def runner(self, kit_dir, prompt, env, on_line=None):
        time.sleep(0.08)
        if os.path.isdir(os.path.join(kit_dir, "data", ".pending")):
            with open(os.path.join(kit_dir, "data/.pending/cv.json"), "w") as f:
                json.dump(dict(CV, skills=[{"group": "Code", "items": ["Python", "Rust"]}]), f)
            with open(os.path.join(kit_dir, "data/.pending/changes.md"), "w") as f:
                f.write("- Added Rust\n")
            return 0, "DONE update"
        with open(os.path.join(kit_dir, "config", "profile.yml"), "w") as f:
            f.write(yaml.safe_dump({"candidate": {"name": "Bob"}}))
        return 0, "DONE profile"

    def serve(self):
        real_safe = PA.safe_kit
        ps = mock.patch.object(PA, "safe_kit", lambda kit, home=None: real_safe(kit, home=home or self.home))
        ps.start()
        self.addCleanup(ps.stop)
        for cls in (CVJobs, PA.PeopleJobs):
            p = mock.patch.object(cls, "choices", lambda s, kit: CHOICES)
            p.start()
            self.addCleanup(p.stop)
        settings = dict(PA.load_settings(self.src), kits_root=self.home, min_free_disk_mb=1)
        self.pj = PA.PeopleJobs(runner=self.runner, users_path=self.users, src_root=self.src, home=self.home,
                                settings=settings, site_builder=lambda k, s: True)
        app = create_app(self.users, CVJobs(runner=lambda *a, **k: (0, "")), people_jobs=self.pj)
        app.testing = True
        srv = make_server("127.0.0.1", 0, app, threaded=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_port}"
        jar = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        op.open(urllib.request.Request(base + "/login", data=urllib.parse.urlencode(
            {"name": "alice", "password": "alice007"}).encode(), headers={"Origin": base}))
        cookie = "; ".join(f"{c.name}={c.value}" for c in jar)
        self.assertIn("jf_session=", cookie)
        return base, cookie, op

    def run_page(self, base, cookie, op, path, scenario):
        page = op.open(base + path).read().decode()
        scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
        self.assertTrue(scripts, "page has no script")
        main = {}
        for k in ("max", "types", "pwmin", "person"):
            m = re.search(r'data-%s="([^"]*)"' % k, page)
            if m:
                main[k] = H.unescape(m.group(1))
        self.assertIn("max", main, "page has no data-max")
        script_file = os.path.join(self.tmp, "page.js")
        open(script_file, "w").write("\n".join(scripts))
        json.dump({"main": main, "resume": RESUME}, open(script_file + ".data", "w"))
        harness = os.path.join(self.tmp, "harness.js")
        open(harness, "w").write(NODE_HARNESS)
        r = subprocess.run([NODE, harness, base, cookie, script_file, scenario], capture_output=True, text=True,
                           timeout=90)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_page_ids_exist(self):
        base, cookie, op = self.serve()
        hub = op.open(base + "/people").read().decode()
        for i in ("addform", "name", "password", "showpw", "role", "agent", "model", "mwrap", "anote", "resume",
                  "country", "needsvisa", "copyenv", "add", "wait", "t", "steps", "log", "fail", "msg", "ok", "okmsg"):
            self.assertIn('id="%s"' % i, hub, i)
        self.assertIn('accept=".pdf,.docx,.txt,.md"', hub)
        self.assertIn('<option value="netherlands">Netherlands</option>', hub)   # dropdown is built from countries/
        person = op.open(base + "/people/carol").read().decode()
        for i in ("newresume", "upload", "chatmsg", "send", "history", "agent", "model", "wait", "log", "fail",
                  "ok", "okmsg", "review", "rsum", "rchanges", "rwarn", "accept", "discard", "backups",
                  "runstat", "rundaily", "runsite", "runlog", "runout", "runtitle", "runchip", "runt", "runpre"):
            self.assertIn('id="%s"' % i, person, i)

    def test_create_flow_reaches_ok(self):
        base, cookie, op = self.serve()
        res = self.run_page(base, cookie, op, "/people", "hub-create")
        self.assertEqual(res["state"], "ok", res)
        self.assertIn("POST /api/people", res["requests"])
        body = [b for b in res["bodies"] if "resume" in b][0]
        self.assertEqual(body["name"], "bob")
        self.assertEqual(body["copy_env"], "1")
        self.assertTrue(body["resume"].startswith("FILE:cv.txt:"))
        self.assertEqual(U.check_login("bob", "bobpass99", self.users)["role"], "user")
        self.assertTrue(any("bob" in s.lower() or "done" in s.lower() for s in res["steps"]) or res["steps"])
        self.assertGreaterEqual(res["plist"], 1)

    def test_unticked_share_box_is_sent(self):
        base, cookie, op = self.serve()
        res = self.run_page(base, cookie, op, "/people", "hub-nocopy")
        self.assertEqual(res["state"], "ok", res)
        body = [b for b in res["bodies"] if "resume" in b][0]
        self.assertEqual(body["copy_env"], "0")
        env = open(os.path.join(self.home, "job-finder-bob", ".env")).read()
        self.assertNotIn("APIFY", env)

    def test_client_side_checks_stop_before_any_upload(self):
        base, cookie, op = self.serve()
        for scenario, word in (("hub-short-password", "password"), ("hub-big-file", "big"), ("hub-bad-type", "type")):
            res = self.run_page(base, cookie, op, "/people", scenario)
            self.assertEqual(res["state"], "fail", (scenario, res))
            self.assertIn(word, res["msg"].lower(), scenario)
            self.assertNotIn("POST /api/people", res["requests"], scenario)
        self.assertFalse(os.path.exists(os.path.join(self.home, "job-finder-bob")))

    def test_chat_flow_review_accept_ok(self):
        base, cookie, op = self.serve()
        res = self.run_page(base, cookie, op, "/people/carol", "chat-accept")
        self.assertEqual(res["state"], "ok", res)
        reqs = res["requests"]
        self.assertIn("POST /api/people/carol/chat", reqs)
        self.assertTrue(any(r.startswith("POST /api/people/job/") and r.endswith("/accept") for r in reqs), reqs)
        self.assertIn("Rust", open(os.path.join(self.kits["carol"], "data", "cv.json")).read())
        self.assertTrue(res["restores"], res)                           # an Undo button for the new backup appeared
        self.assertRegex(res["restores"][0], r"^\d{8}-\d{6}$")

    def test_chat_review_then_discard_changes_nothing(self):
        base, cookie, op = self.serve()
        res = self.run_page(base, cookie, op, "/people/carol", "chat-discard")
        self.assertEqual(res["state"], "ok", res)
        self.assertTrue(any(r.endswith("/discard") for r in res["requests"]), res["requests"])
        self.assertNotIn("Rust", open(os.path.join(self.kits["carol"], "data", "cv.json")).read())

    def test_upload_flow_review_discard(self):
        base, cookie, op = self.serve()
        res = self.run_page(base, cookie, op, "/people/carol", "upload-discard")
        self.assertEqual(res["state"], "ok", res)
        self.assertIn("POST /api/people/carol/resume", res["requests"])
        self.assertEqual(open(os.path.join(self.kits["carol"], "data", "resume.md")).read(), OLD)

    def test_empty_chat_message_is_not_sent(self):
        base, cookie, op = self.serve()
        res = self.run_page(base, cookie, op, "/people/carol", "chat-empty")
        self.assertEqual(res["state"], "fail", res)
        self.assertNotIn("POST /api/people/carol/chat", res["requests"])


if __name__ == "__main__":
    unittest.main()
