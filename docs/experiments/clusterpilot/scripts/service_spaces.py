"""Launch the isolated owner-page lab. Never starts a VM or contacts production."""
import argparse
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import threading
import time
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "ui/concept-dist/services"
BIN = ROOT / "node-rs/target/debug/examples/service_spaces"
SOURCES = ["compose", "systemd"]
READS = {"read", "project", "atlas", "map", "patterns", "patterns_without"}
MAX_BODY = 131072


def sample():
    """Same four services as the approved drawing. Never a live Tokyo scan."""
    def item(role, source="compose", instances=1):
        group = "studio-1" if source == "compose" else "system"
        return dict(scope=group, role=role, source=source, instances=instances, running=instances,
                    identity="sample-studio" if source == "compose" else role, state="running")
    return dict(profile="sample", observed=int(time.time()),
                items=[item("web", instances=2), item("worker"), item("redis.service", "systemd"),
                       item("clusterpilot-node-c.service", "systemd")],
                coverage=[dict(source=source, count=2, ok=True) for source in SOURCES])


def linux_summary(grant):
    """The source, profile, enrollment and expiry cannot be chosen by HTTP."""
    if not re.fullmatch(r"cpd[a-z0-9]{5,12}", grant["profile"]) or grant["sources"] != SOURCES:
        raise ValueError("expected a dedicated lab profile")
    if int(time.time()) >= grant["until"]:
        raise ValueError("grant expired")
    collector = Path(__file__).with_name("service_summary.py").read_text()
    code = "GRANT = " + repr(grant) + "\n" + collector
    result = subprocess.run(["colima", "ssh", "-p", grant["profile"], "--", "/usr/bin/python3", "-I", "-"],
                            input=code.encode(), capture_output=True, check=True, timeout=12)
    if len(result.stdout) > 262144:
        raise ValueError("summary too large")
    return json.loads(result.stdout)


