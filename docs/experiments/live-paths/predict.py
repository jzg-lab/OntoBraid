"""Run an isolated, fingerprinted local model. No labels or old responses."""

import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import http.client
from contextlib import contextmanager

from prepare import HERE
from lab import W, digest, unique
from answer import batch


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@contextmanager
def local(tag):
    config = json.loads((HERE.parent / "relations/results/host.json").read_text())[
        "graphbaseline"
    ]["model"]
    runtime = W / "host/artifacts/resource-pilot/runtime"
    server = runtime / "bin/llama-server"
    weights = runtime / "model.gguf"
    assert sha(server) == config["runtime"] and sha(weights) == config["weights"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    lease = W / "port"
    with (W / (tag + "-server.log")).open("xb") as log, lease.open("x") as handle:
        process = subprocess.Popen(
            [
                server,
                "-m",
                weights,
                "--offline",
                "-c",
                "32768",
                "-np",
                "8",
                "--host",
                "127.0.0.1",
                "--no-webui",
                "-a",
                "qwen2.5-1.5b-local",
                "--port",
                str(port),
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError("local server stopped")
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                try:
                    conn.request("GET", "/health")
                    if conn.getresponse().status == 200:
                        break
                except OSError:
                    pass
                finally:
                    conn.close()
                time.sleep(0.25)
            else:
                raise TimeoutError("local model not ready")
            assert process.poll() is None
            handle.write(str(port))
            handle.flush()
            yield
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            lease.unlink()


def run(tag, arms):
    # Each fresh run starts with an empty private prediction file.
    output = W / (tag + "-pred.jsonl")
    assert not output.exists()
    jobs = {}
    info = {}
    for arm in arms:
        p = W / (arm + ".jobs")
        info[arm] = sha(p)
        for row in unique(p).values():
            h = digest(row["prompt"])
            assert h == row["request"]
            jobs.setdefault(h, (h, row["prompt"], row.get("limit", 20), {}))
    with (W / (tag + "-inputs.json")).open("x") as f:
        json.dump(info, f, sort_keys=True)
    with local(tag):
        batch(list(jobs.values()), output)
    results = unique(output)
    assert results.keys() == jobs.keys()
    assert all(not r.get("error") and h == r["request"] for h, r in results.items())
    print(tag, "complete", len(results), flush=True)


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2:])
