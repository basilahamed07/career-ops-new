"""End-to-end test of the "Make my CV" page: the page's REAL JavaScript (fetched from a real running
server) is executed by Node with a tiny stand-in for the browser page. A fake Claude makes the PDF,
so nothing is paid for. Skipped when Node is not installed.

Covers the bug where a broken script left the page spinning forever without ever starting the job.
"""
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

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from werkzeug.serving import make_server  # noqa: E402

from webapp import users as U  # noqa: E402
from webapp.app import create_app  # noqa: E402
from webapp.cvjobs import CVJobs  # noqa: E402

NODE = shutil.which("node")
JOB_URL = "https://example.com/jobs/42?ref=a&b=c"

# Stand-in for the browser page: just the elements and calls the CV page script uses.
NODE_HARNESS = r"""
const [BASE, COOKIE, SCRIPT_FILE] = process.argv.slice(2);
const fs = require('fs');
const els = {};
function el(id) {
  if (!els[id]) els[id] = { id, className: '', textContent: '', dataset: {}, src: '', href: '',
    scrollTop: 0, scrollHeight: 0, children: [], value: '', handlers: {},
    addEventListener(t, f) { this.handlers[t] = f; },
    appendChild(c) { this.children.push(c); }, replaceChildren(...c) { this.children = c; } };
  return els[id];
}
global.document = { getElementById: el,
  createElement: (t) => ({ tag: t, children: [], textContent: '', appendChild(c) { this.children.push(c); } }) };
el('app').dataset.url = JSON.parse(fs.readFileSync(SCRIPT_FILE + '.url', 'utf8'));
el('ok').className = 'hide'; el('fail').className = 'hide'; el('pick').className = 'hide';
const PICK = process.env.PICK_AGENT || '';
let clicked = false;
const realFetch = fetch, seen = [];
global.fetch = (path, opts = {}) => {
  seen.push((opts.method || 'GET') + ' ' + path.split('?')[0]);
  // what a browser adds on same-origin requests: the session cookie and the Origin header
  opts.headers = Object.assign({}, opts.headers || {}, { Cookie: COOKIE, Origin: BASE });
  return realFetch(BASE + path, opts);
};
const realSetTimeout = global.setTimeout;
global.setTimeout = (fn, ms, ...a) => realSetTimeout(fn, ms >= 200 ? 25 : ms, ...a);
eval(fs.readFileSync(SCRIPT_FILE, 'utf8'));
const t0 = Date.now();
(function check() {
  const out = (state, extra) => { console.log(JSON.stringify(Object.assign({ state, log: el('log').textContent,
    requests: seen }, extra))); process.exit(0); };
  if (!clicked && el('pick').className === '') {      // the person chooses an AI, then clicks
    clicked = true; el('agent').value = PICK;
    if (el('agent').handlers.change) el('agent').handlers.change();
    el('go').handlers.click();
  }
  if (els.ok.className === '') return out('ok', { pdf: els.pdf.src, dl: els.dl.href, dltext: els.dl.textContent });
  if (els.fail.className === '') return out('fail', { msg: els.msg.textContent });
  if (Date.now() - t0 > 20000) return out('timeout');
  setTimeout(check, 15);
})();
"""


