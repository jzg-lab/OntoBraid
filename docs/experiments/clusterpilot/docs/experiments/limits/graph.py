"""Trusted bridge to the actual kernel. No credentials or grading code."""

import json
import subprocess
from contextlib import contextmanager

from common import ROOT, compact

BIN = ROOT / "target/release/cognition-limits"


class Reader:
    def __init__(self, proc, graph):
        self.proc = proc
        first = self.line(compact(graph))
        self.at = first["at"]
        self.build_us = first["build_us"]

    def line(self, s):
        self.proc.stdin.write(s + "\n")
        self.proc.stdin.flush()
        reply = self.proc.stdout.readline()
        if not reply:
            raise RuntimeError("fixture exited")
        return json.loads(reply)

    def query(
        self, key=None, width=512, scans=100000, cursor=None, hop=False, outgoing=False
    ):
        budget = {"scans": scans, "output": width}
        if cursor is not None:
            q = {"op": "resume", "cursor": cursor, "budget": budget}
        else:
            ref = {"at": self.at, "id": key}
            if hop:
                walk = {
                    "root": ref,
                    "steps": [
                        {
                            "direction": "outgoing" if outgoing else "incoming",
                            "kind": None,
                        }
                    ],
                    "repeat": False,
                }
                q = {"op": "explore", "walk": walk, "budget": budget}
            else:
                q = {
                    "op": "dependencies",
                    "object": ref,
                    "shared": not outgoing,
                    "budget": budget,
                }
        result = self.line(compact(q))
        value = result["value"]
        if "error" not in value:
            assert value["truncated"] == (value["cursor"] is not None)
            assert value["scans"] <= scans and len(value["links"]) <= width
        return value, result["us"]


@contextmanager
def opened(graph):
    with subprocess.Popen(
        [BIN], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf8"
    ) as proc:
        try:
            yield Reader(proc, graph)
        finally:
            if proc.poll() is None:
                proc.stdin.write("finish\n")
                proc.stdin.close()
            if proc.wait(timeout=15):
                raise RuntimeError("fixture failed")
