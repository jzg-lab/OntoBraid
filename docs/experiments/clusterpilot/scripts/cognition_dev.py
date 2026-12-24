"""Open a local development workspace with a separate, read-only lab session.

The Rust host writes one loopback URL to stdout. Keep the lab alive for that
host's lifetime. Neither the workspace RPC nor the assistant gets a lab grant.
"""
import argparse
import os
from pathlib import Path
import re
import signal
import sys
import tempfile
import threading
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docs/experiments/benchmark"))
import admin


class DevHandler(admin.Handler):
    """Reuse the archived viewer and its access checks without editing the edition."""

    def do_GET(self):
        if not self.local():
            return self.reply(403, {})
        if self.path == "/development.js":
            return self.reply(200, Path(__file__).with_suffix(".js").read_bytes(), "text/javascript")
        if self.path == "/development.css":
            return self.reply(200, Path(__file__).with_suffix(".css").read_bytes(), "text/css")
        if self.path == "/start":
            return self.reply(200, (
                '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                '<title>打开开发版 · ClusterPilot</title><link rel="icon" href="/icon.svg">'
                '<link rel="stylesheet" href="/style.css">'
                '<script type="module" src="/development.js"></script>'
                '<main id="lock"><img src="/icon.svg" width="40" height="40" alt="">'
                '<h1>ClusterPilot 开发版</h1><p role="status">正在打开本机工作区…</p></main>'
            ).encode(), "text/html")
        if self.path == "/from-workspace":
            html = (admin.WEB / "index.html").read_bytes()
            return self.reply(200, html.replace(b"</head>", (
                b'<link rel="stylesheet" href="/development.css">'
                b'<script type="module" src="/development.js"></script></head>'
            ), 1), "text/html")
        return super().do_GET()


def workspace(line, atlas):
    suffix = "" if atlas else r"#([a-f0-9]{32})"
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/" + suffix, line)
    if not match or int(match[1]) > 65535:
        raise ValueError("本机工作区地址无效")
    return match[1], "" if atlas else match[2]


def private_entry(server, directory, port, key):
    # Fragments never enter HTTP request paths. The one-time grant is exchanged
    # and removed at the lab origin before navigating to the workspace.
    entry = Path(directory) / "打开开发版.html"
    server.auth.entry = entry
    target = f"http://{server.authority}/start#{server.auth.once}:{port}:{key}"
    entry.write_text(
        '<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
        '<title>ClusterPilot · 本机开发版</title>'
        f'<meta http-equiv="refresh" content="0;url={target}">'
        f'<a href="{target}">打开开发版</a>', encoding="utf8")
    entry.chmod(0o600)
    return entry


def launch(atlas, auto_open):
    # The disposable atlas prints its sample summary before the address.
    url = next((line.strip() for line in sys.stdin if line.startswith("http://127.0.0.1:")), "")
    if not url:
        raise SystemExit("未收到工作区地址，请检查内核是否启动。")
    port, key = workspace(url, atlas)
    with admin.local() as server, tempfile.TemporaryDirectory(prefix="clusterpilot-dev-") as tmp:
        server.RequestHandlerClass = DevHandler
        entry = private_entry(server, tmp, port, key)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            print("本机开发版 · 右上角「测试实验室」可查题库和批次对比。按 Control+C 结束。", flush=True)
            if not auto_open or not webbrowser.open(entry.as_uri()):
                print("请在三分钟内用本机浏览器打开一次性入口", entry, flush=True)
                print("仅查看工作区（不含实验室）", url + ("?view=atlas" if atlas else ""), flush=True)
            for _ in sys.stdin:
                pass
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    def stop(*_):
        raise KeyboardInterrupt

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", action="store_true")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    try:
        launch(args.atlas, not args.no_open)
    except KeyboardInterrupt:
        pass
    except ValueError as error:
        raise SystemExit(str(error))