@unittest.skipUnless(NODE, "node not installed")
class TestCVPageInBrowser(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(U, "generate_password_hash",
                              lambda pw, method="pbkdf2:sha256:1": _gen_hash(pw, method=method))
        p.start()
        self.addCleanup(p.stop)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.environ["JOBFINDER_SECRET"] = "test-secret-browser"
        users = os.path.join(self.tmp, "users.json")
        self.kit = os.path.join(self.tmp, "kit")
        for d in ("site", "output", os.path.join("data", "runs")):
            os.makedirs(os.path.join(self.kit, d))
        with open(os.path.join(self.kit, "site", "index.html"), "w") as f:
            f.write("<h1>jobs</h1>")
        with open(os.path.join(self.kit, "data", "runs", "2026-11-19-x.json"), "w") as f:
            json.dump({"jobs": [{"url": JOB_URL, "title": "AI Engineer"}]}, f)
        U.add_user("alice", "alice007", self.kit, os.path.join(self.kit, "site"), "admin", users)
        self.users = users

    CHOICES = [{"id": "agy", "name": "AGY", "ready": True, "reason": "", "note": "", "default_model": "",
                "models": [{"id": "m1", "name": "M1"}]}]

    def serve(self, runner):
        p = mock.patch.object(CVJobs, "choices", lambda s, kit: self.CHOICES)   # no real AI tools in tests
        p.start()
        self.addCleanup(p.stop)
        app = create_app(self.users, CVJobs(runner=runner))
        app.testing = True              # plain http in the test, so the cookie must not be Secure-only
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

    def run_page(self, base, cookie, op, pick=""):
        page = op.open(base + "/cv?url=" + urllib.parse.quote(JOB_URL, safe="")).read().decode()
        scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
        self.assertTrue(scripts, "CV page has no script")
        url_attr = re.search(r'data-url="([^"]*)"', page).group(1)
        script_file = os.path.join(self.tmp, "page.js")
        with open(script_file, "w") as f:
            f.write("\n".join(scripts))
        import html as H
        with open(script_file + ".url", "w") as f:
            json.dump(H.unescape(url_attr), f)
        harness = os.path.join(self.tmp, "harness.js")
        with open(harness, "w") as f:
            f.write(NODE_HARNESS)
        r = subprocess.run([NODE, harness, base, cookie, script_file], capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, PICK_AGENT=pick))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_click_make_cv_shows_live_steps_then_pdf(self):
        def runner(kit_dir, prompt, env, on_line=None):
            self.assertIn(JOB_URL, prompt)            # the exact job URL reached Claude
            on_line(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": "python3 scripts/make_pdf.py --cv x"}}]}}))
            time.sleep(0.15)                          # long enough for the page to poll while running
            with open(os.path.join(kit_dir, "output", "alice-acme-singapore-cv.pdf"), "wb") as f:
                f.write(b"%PDF-1.4 fake")
            on_line(json.dumps({"type": "result", "result": "PDF: output/alice-acme-singapore-cv.pdf"}))
            return 0, "PDF: output/alice-acme-singapore-cv.pdf"

        base, cookie, op = self.serve(runner)
        res = self.run_page(base, cookie, op)
        self.assertEqual(res["state"], "ok", res)
        self.assertIn("POST /api/cv", res["requests"])            # the page really started the job
        self.assertIn("Running: python3 scripts/make_pdf.py", res["log"])   # live steps were shown
        self.assertIn("Finished", res["log"])
        self.assertRegex(res["pdf"], r"^/cv/[0-9a-f]+/view$")
        self.assertEqual(res["dltext"], "Download PDF")
        body = op.open(base + res["pdf"]).read()
        self.assertTrue(body.startswith(b"%PDF"))                 # the iframe gets the real PDF

    def test_picked_agent_reaches_the_run(self):
        seen = []

        def runner(kit_dir, prompt, env, on_line=None):
            seen.append(env.get("CV_AGENT"))
            return 3, ""

        base, cookie, op = self.serve(runner)
        res = self.run_page(base, cookie, op, pick="agy")
        self.assertEqual(seen, ["agy"], res)
        self.assertEqual(res["msg"], "AGY (Antigravity) stopped with an error (code 3). See the steps below.")

    def test_unknown_agent_is_refused(self):
        base, cookie, op = self.serve(lambda *a: (0, ""))
        for body in ({"agent": "rm"}, {"agent": "agy", "model": "--bad"}):
            req = urllib.request.Request(base + "/api/cv", data=json.dumps(dict(body, url=JOB_URL)).encode(),
                                         headers={"Origin": base, "Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as e:
                op.open(req)
            self.assertEqual(e.exception.code, 400)

    def test_failure_shows_reason_on_page(self):
        base, cookie, op = self.serve(lambda k, p, e, on_line=None: (3, ""))
        res = self.run_page(base, cookie, op)
        self.assertEqual(res["state"], "fail", res)
        self.assertEqual(res["msg"], "Claude stopped with an error (code 3). See the steps below.")

    def test_second_click_opens_saved_cv_instantly(self):
        calls = []

        def runner(kit_dir, prompt, env, on_line=None):
            calls.append(1)
            with open(os.path.join(kit_dir, "output", "alice-acme-singapore-cv.pdf"), "wb") as f:
                f.write(b"%PDF-1.4 fake")
            return 0, "PDF: output/alice-acme-singapore-cv.pdf"

        base, cookie, op = self.serve(runner)
        first = self.run_page(base, cookie, op)
        self.assertEqual(first["state"], "ok", first)
        t0 = time.time()
        second = self.run_page(base, cookie, op)
        self.assertEqual(second["state"], "ok", second)
        self.assertEqual(len(calls), 1)                      # Claude was NOT run again
        self.assertIn("saved CV", second["log"])
        self.assertLess(time.time() - t0, 15)
        self.assertTrue(op.open(base + second["pdf"]).read().startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
