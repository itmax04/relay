import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from relay import config, install, mcp  # noqa: E402


def run_server(messages, launcher):
    """Feed JSON-RPC messages to the server; answer elicitation requests from `launcher.answer`."""
    out = io.StringIO()
    inp = io.StringIO("".join(json.dumps(m) + "\n" for m in messages))
    mcp.Server(inp, out, launcher).serve()
    return [json.loads(line) for line in out.getvalue().splitlines()]


def init(elicit=True):
    caps = {"elicitation": {}} if elicit else {}
    return {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"capabilities": caps}}


def call(args, mid=2):
    return {"jsonrpc": "2.0", "id": mid, "method": "tools/call",
            "params": {"name": mcp.TOOL, "arguments": args}}


def answer(action, rid="relay-1"):
    return {"jsonrpc": "2.0", "id": rid, "result": {"action": action}}


class McpTest(unittest.TestCase):
    def setUp(self):
        self.cwd = tempfile.mkdtemp()
        self.launched = []

    def launcher(self, command):
        self.launched.append(command)

    def test_lists_the_tool(self):
        r = run_server([init(), {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}], self.launcher)
        self.assertEqual(r[1]["result"]["tools"][0]["name"], "start_next_session")

    def test_accept_launches_codex_with_model_and_effort(self):
        r = run_server([init(), call({"prompt": "Do it", "model": "gpt-5.6-terra", "effort": "medium",
                                      "cwd": self.cwd}), answer("accept")], self.launcher)
        ask = r[1]
        self.assertEqual(ask["method"], "elicitation/create")
        self.assertIn("gpt-5.6-terra medium", ask["params"]["message"])
        self.assertEqual(self.launched, [f"cd {self.cwd} && codex -m gpt-5.6-terra -c "
                                         "model_reasoning_effort=medium 'Do it'"])
        self.assertFalse(r[2]["result"]["isError"])
        self.assertIn("opened", r[2]["result"]["content"][0]["text"])

    def test_decline_and_cancel_launch_nothing(self):
        for action in ("decline", "cancel"):
            self.launched.clear()
            r = run_server([init(), call({"prompt": "x", "cwd": self.cwd}), answer(action)], self.launcher)
            self.assertEqual(self.launched, [])
            self.assertIn("relay-next tag", r[2]["result"]["content"][0]["text"])

    def test_no_elicitation_support_launches_nothing(self):
        r = run_server([init(elicit=False), call({"prompt": "x", "cwd": self.cwd})], self.launcher)
        self.assertEqual(self.launched, [])
        self.assertEqual(len(r), 2)
        self.assertIn("nothing was started", r[1]["result"]["content"][0]["text"])

    def test_bad_arguments(self):
        r = run_server([init(), call({"prompt": " "}), call({"prompt": "x", "cwd": "/no/such/dir"}, 3)],
                       self.launcher)
        self.assertTrue(r[1]["result"]["isError"])
        self.assertTrue(r[2]["result"]["isError"])
        self.assertEqual(self.launched, [])

    def test_prompt_is_shell_quoted(self):
        cmd = mcp.launch_command("/a b", "it's $(x)", None, None)
        self.assertEqual(cmd, "cd '/a b' && codex 'it'\"'\"'s $(x)'")


class McpInstallTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        p = mock.patch.object(config, "home", lambda *a: os.path.join(self.home, *a))
        p.start()
        self.addCleanup(p.stop)
        self.toml = os.path.join(self.home, ".codex", "config.toml")
        os.makedirs(os.path.dirname(self.toml))

    def read(self):
        with open(self.toml) as f:
            return f.read()

    def test_install_is_idempotent_and_keeps_other_entries(self):
        with open(self.toml, "w") as f:
            f.write('[features]\njs_repl = false\n\n[mcp_servers.notion]\nurl = "https://x"\n')
        install.install("codex")
        install.install("codex")
        text = self.read()
        self.assertEqual(text.count("[mcp_servers.relay]"), 1)
        self.assertIn("[mcp_servers.notion]", text)
        self.assertTrue(install.status("codex")["mcp_installed"])
        install.uninstall("codex")
        self.assertEqual(self.read(), '[features]\njs_repl = false\n\n[mcp_servers.notion]\nurl = "https://x"\n')
        self.assertFalse(install.status("codex")["mcp_installed"])

    def test_foreign_relay_entry_is_left_alone(self):
        with open(self.toml, "w") as f:
            f.write('[mcp_servers.relay]\ncommand = "other"\n')
        install.install("codex")
        self.assertEqual(self.read(), '[mcp_servers.relay]\ncommand = "other"\n')

    def test_rule_text_differs_per_agent(self):
        self.assertIn("wrap_up", install.rule_block("claude"))
        self.assertIn("start_next_session", install.rule_block("codex"))
        self.assertNotIn("wrap_up", install.rule_block("codex"))


if __name__ == "__main__":
    unittest.main()
