"""AI agents come from config files, and the CV page lets the person pick one."""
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
from webapp import agents as WA  # noqa: E402


class ConfigTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(AR, "CONFIG_FILES", ("config/agents.json",))
        p.start()
        self.addCleanup(p.stop)

    def test_local_file_adds_and_overrides(self):
        with tempfile.TemporaryDirectory() as root:
            os.mkdir(os.path.join(root, "config"))
            for name, items in (("agents.json", [{"id": "a", "name": "A", "bin": "a"}]),
                                ("agents.local.json", [{"id": "a", "name": "A2"}, {"id": "new", "bin": "n"}])):
                with open(os.path.join(root, "config", name), "w") as f:
                    json.dump({"agents": items}, f)
            with mock.patch.object(AR, "CONFIG_FILES", ("config/agents.json", "config/agents.local.json")):
                got = AR.load_agents(root)
        self.assertEqual(list(got), ["a", "new"])
        self.assertEqual((got["a"]["name"], got["a"]["bin"]), ("A2", "a"))

    def test_prompt_text_is_never_substituted(self):
        c = AR.build_command("agy", "/bin/agy", "keep {model} here", env={})
        self.assertIn("keep {model} here", c)

    def test_picked_agent_never_switches(self):
        used = []

        def run(cmd, *a):
            used.append(cmd)
            return 1, ["boom"]
        with tempfile.TemporaryDirectory() as kit, \
                mock.patch.object(AR, "check_agent_ready", return_value=(True, "/bin/agy")):
            rc, agent, _ = AR.run_with_failover("p", kit, only="agy", model="m9", exec_fn=run)
        self.assertEqual((rc, agent, len(used)), (1, "agy", 1))
        self.assertEqual(used[0][used[0].index("--model") + 1], "m9")


class ChoiceTests(unittest.TestCase):
    CHOICES = [{"id": "agy", "name": "AGY", "ready": True, "models": [{"id": "m1", "name": "M1"}]},
               {"id": "codex", "name": "Codex", "ready": False, "models": []}]

    def test_only_listed_choices_are_accepted(self):
        self.assertTrue(WA.valid(self.CHOICES, "", ""))
        self.assertTrue(WA.valid(self.CHOICES, "agy", ""))
        self.assertTrue(WA.valid(self.CHOICES, "agy", "m1"))
        for agent, model in (("codex", ""), ("rm", ""), ("agy", "--yolo"), ("", "m1"), (None, ""), ("agy", [])):
            self.assertFalse(WA.valid(self.CHOICES, agent, model), (agent, model))


if __name__ == "__main__":
    unittest.main()
