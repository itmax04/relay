"""`relay mcp`: a tiny stdio MCP server (stdlib) with one tool, `start_next_session`.

The agent calls it when a session ends and the work goes on in a new one. The server asks the owner
to confirm with an MCP elicitation (the client shows a box with accept / decline), and only on
"accept" opens a new agent session in Terminal. relay never switches a model by itself: the
owner's click is the switch.

Without elicitation support in the client nothing is launched; the tool says so and the agent falls
back to the recommendation line with the relay-next tag.
"""
import json
import os
import shlex
import subprocess
import sys
import tempfile

PROTOCOL = "2025-06-18"
TOOL = "start_next_session"
SCHEMA = {
    "type": "object",
    "properties": {
        "model": {"type": "string", "description": "Model for the new session, exactly as in the Tiers line."},
        "effort": {"type": "string", "description": "Reasoning effort, exactly as in the Tiers line."},
        "prompt": {"type": "string", "description": "Concrete first prompt of the new session."},
        "cwd": {"type": "string", "description": "Project directory (default: the server's directory)."},
    },
    "required": ["prompt"],
}
DESCRIPTION = ("Offer the owner a new Codex session for the next stage. Shows a confirm box; on accept "
               "opens the session in Terminal with the given model, effort and prompt. Call it instead "
               "of printing the relay-next tag.")


def launch_command(cwd, prompt, model=None, effort=None):
    """Shell command that starts a Codex session (mirrors LaunchCommand in the app)."""
    args = ["codex"]
    if model:
        args += ["-m", shlex.quote(model)]
    if effort:
        args += ["-c", shlex.quote(f"model_reasoning_effort={effort}")]
    args.append(shlex.quote(prompt))
    return f"cd {shlex.quote(cwd)} && " + " ".join(args)


def open_in_terminal(command):
    """Run `command` in a new Terminal window through a self-deleting .command file."""
    d = os.path.join(tempfile.gettempdir(), "relay-launch")
    os.makedirs(d, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix="relay-", suffix=".command", dir=d)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write('#!/bin/zsh -l\nexport PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"\n'
                f"rm -f {shlex.quote(path)}\n{command}\n")
    os.chmod(path, 0o700)
    subprocess.run(["open", "-a", "Terminal", path], check=True)


class Server:
    def __init__(self, inp, out, launcher=open_in_terminal):
        self.inp, self.out, self.launcher = inp, out, launcher
        self.elicit = False
        self._id = 0

    def send(self, msg):
        self.out.write(json.dumps(dict(msg, jsonrpc="2.0"), ensure_ascii=False) + "\n")
        self.out.flush()

    def _read(self):
        while True:
            line = self.inp.readline()
            if not line:
                return None
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if isinstance(msg, dict):
                return msg

    def serve(self):
        while True:
            msg = self._read()
            if msg is None:
                return 0
            self.handle(msg)

    def handle(self, msg):
        method, mid = msg.get("method"), msg.get("id")
        if method is None:  # a stray response
            return
        if method == "initialize":
            caps = (msg.get("params") or {}).get("capabilities") or {}
            self.elicit = "elicitation" in caps
            self.send({"id": mid, "result": {
                "protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                "serverInfo": {"name": "relay", "version": "1"}}})
        elif method == "tools/list":
            self.send({"id": mid, "result": {"tools": [
                {"name": TOOL, "description": DESCRIPTION, "inputSchema": SCHEMA}]}})
        elif method == "tools/call":
            p = msg.get("params") or {}
            if p.get("name") != TOOL:
                self.send({"id": mid, "error": {"code": -32602, "message": f"unknown tool {p.get('name')}"}})
            else:
                self.send({"id": mid, "result": self.call(p.get("arguments") or {})})
        elif method == "ping":
            self.send({"id": mid, "result": {}})
        elif mid is not None:
            self.send({"id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}})

    def _text(self, text, error=False):
        return {"content": [{"type": "text", "text": text}], "isError": error}

    def call(self, a):
        prompt = a.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            return self._text("prompt is required", True)
        model = a.get("model") if isinstance(a.get("model"), str) else None
        effort = a.get("effort") if isinstance(a.get("effort"), str) else None
        cwd = a.get("cwd") if isinstance(a.get("cwd"), str) and a.get("cwd") else os.getcwd()
        if not os.path.isdir(cwd):
            return self._text(f"cwd is not a directory: {cwd}", True)
        if not self.elicit:
            return self._text("This client cannot show a confirm box, so nothing was started. Print the "
                              "recommendation line and the relay-next tag instead.")
        what = " ".join(x for x in (model, effort) if x) or "default model"
        action = self.ask(f"Start a new Codex session ({what}) in {cwd}?\n\n{prompt.strip()[:600]}")
        if action != "accept":
            return self._text("The owner did not confirm. Do not start the session; "
                              "print the recommendation line and the relay-next tag instead.")
        try:
            self.launcher(launch_command(cwd, prompt.strip(), model, effort))
        except (OSError, subprocess.SubprocessError) as e:
            return self._text(f"Could not open Terminal: {e}", True)
        return self._text("Confirmed. The new session was opened in Terminal.")

    def ask(self, message):
        """Send an elicitation request and wait for its answer; return accept / decline / cancel."""
        self._id += 1
        rid = f"relay-{self._id}"
        self.send({"id": rid, "method": "elicitation/create", "params": {
            "message": message, "requestedSchema": {"type": "object", "properties": {}}}})
        while True:
            msg = self._read()
            if msg is None:
                return "cancel"
            if msg.get("id") == rid and "method" not in msg:
                return (msg.get("result") or {}).get("action") or "cancel"
            self.handle(msg)


def main():
    return Server(sys.stdin, sys.stdout).serve()
