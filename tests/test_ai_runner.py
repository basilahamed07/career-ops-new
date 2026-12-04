import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import ai_runner as AR  # noqa: E402
from webapp.cvjobs import parse_event  # noqa: E402


class AiRunnerTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(AR, "CONFIG_FILES", ("config/agents.json",))
        p.start()
        self.addCleanup(p.stop)
        self.kit = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.kit, True)
        os.makedirs(os.path.join(self.kit, "data"), exist_ok=True)

    def test_agent_order_and_override(self):
        self.assertEqual(
            AR.agent_order({}),
            ["claude", "agy", "codex", "gemini", "kiro", "copilot", "cursor", "aider", "openhands", "ori", "alphacode"],
        )
        self.assertEqual(AR.agent_order({"AI_AGENTS": "agy, codex, unknown, claude, agy"}),
                         ["agy", "codex", "claude"])
        # Task-specific routing from config/agents.json and env override
        self.assertEqual(AR.agent_order({}, task="quick")[:4], ["claude", "agy", "gemini", "aider"])
        self.assertEqual(AR.agent_order({}, task="careful")[:4], ["claude", "agy", "kiro", "copilot"])
        self.assertEqual(AR.agent_order({"AI_AGENTS_QUICK": "gemini, agy"}, task="quick"), ["gemini", "agy"])

    def test_rate_limit_detection(self):
        self.assertTrue(AR.is_rate_limited("You've hit your 5-hour limit · resets 1:10pm (UTC)"))
        self.assertTrue(AR.is_rate_limited("HTTP 429 Too Many Requests"))
        self.assertTrue(AR.is_rate_limited("Error: quota exceeded for model"))
        self.assertFalse(AR.is_rate_limited("DONE singapore shown=20"))

    def test_build_command_variants(self):
        c = AR.build_command("claude", "/bin/claude", "hi", task="quick",
                             allowed_tools=["Read"], stream_json=True)
        self.assertIn("claude-haiku-5-5", c)
        self.assertIn("--allowedTools", c)
        self.assertIn("--output-format", c)

        a = AR.build_command("agy", "/bin/agy", "hi", task="quick",
                             env={"AGY_QUICK_MODEL": "gemini-3.8-flash-low"}, stream_json=True)
        self.assertIn("--dangerously-skip-permissions", a)
        self.assertIn("gemini-3.8-flash-low", a)
        self.assertIn("--output-format", a)

        x = AR.build_command("codex", "/bin/codex", "hi")
        self.assertEqual(x[:3], ["/bin/codex", "exec", "--full-auto"])

        g = AR.build_command("gemini", "/bin/gemini", "hi")
        self.assertEqual(g[:4], ["/bin/gemini", "-p", "hi", "--yolo"])

        k = AR.build_command("kiro", "/bin/kiro-cli", "hi")
        self.assertEqual(k, ["/bin/kiro-cli", "chat", "--no-interactive", "--trust-all-tools", "hi"])

        cp = AR.build_command("copilot", "/bin/copilot", "hi")
        self.assertEqual(cp[:4], ["/bin/copilot", "-p", "hi", "--allow-all-tools"])

        cu = AR.build_command("cursor", "/bin/cursor-agent", "hi")
        self.assertEqual(cu[:4], ["/bin/cursor-agent", "-p", "--force", "hi"])

        ai = AR.build_command("aider", "/bin/aider", "hi", env={"AIDER_MODEL": "openrouter/anthropic/claude-3.5-haiku"})
        self.assertEqual(ai, ["/bin/aider", "--no-git", "--yes-always", "--model",
                              "openrouter/anthropic/claude-3.5-haiku", "--message", "hi"])

        oh = AR.build_command("openhands", "/bin/openhands", "hi")
        self.assertEqual(oh, ["/bin/openhands", "--headless", "--override-with-envs", "-t", "hi"])

        oi = AR.build_command("ori", "/bin/ori", "hi")
        self.assertEqual(oi, ["/bin/ori", "claude", "-p", "hi"])

    def test_failover_on_rate_limit_and_cooldown(self):
        calls = []
        logs = []

        def fake_exec(cmd, kit_dir, env, timeout_secs, on_line):
            agent = os.path.basename(cmd[0])
            calls.append(agent)
            if agent == "claude":
                return 1, ["You've hit your 5-hour limit · resets 1:10pm (UTC)"]
            return 0, ["OK done"]

        rc, used, lines = AR.run_with_failover(
            "score jobs",
            self.kit,
            task="quick",
            agents=[("claude", "/bin/claude"), ("agy", "/bin/agy")],
            exec_fn=fake_exec,
            on_line=logs.append,
        )
        self.assertEqual((rc, used, lines), (0, "agy", ["OK done"]))
        self.assertEqual(calls, ["claude", "agy"])
        self.assertTrue(any("switching automatically to agy" in l for l in logs))

        # Second call skips rate-limited claude and goes straight to agy
        calls.clear()
        rc2, used2, _ = AR.run_with_failover(
            "score jobs 2",
            self.kit,
            task="careful",
            agents=[("claude", "/bin/claude"), ("agy", "/bin/agy")],
            exec_fn=fake_exec,
        )
        self.assertEqual((rc2, used2), (0, "agy"))
        self.assertEqual(calls, ["agy"])

    def test_cooldown_still_falls_back_if_all_cooled(self):
        AR._set_cooldown(self.kit, "agy", clear=False)
        calls = []

        def ok_exec(cmd, kit_dir, env, timeout_secs, on_line):
            calls.append(os.path.basename(cmd[0]))
            return 0, ["ok"]

        rc, used, _ = AR.run_with_failover(
            "hi", self.kit, agents=[("agy", "/bin/agy")], exec_fn=ok_exec
        )
        self.assertEqual((rc, used, calls), (0, "agy", ["agy"]))

    def test_busy_agent_routes_to_next_free_agent_and_shares_state_dir(self):
        state_dir = os.path.join(self.kit, "shared-pool")
        env = {"AI_STATE_DIR": state_dir}
        calls = []
        logs = []

        def ok_exec(cmd, kit_dir, e, timeout_secs, on_line):
            calls.append(os.path.basename(cmd[0]))
            return 0, ["OK"]

        # Simulate claude currently working on another task (holding its busy lock)
        with AR._hold_busy_lock(self.kit, "claude", env=env):
            self.assertTrue(AR.is_agent_busy(self.kit, "claude", env=env))
            self.assertFalse(AR.is_agent_busy(self.kit, "agy", env=env))
            rc, used, _ = AR.run_with_failover(
                "score", self.kit, task="careful", env=env,
                agents=[("claude", "/bin/claude"), ("agy", "/bin/agy")],
                exec_fn=ok_exec, on_line=logs.append,
            )
        self.assertEqual((rc, used, calls), (0, "agy", ["agy"]))
        self.assertTrue(any("claude is busy on another task" in l for l in logs))
        self.assertFalse(AR.is_agent_busy(self.kit, "claude", env=env))

    def test_parse_event_supports_agy_and_failover_lines(self):
        self.assertEqual(parse_event("[ai_runner] claude rate/usage limit — switching automatically to agy"),
                         (["[ai_runner] claude rate/usage limit — switching automatically to agy"], None))
        tool_ev = json.dumps({
            "event": "step_update",
            "step_update": {
                "step_type": "tool", "state": "ACTIVE", "tool_name": "read_file",
                "tool_info": {"parameters": {"Path": "/tmp/resume.md"}}
            }
        })
        self.assertEqual(parse_event(tool_ev), (["Reading /tmp/resume.md"], None))
        res_ev = json.dumps({
            "event": "result",
            "result": {"status": "SUCCESS", "response": "PDF: output/x.pdf",
                       "num_turns": 4, "usage": {"input_tokens": 1000, "output_tokens": 50}}
        })
        self.assertEqual(parse_event(res_ev), (["Finished - 4 steps, 1,050 tokens"], "PDF: output/x.pdf"))


if __name__ == "__main__":
    unittest.main()
