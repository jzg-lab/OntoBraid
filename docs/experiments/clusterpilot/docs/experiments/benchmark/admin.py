"""Read-only administrator viewer. Separate local process, grant and origin.

The launcher is available to the OS account running the experiments. Normal
workspace grants and the product web server have no role in this process.
"""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import time
import webbrowser

from compare import compare
import protocol
from study import PLANS

WEB = Path(__file__).resolve().parent / "admin"
STATIC = {"/": ("index.html", "text/html"), "/view.js": ("view.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/icon.svg": ("icon.svg", "image/svg+xml"),
          "/details.js": ("details.js", "text/javascript")}
AGE = 4 * 3600
NO_STORE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin",
            "X-Frame-Options": "DENY", "Content-Security-Policy":
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'"}


class Library:
    def __init__(self):
        self.lock = threading.RLock()
        self.cache = {}

    def load(self, tag):
        with self.lock:
            folder = protocol.directory(tag)
            if folder.is_symlink() or not folder.is_dir() or (folder / "raw").is_symlink():
                raise ValueError("batch")
            paths = [*folder.glob("*.json"), folder/"evidence.sha256", *(folder/"raw").iterdir()]
            paths += list((protocol.HERE / "revisions").glob("*/" + tag + ".json"))
            paths.sort()
            if any(x.is_symlink() for x in paths):
                raise ValueError("batch")
            stamp = [(x.name, x.stat().st_mtime_ns, x.stat().st_size) for x in paths]
            if tag not in self.cache or stamp != self.cache[tag][0]:
                self.cache[tag] = stamp, protocol.load_run(tag, rescore=False)
            return self.cache[tag][1]

    def index(self):
        output, invalid, pending = [], [], []
        plans = []
        for file in sorted(PLANS.glob("*.json")):
            if file.is_symlink() or not re.fullmatch("[a-z0-9][a-z0-9-]{0,47}", file.stem):
                continue
            try:
                saved = protocol.read(file)
                tags = list(saved["runs"])
                if len(tags) == 2 and all(isinstance(t,str) and protocol.directory(t) for t in tags):
                    plans.append(dict(name=file.stem, tags=tags, question=saved["question"],
                                      declared=saved["declared"], count=len(saved["questions"]),
                                      used=len(saved["previously_tested"])))
            except (ValueError, KeyError, TypeError, OSError):
                continue
        if protocol.RUNS.exists():
            for folder in protocol.RUNS.iterdir():
                if not folder.is_dir() or not re.fullmatch("[a-z0-9][a-z0-9-]{0,47}", folder.name):
                    continue
                try:
                    if not folder.is_symlink() and (folder/"protocol.json").is_file() and not (folder/"evidence.sha256").exists():
                        if not (folder/"raw").is_symlink() and not (folder/"protocol.json").is_symlink():
                            p = protocol.read(folder/"protocol.json")
                            pending.append(dict(tag=folder.name, saved=len(list((folder/"raw").glob("*.json*"))),
                                                expected=p["repeat"] * len(p["questions"])))
                            continue
                    data = self.load(folder.name)
                    p, metrics = data["protocol"], data["metrics"]
                    output.append(dict(tag=data["tag"], started=p["started"], ended=data["finish"]["ended"],
                                       variant=p["variant"], profile=p["profile"], repeat=p["repeat"],
                                       attempts=len(metrics["events"]), count=len(metrics["by_case"]),
                                       critical=sum(x["critical"] > 0 for x in metrics["by_case"].values()),
                                       compatibility=protocol.fingerprint([p["source"]["driver"], p["source"]["runner"],
                                           p["source"]["judge"], p["model"], p["environment"], p["questions"]]),
                                       binary=protocol.fingerprint(p["binary"]),
                                       stable=data["finish"]["source_unchanged"], product=p["source"]["product"],
                                       judge=p["source"]["judge"], stability=metrics["stability"],
                                       revised=len((data.get("revision") or {}).get("changed", []))))
                except (ValueError, KeyError, TypeError, OSError):
                    invalid.append(folder.name)
        output.sort(key=lambda r: r["started"], reverse=True)
        return dict(runs=output, invalid=sorted(invalid), pending=pending, plans=plans)

    def request(self, url):
        if url == "/api/index":
            return self.index()
        if url == "/api/bank":
            return protocol.current_bank()
        if re.fullmatch(r"/api/history/[A-Z][0-9]{2,4}", url):
            key = url.split("/")[-1]
            signature = protocol.case_hashes(protocol.current_bank()).get(key)
            rows = []
            for entry in self.index()["runs"]:
                run = self.load(entry["tag"])
                stats = run["metrics"]["by_case"].get(key)
                if stats:
                    same = run["protocol"]["questions"][key] == signature
                    rows.append(dict(tag=entry["tag"], same=same, started=entry["started"], stats=stats))
            return rows
        if re.fullmatch(r"/api/run/[a-z0-9-]+", url):
            return self.load(url.split("/")[-1])
        if re.fullmatch(r"/api/compare/[a-z0-9-]+/[a-z0-9-]+", url):
            a, b = url.split("/")[-2:]
            return compare(self.load(a), self.load(b))
        match = re.fullmatch(r"/api/record/([a-z0-9-]+)/([A-Z][0-9]{2,4})/([1-9][0-9]{0,5})", url)
        if match:
            tag, key, n = match.groups()
            run = self.load(tag)
            case = next((c for c in run["bank"]["cases"] if c["id"] == key), None)
            if case is not None and int(n) <= run["protocol"]["repeat"]:
                evidence = protocol.evidence_path(protocol.directory(tag), case, int(n))
                return protocol.read(evidence)
        raise ValueError("Unknown route")


class Credentials:
    def __init__(self):
        self.lock = threading.Lock()
        self.once = secrets.token_urlsafe(32)
        self.session = None
        self.expires = time.monotonic() + 180
        self.entry = None

    def match(self, presented, required):
        return bool(required and time.monotonic() < self.expires and presented.isascii()
                    and secrets.compare_digest(presented, required))

    def unlock(self, token):
        with self.lock:
            if not self.match(token, self.once):
                return None
            self.once = None
            if self.entry:
                self.entry.unlink(missing_ok=True)
            self.session = secrets.token_urlsafe(32)
            self.expires = time.monotonic()+AGE
            return self.session

    def authorized(self, token, logout=False):
        with self.lock:
            ok = self.match(token, self.session)
            if ok and logout:
                self.session = None
            return ok


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        # Neither request data nor the one-time entry should ever reach the console.
        pass

    def reply(self, status, value, mime="application/json"):
        if mime == "application/json":
            value = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status)
        for k, v in NO_STORE.items():
            self.send_header(k, v)
        self.send_header("Content-Type", mime + ("; charset=utf-8" if mime != "image/svg+xml" else ""))
        self.send_header("Content-Length", str(len(value)))
        self.end_headers()
        try:
            self.wfile.write(value)
        except (ConnectionResetError, BrokenPipeError):
            pass

    def local(self):
        origin = self.headers.get("Origin")
        return (self.headers.get_all("Host") == [self.server.authority]
                and (origin is None or origin == "http://" + self.server.authority))

    def do_GET(self):
        if not self.local():
            return self.reply(403, {})
        if self.path in STATIC:
            file, mime = STATIC[self.path]
            return self.reply(200, (WEB/file).read_bytes(), mime)
        if not self.server.auth.authorized(self.headers.get("X-Benchmark-Admin", "")):
            return self.reply(401, {})
        try:
            result = self.server.library.request(self.path)
        except (ValueError, KeyError, TypeError, OSError):
            return self.reply(404, {"error": "unavailable"})
        self.reply(200, result)

    def do_POST(self):
        if not self.local() or self.headers.get("Origin") != "http://"+self.server.authority:
            return self.reply(403, {})
        token = self.headers.get("X-Benchmark-Admin", "")
        if self.path == "/api/unlock":
            session = self.server.auth.unlock(token)
            if session:
                return self.reply(200, {"session": session})
        elif self.path == "/api/lock" and self.server.auth.authorized(token, logout=True):
            return self.reply(200, {})
        return self.reply(401, {})


@contextmanager
def local():
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.authority = "127.0.0.1:" + str(server.server_port)
        server.auth = Credentials()
        server.library = Library()
        yield server


def serve(auto_open=True):
    os.umask(0o077)
    with local() as server, tempfile.TemporaryDirectory(prefix="clusterpilot-admin-") as tmp:
        entry = Path(tmp) / "进入实验室.html"
        server.auth.entry = entry
        link = "http://" + server.authority + "/#" + server.auth.once
        entry.write_text('<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
                         '<title>ClusterPilot · 管理员</title><meta http-equiv="refresh" content="0;url='
                         + link + '"><a href="' + link + '">进入测试实验室</a>', encoding="utf8")
        entry.chmod(0o600)
        print("ClusterPilot 测试实验室 · 仅限本机管理员 · 只读", flush=True)
        if not auto_open or not webbrowser.open(entry.as_uri()):
            print("请在三分钟内用本机浏览器打开一次性入口", entry, flush=True)
        print("关闭此终端或按 Control+C 结束。退出后，重新运行即可打开新会话。", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-open", action="store_true")
    serve(not parser.parse_args().no_open)