class Workspace:
    def __init__(self, folder, grant=None):
        self.grant = grant
        self.until = grant["until"] if grant else int(time.time()) + 12 * 3600
        self.source = grant["source"] if grant else "sample"
        if grant and (not re.fullmatch(r"cpd[a-z0-9]{5,12}", grant["profile"]) or
                      not re.fullmatch(re.escape(grant["profile"]) + "-[0-9a-f]{12}", self.source) or
                      grant["sources"] != SOURCES or not 0 < self.until - int(time.time()) <= 3600):
            raise ValueError("invalid isolated read grant")
        self.lock = threading.Lock()
        self.proc = subprocess.Popen([BIN, folder, self.source, str(self.until)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env={})

    def pipe(self, body):
        self.proc.stdin.write(json.dumps(body, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()
        raw = self.proc.stdout.readline()
        if not raw:
            raise RuntimeError("workspace reader stopped")
        return json.loads(raw)

    def request(self, body):
        if not (body in ("workspace", "levels") or isinstance(body, dict) and len(body) == 1 and
                next(iter(body)) in READS | {"service"}):
            return {"error": "denied"}
        with self.lock:
            if int(time.time()) >= self.until:
                return {"error": "denied"}
            result = self.pipe(body)
            if result.get("collect") is not True:
                return result
            # A read never starts until the kernel has verified scope and revision.
            report = linux_summary(self.grant) if self.grant else sample()
            return self.pipe({"service": body["service"], "report": report})

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=4)
        self.proc.stdout.close()


class ServiceReader:
    """Local Agent tools. No user confirmation, target selection or raw pipe."""
    def __init__(self, lab, allow_inspect=False):
        self.lab = lab
        self.once = allow_inspect

    def call(self, operation):
        if operation == {"op": "inspect"}:
            if not self.once:
                return {"error": "denied"}
            self.once = False
            workspace = self.lab.request("workspace")
            if "error" in workspace:
                return workspace
            scan = workspace["discovery"]
            return self.lab.request({"service": dict(op="inspect", at=workspace["at"],
                device=scan["device"], request=scan["request"], services=[], projects=[])})
        if not isinstance(operation, dict) or operation.get("op") != "list" or set(operation) - {"op", "source", "start", "scope", "role", "id"}:
            return {"error": "denied"}
        start, source = operation.get("start", 0), operation.get("source")
        if (type(start) is not int or start < 0 or source not in (None, *SOURCES) or
                ("id" in operation and type(operation["id"]) is not int) or
                any(not isinstance(operation[k], str) or not 0 < len(operation[k]) <= 96
                    for k in ("scope", "role") if k in operation)):
            return {"error": "invalid_request"}
        snapshot = self.lab.request("workspace")
        if "error" in snapshot:
            return snapshot
        scan = snapshot["discovery"]
        rows = [r for r in scan["items"] if r["current"] and (not source or r["source"] == source)
                and all(r[k] == operation[k] for k in ("scope", "role", "id") if k in operation)]
        stamp = self.lab.pipe({"successor": "workspace"})
        if "error" in stamp or stamp["at"]["revision"] != snapshot["at"]["revision"]:
            return {"error": "stale"}
        # Business meaning is independently recovered from incoming project
        # edges under a fresh read-only identity, not from the owner's form.
        services = []
        for row in rows[start:start+12]:
            walk = {"root": {"id": row["id"], "at": stamp["at"]},
                    "steps": [{"direction": "incoming", "kind": None}], "repeat": False}
            page = self.lab.pipe({"successor": {"read": {"op": "explore", "walk": walk,
                                  "budget": {"scans": 1024, "output": 128}}}})
            if "error" in page:
                return page
            answer = page["answer"]
            projects = {n["id"]: n["name"] for n in answer["nodes"] if n["class"] == {"entity": "project"}}
            links = [d for d in answer["facts"] if d["fact"].get("source") in projects and
                     d["fact"].get("target") == row["id"]]
            item = {key: row[key] for key in ["id", "source", "scope", "role", "instances", "running", "state"]}
            item["projects"] = [{"name": projects[d["fact"]["source"]], "evidence": d.get("evidence")} for d in links]
            item["links_truncated"] = answer["truncated"]
            services.append(item)
        return dict(device=scan["device"], observed=scan["observed"], request=scan["request"],
                    found_in_sample=bool(rows), scope_note="本次记录中找到服务与确认项目归属是两个独立事实。缺失不代表没有部署。",
                    coverage=scan["coverage"], services=services, total=len(rows),
                    next=start+12 if start+12 < len(rows) else None)


def agent(folder, grant, allow_inspect):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    lab = Workspace(folder, grant)
    try:
        reader = ServiceReader(lab, allow_inspect)
        for line in sys.stdin:
            try:
                result = reader.call(json.loads(line)) if len(line) <= 1024 else {"error": "invalid_request"}
            except (ValueError, TypeError, RecursionError):
                result = {"error": "invalid_request"}
            except (OSError, RuntimeError, subprocess.SubprocessError):
                result = {"error": "unavailable"}
            print(json.dumps(result, ensure_ascii=False), flush=True)
    finally:
        lab.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, value, mime="application/json"):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; img-src data: blob:; worker-src blob:; "
                         "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        return self.headers.get_all("Host") == [self.server.addr]

    def do_GET(self):
        if not self.local():
            return self.reply(403, {})
        path = urlsplit(self.path).path
        if path == "/":
            return self.reply(200, (WEB / "cognition.html").read_bytes(), "text/html")
        if path in {"/static/cognition.js", "/static/cognition.css"}:
            return self.reply(200, (WEB / path[1:]).read_bytes(),
                              "text/javascript" if path.endswith(".js") else "text/css")
        return self.reply(404, {})

    def do_POST(self):
        if not (self.local() and self.path == "/api/cognition" and
                self.headers.get_all("Origin") == ["http://" + self.server.addr] and
                self.headers.get_content_type() == "application/json" and
                hmac.compare_digest(self.headers.get("X-Workspace-Key", ""), self.server.key)):
            return self.reply(403, {})
        try:
            length = int(self.headers["Content-Length"] or 0)
            if not 0 < length <= MAX_BODY or self.headers.get("Transfer-Encoding"):
                raise ValueError()
            body = json.loads(self.rfile.read(length))
            return self.reply(200, self.server.lab.request(body))
        except (ValueError, TypeError, RecursionError):
            return self.reply(400, {})
        except (RuntimeError, OSError, subprocess.SubprocessError):
            return self.reply(503, {})


def start(folder, grant, launch):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    lab = Workspace(folder, grant)
    try:
        initial = lab.request("workspace")
        if "error" in initial:
            raise RuntimeError("unable to reopen this isolated workspace")
        # The sample can open at the exact moment pictured in the design.
        # A real lab source is never queried on load.
        if not grant and not initial["discovery"]["request"]:
            result = lab.request({"service": dict(op="inspect", at=initial["at"], device=32,
                                                   request=None, services=[], projects=[])})
            if "error" in result:
                raise RuntimeError("unable to prepare the example: " + result["error"])
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.addr = "127.0.0.1:" + str(server.server_port)
            server.key = secrets.token_hex(16)
            server.lab = lab
            url = "http://" + server.addr + "/#" + server.key
            print(url, flush=True)
            if launch:
                webbrowser.open(url)
            server.serve_forever()
    finally:
        lab.close()


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grant", type=Path, help="owner-created temporary grant for one disposable Linux lab")
    parser.add_argument("--workspace", type=Path, help="dedicated lab directory, defaults to a fresh temporary directory")
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--agent", action="store_true", help="JSONL tools on stdin, no owner UI")
    parser.add_argument("--allow-inspect", action="store_true", help="grant one fresh inspection to the local Agent")
    args = parser.parse_args()
    grant = json.loads(args.grant.read_text()) if args.grant else None
    if args.agent:
        if args.open or not args.workspace:
            parser.error("--agent needs --workspace and cannot open the owner page")
        agent(args.workspace, grant, args.allow_inspect)
    elif args.allow_inspect:
        parser.error("--allow-inspect is for --agent only")
    elif args.workspace:
        start(args.workspace, grant, args.open)
    else:
        with tempfile.TemporaryDirectory(prefix="cp-service-view-") as temp:
            start(Path(temp), grant, args.open)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
