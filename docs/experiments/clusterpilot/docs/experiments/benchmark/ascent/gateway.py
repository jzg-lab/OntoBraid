"""Private Unix socket, hidden key, pinned HTTPS route, no request or response log."""

import getpass
import json
import os
from pathlib import Path
import socket
import socketserver
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "cognition"))
from provider import RemoteError, transport

MODELS = (
    "deepseek-v4.1-flash-1214",
    "deepseek-v4-pro-0813",
    "deepseek-v4.1-flash-1017",
    "deepseek-v4-flash-0731",
)


def send(payload):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(57)
        sock.connect(str(Path.cwd().parent / "inference.sock"))
        sock.sendall(json.dumps(payload).encode() + b"\n")
        with sock.makefile("rb") as f:
            msg = json.loads(f.readline(4000000))
        if "failed" in msg:
            raise RemoteError(msg["failed"])
        return msg["response"]


def serve(work):
    os.umask(0o077)
    if not sys.stdin.isatty() or work.stat().st_mode & 0o077:
        raise RuntimeError("private workspace and TTY required")
    upstream = transport(getpass.getpass("Authorized benchmark key (hidden): ").strip())
    lock = threading.BoundedSemaphore(32)

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.request.settimeout(80)
            try:
                data = json.loads(self.rfile.readline(300000))
                if (
                    data["model"] not in MODELS
                    or not 1 <= data["max_tokens"] <= 8192
                    or set(data)
                    - {
                        "model",
                        "messages",
                        "thinking",
                        "temperature",
                        "max_tokens",
                        "response_format",
                        "reasoning_effort",
                    }
                ):
                    raise ValueError("settings")
                with lock:
                    value = upstream(data)
                result = dict(response=value)
            except RemoteError as exc:
                result = dict(failed=str(exc))
            except Exception:
                result = dict(failed="invalid")
            try:
                self.wfile.write(json.dumps(result).encode() + b"\n")
            except OSError:
                pass

    class Local(socketserver.ThreadingUnixStreamServer):
        daemon_threads = True
        request_queue_size = 48

    path = work / "inference.sock"
    try:
        with Local(str(path), Handler) as server:
            loop = threading.Thread(target=server.serve_forever, daemon=True)
            loop.start()
            while True:
                req = input("probe model index or quit> ")
                if req == "quit":
                    break
                if req not in {"0", "1", "2", "3"}:
                    continue
                model = MODELS[int(req)]
                start = time.monotonic()
                try:
                    reply = upstream(
                        dict(
                            model=model,
                            messages=[
                                dict(
                                    role="user", content="Reply with the single word OK"
                                )
                            ],
                            temperature=0,
                            thinking={"type": "disabled"},
                            max_tokens=16,
                        )
                    )
                    print(
                        model,
                        "match",
                        reply.get("model") == model,
                        "ready",
                        reply["choices"][0]["message"]["content"].strip() == "OK",
                        round(time.monotonic() - start, 2),
                    )
                except RemoteError as e:
                    print("gateway", str(e))
            server.shutdown()
    finally:
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    serve(Path(sys.argv[1]).resolve())
