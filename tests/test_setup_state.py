"""setup.py state: tells any AI agent whether it is talking to a new user."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import setup as S  # noqa: E402


def touch(root, rel, size=1):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write("x" * size)


class StateTests(unittest.TestCase):
    def test_empty_folder_is_a_new_user(self):
        with tempfile.TemporaryDirectory() as r:
            st, missing = S.state(r)
        self.assertEqual(st, "new")
        self.assertIn("your resume (data/resume.md)", missing)

    def test_partly_done(self):
        with tempfile.TemporaryDirectory() as r:
            touch(r, "data/resume.md", 500)
            st, missing = S.state(r)
        self.assertEqual(st, "partial")
        self.assertTrue(any("profile.yml" in m for m in missing))

    def test_tiny_resume_does_not_count(self):
        with tempfile.TemporaryDirectory() as r:
            touch(r, "data/resume.md", 10)
            touch(r, "config/profile.yml")
            st, missing = S.state(r)
        self.assertEqual(st, "partial")
        self.assertIn("your resume (data/resume.md)", missing)

    def test_everything_there_is_ready(self):
        with tempfile.TemporaryDirectory() as r:
            for rel in ("data/cv.json", "config/profile.yml", ".env"):
                touch(r, rel)
            touch(r, "data/resume.md", 500)
            self.assertEqual(S.state(r), ("ready", []))


if __name__ == "__main__":
    unittest.main()
