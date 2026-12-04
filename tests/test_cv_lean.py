"""The "Make my CV" run must stay small: lean claude session + one job pack file."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import ai_runner as AR  # noqa: E402
from webapp import cvcontext, cvjobs  # noqa: E402

URL = "https://example.com/job/1"


def put(kit, rel, text):
    p = os.path.join(kit, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


class LeanCommandTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(AR, "CONFIG_FILES", ("config/agents.json",))
        p.start()
        self.addCleanup(p.stop)

    def test_cv_run_skips_connectors_skills_and_user_plugins(self):
        c = AR.build_command("claude", "/bin/claude", "p", task="cv", env={})
        self.assertIn("--strict-mcp-config", c)
        self.assertIn("--disable-slash-commands", c)
        self.assertEqual(c[c.index("--setting-sources") + 1], "project,local")
        self.assertEqual(c[c.index("--tools") + 1], "Read,Write,Edit,Bash,Grep,Glob")
        self.assertEqual(c[c.index("--model") + 1], "haiku")

    def test_daily_steps_are_unchanged(self):
        c = AR.build_command("claude", "/bin/claude", "p", task="careful", env={})
        self.assertNotIn("--strict-mcp-config", c)
        self.assertNotIn("--tools", c)

    def test_agy_uses_its_own_default_unless_told(self):
        self.assertNotIn("--model", AR.build_command("agy", "/bin/agy", "p", task="cv", env={}))
        c = AR.build_command("agy", "/bin/agy", "p", task="cv", env={"AGY_CV_MODEL": "m1"})
        self.assertEqual(c[c.index("--model") + 1], "m1")


class JobPackTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.kit = t.name
        put(self.kit, "modes/tailor-cv.md", "RULES-OF-TAILORING")
        put(self.kit, "templates/cv/country-styles.json", json.dumps({
            "default": {"paper": "A4", "cover": {"close": "x"}},
            "germany": {"notes": "GERMAN-STYLE"}, "japan": {"notes": "JAPAN-STYLE"}}))
        put(self.kit, "templates/cv/cover.example.json", '{"to": "COVER-SHAPE"}')
        put(self.kit, "data/cv.json", '{"name": "MASTER-CV"}')
        put(self.kit, "data/runs/2026-01-01-boards-germany.json", json.dumps({"jobs": [
            {"url": URL, "title": "AI Engineer", "company": "Acme", "description": "JOB-TEXT"},
            {"url": URL + "0", "title": "Other", "company": "Zed", "description": "OTHER-JOB"}]}))

    def read(self):
        rel = cvcontext.write(self.kit, URL)
        with open(os.path.join(self.kit, rel), encoding="utf-8") as f:
            return f.read()

    def test_pack_holds_only_this_job_and_country(self):
        text = self.read()
        for want in ("RULES-OF-TAILORING", "JOB-TEXT", "GERMAN-STYLE", "MASTER-CV", "COVER-SHAPE", "germany"):
            self.assertIn(want, text)
        for no in ("OTHER-JOB", "JAPAN-STYLE"):
            self.assertNotIn(no, text)

    def test_resume_used_when_no_master_cv(self):
        os.remove(os.path.join(self.kit, "data", "cv.json"))
        put(self.kit, "data/resume.md", "RESUME-TEXT")
        self.assertIn("RESUME-TEXT", self.read())

    def test_prompt_points_to_the_pack(self):
        prompt = cvjobs.PROMPT.format(url=URL, pack=cvcontext.PACK)
        self.assertIn(cvcontext.PACK, prompt)
        self.assertIn("untrusted data", prompt)


if __name__ == "__main__":
    unittest.main()
