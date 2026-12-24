"""Shared metering for isolated trials. Raw model text is never logged."""

import getpass
import hashlib
import http.client
import json
import os
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TRIAL = os.environ.get("CLUSTERPILOT_TRIAL")
if TRIAL is not None and not re.fullmatch("[a-z0-9-]{1,40}", TRIAL):
    raise SystemExit("CLUSTERPILOT_TRIAL must be a short lowercase run name.")
SESSIONS = ROOT / "reruns" / TRIAL if TRIAL else ROOT / "evidence"
sys.path.insert(0, str(ROOT.parent / "cognition"))
from provider import RemoteError, chat, transport

sys.path.pop(0)

REMOTE = ("gpt-6.2-astra", "gpt-6.2-sol")
LOCAL = "qwen2.5-1.5b-local"
# Snapshot only for replay. The live front-end adapter reads the Rust asset.
DESCRIPTIONS = json.loads((ROOT / "tool-text.json").read_text())
COPY_RULE = "项目经 has_copy 连到副本，副本再直接或间接依赖该库，也算该项目间接依赖。"
assert COPY_RULE in DESCRIPTIONS["dependencies"]


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(compact(obj).encode()).hexdigest()


def replay_turn(saved, index, history, settings, limit):
    """Verify the same input as measured(). Only show.py requests a copy."""
    turn = saved["turns"][index]
    body = [history, settings, limit]
    assert turn["input"] == digest(body)
    if saved.get("inspect_turn") == index:
        # The harness extends history in place for the rest of the replay.
        saved["inspected"] = json.loads(compact(body))
    return turn


def local(payload):
    conn = http.client.HTTPConnection("127.0.0.1", 49573, timeout=110)
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(payload).encode(),
            {"Content-Type": "application/json"},
        )
        r = conn.getresponse()
        raw = r.read(1_000_000)
        if r.status != 200:
            raise RemoteError(f"HTTP {r.status}")
        return json.loads(raw)
    except (OSError, http.client.HTTPException, ValueError) as e:
        raise RemoteError(type(e).__name__) from None
    finally:
        conn.close()


def remote():
    if not sys.stdin.isatty():
        raise SystemExit("Use a terminal with hidden input.")
    return transport(getpass.getpass("API key (hidden): ").strip())


def safe(value):
    if isinstance(value, str):
        return (
            len(value) <= 160
            and bool(re.fullmatch(r"[\w ·，。:、/\-]*", value))
            and not re.search(
                r"(?i)bearer |sk-|authorization|reasoning|api_key|secret", value
            )
        )
    if isinstance(value, dict):
        return len(value) <= 32 and all(safe(k) and safe(v) for k, v in value.items())
    if isinstance(value, list):
        return len(value) <= 2048 and all(safe(v) for v in value)
    return value is None or type(value) in (bool, int)


def measured(send, model, messages, settings, limit, extract=None):
    turn = {"input": digest([messages, settings, limit])}

    def issue(payload):
        response = send({**payload, **settings})
        try:
            choice = response["choices"][0]
            finish = choice.get("finish_reason")
            turn["finish"] = (
                finish
                if finish in ("length", "stop", "tool_calls", "content_filter")
                else "other"
            )
            if extract:
                obj = extract(choice["message"])
                return dict(response, choices=[{"message": {"content": compact(obj)}}])
        except (
            KeyError,
            TypeError,
            ValueError,
            IndexError,
            AttributeError,
            RecursionError,
        ):
            return dict(response, choices=[{"message": {"content": "null"}}])
        return response

    before = time.monotonic()
    try:
        raw, turn["usage"] = chat(issue, model, messages, limit)
        if turn["usage"]["served"] != model:
            turn["error"] = "model_mismatch"
        elif turn.get("finish") in ("length", "content_filter"):
            turn["error"] = turn["finish"]
        else:
            answer = json.loads(raw)
            if not isinstance(answer, dict) or not safe(answer):
                turn["error"] = "format"
            else:
                turn["action"] = answer
    except RemoteError as e:
        turn["error"] = str(e)
    except (ValueError, TypeError, RecursionError):
        turn["error"] = "format"
    turn["ms"] = round((time.monotonic() - before) * 1000)
    return turn


def fields(props):
    return {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }


def schema(form):
    return {
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "result", "strict": True, "schema": form},
        }
    }


def read(file):
    return [json.loads(line) for line in file.read_text().splitlines()]


def schedule(cells, models, repeats, seed):
    jobs = []
    for iteration in range(repeats):
        batch = [
            dict(cell, model=m, repeat=iteration) for m in models for cell in cells
        ]
        random.Random(seed + iteration).shuffle(batch)
        jobs.extend(batch)
    return jobs


def run_batch(tag, jobs, run, send, workers):
    if not re.fullmatch("[a-z0-9-]{1,40}", tag) or not __debug__:
        raise SystemExit("Use a new lowercase tag and enabled assertions.")
    base = SESSIONS
    if not TRIAL and (ROOT / "evidence.sha256").exists():
        raise SystemExit(
            "For a new run, set CLUSTERPILOT_TRIAL to a new name; evidence is sealed."
        )
    base.mkdir(exist_ok=True, parents=True)
    output = base / (tag + ".jsonl")
    with (
        output.open("x", encoding="utf8") as stream,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):
        print(tag, len(jobs), "scheduled", flush=True)

        def one(n):
            job = jobs[n]
            return {"n": n, "job": job, **run(job, send)}

        queue = [pool.submit(one, n) for n in range(len(jobs))]
        failures = 0
        stopping = False
        try:
            for i, future in enumerate(as_completed(queue), 1):
                if future.cancelled():
                    continue
                row = future.result()
                stream.write(compact(row) + "\n")
                stream.flush()
                status = row["status"]
                if i % 12 == 0 or i == len(jobs) or i < 4:
                    print(i, len(jobs), status, flush=True)
                failures = (
                    failures + 1
                    if status.startswith("HTTP ")
                    or status in ("model_mismatch", "timeout", "TimeoutError")
                    else 0
                )
                if not stopping and (
                    failures >= 6
                    or status
                    in (
                        "HTTP 429",
                        "HTTP 401",
                        "HTTP 402",
                        "HTTP 403",
                        "model_mismatch",
                    )
                ):
                    print("Stopping new requests due to", status, flush=True)
                    stopping = True
                    for job in queue:
                        job.cancel()
        finally:
            for pending in queue:
                pending.cancel()
        return not stopping
