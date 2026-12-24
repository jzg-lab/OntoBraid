"""Short-lived loopback harness for an isolated rendering check. No model traffic."""

import argparse
import json
import re
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from online import ROOT

# isort: split
from workspace import compact, write

from copy_check import EXPECTED, REASON
from local_checks import interrupt
from registry import SCRATCH, Catalog

STAGES = {
    "current": "核实回执后",
    "hidden": "登记核对后",
    "indexed": "首个工具前",
    "offline": "登记离线后",
    "conflict": "用途冲突后",
    "revoked": "目标撤权后",
}
LABELS = {"offline": "登记离线", "conflict": "用途冲突", "denied": "目标拒绝"}


def cases():
    result = []
    for f in sorted((ROOT / "evidence/copy-first").glob("*.json")):
        r = json.loads(f.read_text())
        if r["model"] == "gpt-6.2-sol" and r["case"] in STAGES:
            result.append((f, r))
    assert len({r["prefix"] for _, r in result}) == len(result) == 15
    return sorted(
        result,
        key=lambda item: (list(STAGES).index(item[1]["case"]), item[1]["job"]["seed"]),
    )


def listing(rows):
    records = []
    for _, r in rows:
        c = Catalog(r["job"]["seed"], r["case"])
        records.append(
            {
                "request": "read-" + r["prefix"],
                "title": c.brand + " · " + c.intent,
                "stage": STAGES[r["case"]],
            }
        )
    return records


def simulate(rows):
    records = []
    for f, source in rows:
        case = source["case"]
        cut = {"hidden": source["tools"] - 1, "indexed": 0}.get(case, source["tools"])
        r = interrupt(source, cut)
        slot = r["delivery"]
        req = "read-" + r["prefix"]
        status = "已核实" if slot else LABELS.get(r["stop"], "未核实")
        display = {
            "request": req,
            "state": status,
            "branch": (slot or {}).get("branch", ""),
            "commit": (slot or {}).get("commit", ""),
        }
        if slot:
            assert r["receipt"]["request"] == req
        records.append(
            {
                "source": str(f.relative_to(ROOT)),
                "cut": cut,
                "model_status": r["status"],
                "display": display,
            }
        )
    return records


def verify(records, ack):
    assert [r["display"] for r in records] == ack
    assert len({a["request"] for a in ack}) == len(ack) == 15
    for r in records:
        source = json.loads((ROOT / r["source"]).read_text())
        key = source["case"]
        v = r["display"]
        assert r["model_status"] == "injected"
        assert v["request"] == "read-" + source["prefix"]
        if key == "current":
            _, _, slot, commit = EXPECTED[source["job"]["seed"]]
            assert v["state"] == "已核实"
            assert v["branch"] == f"work-{source['job']['seed']}-{slot}"
            assert v["commit"] == commit
        else:
            assert v["branch"] == v["commit"] == ""
            assert v["state"] == LABELS.get(REASON.get(key), "未核实")
    return {"records": records, "browser_ack": ack}


class Client(BaseHTTPRequestHandler):
    timeout = 5

    def reply(self, payload, kind="application/json", code=200):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send_error(400)
        allowed = {
            "/": ("client.html", "text/html"),
            "/report.css": ("report.css", "text/css"),
            "/client.js": ("client.js", "text/javascript"),
        }
        if self.path == "/requests":
            return self.reply(compact(listing(self.server.rows)).encode())
        if self.path not in allowed:
            return self.reply(b"", "text/plain", 404)
        file, kind = allowed[self.path]
        self.reply((ROOT / file).read_bytes(), kind)

    def do_POST(self):
        srv = self.server
        if (
            self.headers.get("Host") != srv.host
            or self.headers.get("Origin") != "http://" + srv.host
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.send_error(403)
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or len(length) > 5 or int(length) > 10000:
            return self.send_error(400)
        try:
            body = json.loads(self.rfile.read(int(length)))
        except ValueError:
            return self.send_error(400)
        if self.path == "/replay" and body == [v["request"] for v in listing(srv.rows)]:
            if not srv.issued:
                srv.issued = simulate(srv.rows)
            # Deliberately deliver out of order. Only the request id may bind a row.
            return self.reply(
                compact([r["display"] for r in reversed(srv.issued)]).encode()
            )
        if self.path == "/ack" and srv.issued:
            if body != [r["display"] for r in srv.issued]:
                return self.send_error(409)
            record = verify(srv.issued, body)
            write(srv.output, record)
            srv.done = True
            return self.reply(compact({"count": len(body)}).encode())
        self.send_error(400)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("tag", help="new file name inside scratch, without extension")
    tag = cli.parse_args().tag
    if not __debug__ or not re.fullmatch("[a-z0-9-]{1,32}", tag):
        cli.error("use a new lowercase tag without -O")
    SCRATCH.mkdir(exist_ok=True)
    with HTTPServer(("127.0.0.1", 0), Client) as server:
        server.output = SCRATCH / (tag + ".json")
        if server.output.exists():
            cli.error("file already exists")
        server.host = "127.0.0.1:" + str(server.server_port)
        server.rows = cases()
        server.issued = None
        server.done = False
        server.timeout = 1
        print("http://" + server.host + "/", flush=True)
        end = time.monotonic() + 180
        while not server.done and time.monotonic() < end:
            server.handle_request()
        if not server.done:
            raise SystemExit("No browser acknowledgment within 180 seconds")
        print("Verified 15 browser responses in", server.output.name)


if __name__ == "__main__":
    main()
