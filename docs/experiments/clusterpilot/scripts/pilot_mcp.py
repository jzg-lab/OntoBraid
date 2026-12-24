"""Narrow MCP client. No expected answers, no filesystem or admin tool for the model."""
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "node-rs/target")).resolve() / "debug/examples/cognition_world"
BIN = Path(os.environ.get("CLUSTERPILOT_PILOT_BINARY", BIN))


class Client:
    def __init__(self, directory, grant):
        self.path = directory
        self.grant = grant
        self.seq = 0
        self.trace = []

    def __enter__(self):
        self.worker = subprocess.Popen(
            [BIN, "pilot", "mcp", self.path, self.grant],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf8",
        )
        self.start = time.monotonic()
        try:
            self.initialize()
        except Exception:
            self.__exit__(True, None, None)
            raise
        return self

    def initialize(self):
        info = self.message("initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "isolated-harness", "version": "1"},
        })["result"]
        if info["protocolVersion"] != "2025-11-25":
            raise RuntimeError("MCP protocol mismatch")
        self.instructions = info["instructions"]
        self.message("notifications/initialized", {}, notify=True)
        self.tools = self.message("tools/list", {})["result"]["tools"]

    def __exit__(self, *exc):
        self.worker.stdin.close()
        self.worker.stdout.close()
        code = self.worker.wait(timeout=15)
        if code and exc[0] is None:
            raise RuntimeError(f"MCP exit {code}")

    def message(self, method, params, notify=False):
        data = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            self.seq += 1
            data["id"] = self.seq
        self.worker.stdin.write(json.dumps(data, ensure_ascii=False) + "\n")
        self.worker.stdin.flush()
        if notify:
            return
        response = json.loads(self.worker.stdout.readline())
        if response["id"] != self.seq or response["jsonrpc"] != "2.0":
            raise RuntimeError("unexpected MCP response")
        return response

    def call(self, name, /, **arguments):
        start = time.monotonic()
        data = self.message("tools/call", {"name": name, "arguments": arguments})
        if "result" in data:
            result = data["result"]
            reply = json.loads(result["content"][0]["text"])
            if result["isError"] != ("error" in reply):
                raise RuntimeError("inconsistent MCP tool status")
        else:
            reply = {"error": data["error"]["message"], "code": data["error"]["code"]}
        self.trace.append({
            "tool": name, "args": arguments, "reply": reply,
            "ms": round(1000 * (time.monotonic() - start)),
        })
        return reply
