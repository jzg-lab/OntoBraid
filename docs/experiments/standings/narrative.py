"""Run summaries or twenty-excerpt comparisons in two 16K slots with the same reader."""

import concurrent.futures
import http.client
import json
import socket
import subprocess
import time
import sys
from contextlib import contextmanager

from measure import UP, W, byid, digest, sha


def complete(job):
    """Keep breadth/answer.py's request body. Allow for longer local summaries."""
    key, prompt, limit, _ = job
    start = time.monotonic()
    body = dict(
        model="qwen2.5-1.5b-local",
        temperature=0,
        seed=42,
        max_tokens=limit,
        messages=[dict(role="user", content=prompt)],
    )
    conn = http.client.HTTPConnection(
        "127.0.0.1", int((W / "port").read_text()), timeout=600
    )
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(body),
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("Local request failed", response.status)
        obj = json.loads(response.read())
        answer = obj["choices"][0]
        return dict(
            key=key,
            request=digest(prompt),
            prediction=answer["message"]["content"].strip(),
            finish=answer["finish_reason"],
            usage=obj["usage"],
            ms=round(1000 * (time.monotonic() - start)),
        )
    finally:
        conn.close()


@contextmanager
def server(tag):
    expected = json.loads((UP / "relations/results/host.json").read_text())[
        "graphbaseline"
    ]["model"]
    root = W / "host/artifacts/resource-pilot/runtime"
    exe = root / "bin/llama-server"
    model = root / "model.gguf"
    assert sha(exe) == expected["runtime"] and sha(model) == expected["weights"]
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    lease = W / "port"
    args = [
        exe,
        "-m",
        model,
        "--offline",
        "-c",
        "32768",
        "-np",
        "2",
        "--host",
        "127.0.0.1",
        "--no-webui",
        "-a",
        "qwen2.5-1.5b-local",
        "--port",
        str(port),
    ]
    with (W / (tag + "-server.log")).open("xb") as out, lease.open("x") as f:
        proc = None
        try:
            proc = subprocess.Popen(args, stdout=out, stderr=subprocess.STDOUT)
            for _ in range(120):
                if proc.poll() is not None:
                    raise RuntimeError("local model exited")
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                try:
                    c.request("GET", "/health")
                    if c.getresponse().status == 200:
                        break
                except OSError:
                    pass
                finally:
                    c.close()
                time.sleep(0.25)
            else:
                raise TimeoutError("local model not ready")
            assert proc.poll() is None
            f.write(str(port))
            f.flush()
            yield
        finally:
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            lease.unlink()


def run(name="narrative"):
    tag, limit, n_expected = {
        "narrative": ("answer-narrative", 1200, 100),
        "listwise": ("listwise", 64, 2000),
    }[name]
    src = W / (name + ".jobs")
    items = byid(src)
    jobs = []
    for x in items.values():
        req = digest(x["prompt"])
        assert req == x["request"] and x["limit"] == limit
        jobs.append((req, x["prompt"], limit, {}))
    assert len(jobs) == len({j[0] for j in jobs}) == n_expected
    with (W / (tag + "-inputs.json")).open("x") as stream:
        json.dump({name: sha(src)}, stream)
    path = W / (tag + "-pred.jsonl")
    with (
        path.open("x") as f,
        server(tag),
        concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool,
    ):
        for n, r in enumerate(pool.map(complete, jobs), 1):
            print(json.dumps(r, ensure_ascii=False), file=f, flush=True)
            assert not r.get("error"), r.get("error")
            assert r["usage"]["prompt_tokens"] + limit <= 16384
            if n % 5 == 0:
                print(n, "done", flush=True)
    assert byid(path).keys() == {t[0] for t in jobs}


if __name__ == "__main__":
    run(*sys.argv[1:])
