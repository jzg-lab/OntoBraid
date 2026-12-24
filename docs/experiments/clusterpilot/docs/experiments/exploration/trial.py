"""Run one fresh assistant per cell. No retry, recovery, answer key, or fallback answer."""

import argparse
import getpass
import hashlib
import json
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import replica_sites
from guided import VIEWS
from host import CAP, HOPS, METHODS, ROOT, compact, width, workspace
from release import FIELDS, MENU, MODES, TASKS
from routing import DISCOVERY, HINT
from routing import METHODS as ROUTING
from sources import CASES
from wire import exchange, extend, initial

# isort: split

from provider import RemoteError, chat, transport
from workspace import write

REMOTE = ("gpt-6.2-sol", "gpt-6.2-astra")
LOCAL = "qwen2.5-1.5b-local"
STOP = ("HTTP 401", "HTTP 402", "HTTP 403", "HTTP 429")
LIMIT = 1800


def digest(value):
    return hashlib.sha256(compact(value).encode("utf8")).hexdigest()


def parse(content):
    try:
        obj = json.loads(content)
    except (ValueError, RecursionError):
        return None
    if not isinstance(obj, dict) or len(content) > 5000:
        return None
    if len(set(obj) - {"ask", "answer", "outside"}) or not obj:
        return None
    # Only structured tool parameters and report fields are archived.
    fields = {
        *FIELDS,
        *HINT,
        *MENU,
        "log",
        "change",
        "project",
        "graph",
        "find",
        "up",
        "more",
        "page",
        "relation",
        "direction",
        "walk",
        "bundle",
        "state",
        "via",
        "proof",
    }
    for key in ("ask", "answer"):
        if key not in obj:
            continue
        if not isinstance(obj[key], list) or len(obj[key]) > 16:
            return None
        for row in obj[key]:
            if not isinstance(row, dict) or set(row) - fields:
                return None
            for value in row.values():
                if not all(
                    isinstance(v, str) and re.fullmatch(r"[\w\- ·]{0,80}", v)
                    for v in (value if isinstance(value, list) else [value])
                ):
                    return None
    if "outside" in obj and (
        not isinstance(obj["outside"], str)
        or not re.fullmatch(r"[\w，、。 ]{0,80}", obj["outside"])
    ):
        return None
    if re.search(
        "(?i)bearer |sk-|authorization|reasoning|api_key|secret", compact(obj)
    ):
        return None
    return obj


def run(send, job, prefix):
    method = job["method"]
    history = initial(job)
    row = {
        "job": job,
        "prefix": prefix,
        "question": history[1]["content"],
        "status": "limit",
        "turns": [],
    }
    with workspace(job, prefix) as host:
        start = time.monotonic()
        for _ in range(CAP + 1):
            turn = {"input_digest": digest(history)}
            row["turns"].append(turn)

            def request(data, turn=turn):
                return exchange(send, data, turn, job)

            try:
                text, turn["usage"] = chat(request, job["model"], history, LIMIT)
            except RemoteError as exc:
                row["status"] = str(exc)
                break
            obj = parse(text)
            if obj is None:
                row["status"] = "format"
                break
            turn["action"] = obj
            if job.get("guided") and (("answer" in obj) != bool(host.called)):
                row["status"] = "format"
                break
            if "answer" in obj:
                row["status"] = "answer"
                break
            if set(obj) != {"ask"} or not 1 <= len(obj["ask"]) <= width(method):
                row["status"] = "format"
                break
            if len(obj["ask"]) + host.called > CAP:
                break
            before = time.monotonic()
            out = host.batch(obj["ask"])
            turn.update(reply=out, tool_ms=round(1000 * (time.monotonic() - before), 3))
            if (
                host.reader.stopped
                or any(x.get("error") == "budget" for x in out)
                or (job.get("guided") and "error" in out[0])
            ):
                row["status"] = "stopped"
                break
            extend(history, job, obj, out)
        row["elapsed_ms"] = round(1000 * (time.monotonic() - start))
    row["host"] = host.record()
    return row


def group_of(job):
    if job["method"] in VIEWS:
        return "views"
    if job["method"] in replica_sites.METHODS:
        return "copies" if job["case"] in replica_sites.CASES else "recheck"
    if job["method"] in DISCOVERY:
        return "discovery"
    if job.get("feedback"):
        return "feedback"
    if job.get("argument"):
        return "arguments"
    if job["method"] in HOPS:
        return "hops"
    return next(
        (key for key in ("guided", "version", "routing", "native") if job.get(key)),
        "text",
    )


def design(models, group="text"):
    if group == "feedback":
        jobs = [
            {
                "case": case,
                "method": "collect",
                "model": model,
                "native": True,
                "version": True,
                "argument": "named",
                "wording": wording,
                "feedback": variant,
            }
            for model in models
            for case in ("rice", "pearl", "clay")
            for wording in (1, 2)
            for variant in ("plain", "explicit")
        ]
        random.Random(3711).shuffle(jobs)
        return jobs
    cases = CASES
    methods = METHODS
    extras = {}
    if group == "hops":
        methods = HOPS
        cases = [name for name, c in CASES.items() if c.shape in ("small", "deep")]
    elif group == "guided":
        methods = ("flat", "grouped")
        extras["guided"] = True
    elif group == "views":
        methods = VIEWS
        cases = (*CASES, *replica_sites.CASES)
        extras["guided"] = True
    elif group in ("version", "arguments"):
        methods = MODES if group == "version" else ("generic", "named")
        cases = TASKS
        extras["version"] = True
    elif group in ("routing", "discovery"):
        methods = ROUTING if group == "routing" else DISCOVERY
        extras["routing"] = True
    elif group in ("copies", "recheck"):
        methods = replica_sites.METHODS
        cases = replica_sites.CASES if group == "copies" else CASES
        extras["routing"] = True
    if group not in ("text", "guided", "views"):
        extras["native"] = True
    jobs = []
    for model in models:
        for case in cases:
            for method in methods:
                job = {"case": case, "method": method, "model": model, **extras}
                if group == "arguments":
                    job.update(method="collect", argument=method)
                jobs.append(job)
    seeds = {
        "arguments": 1509,
        "hops": 1261,
        "guided": 3404,
        "version": 744,
        "native": 1774,
        "text": 9271,
        "routing": 1785,
        "discovery": 7653,
        "copies": 2734,
        "recheck": 2197,
        "views": 3831,
    }
    random.Random(seeds[group]).shuffle(jobs)
    return jobs


def batch(tag, send, models, workers, group):
    folder = ROOT / "evidence" / tag
    jobs = design(models, group)
    used = {
        json.loads(p.read_text())["prefix"]
        for p in (ROOT / "evidence").glob("*/*.json")
    }
    prefixes = random.SystemRandom().sample(
        [str(i) for i in range(1000, 10000) if str(i) not in used], len(jobs)
    )
    folder.mkdir(parents=True, exist_ok=False)

    def one(i):
        job = jobs[i]
        row = run(send, job, prefixes[i])
        write(folder / f"{i:03}.json", row)
        return (
            i,
            job["model"],
            job["method"],
            job["case"],
            row["host"]["tools"],
            row["status"],
        )

    print(tag, len(jobs), "scheduled", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = [pool.submit(one, i) for i in range(len(jobs))]
        failures = 0
        try:
            for task in as_completed(pending):
                result = task.result()
                print(*result, flush=True)
                failures = (
                    failures + 1
                    if result[-1] not in ("answer", "limit", "stopped", "format")
                    else 0
                )
                if result[-1] in STOP or failures >= 6:
                    print("batch halted by provider failures", flush=True)
                    break
        finally:
            for task in pending:
                task.cancel()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("tag")
    cli.add_argument("--local-port", type=int)
    mode = cli.add_mutually_exclusive_group()
    for flag in (
        "native",
        "version",
        "guided",
        "hops",
        "arguments",
        "routing",
        "feedback",
        "discovery",
        "copies",
        "recheck",
        "views",
    ):
        mode.add_argument(
            "--version-task" if flag == "version" else "--" + flag,
            dest="group",
            action="store_const",
            const=flag,
        )
    cli.set_defaults(group="text")
    args = cli.parse_args()
    if not __debug__ or not re.fullmatch("[a-z0-9-]{1,30}", args.tag):
        cli.error("require a new tag and enabled assertions")
    if args.group in ("guided", "views") and not args.local_port:
        cli.error("the guided experiment uses the local model")
    if args.local_port:
        from local_model import loopback

        batch(
            args.tag,
            lambda payload: loopback(args.local_port, payload),
            (LOCAL,),
            1,
            args.group,
        )
    else:
        if not sys.stdin.isatty():
            cli.error("terminal with hidden input required")
        batch(
            args.tag,
            transport(getpass.getpass("API key (hidden): ").strip()),
            REMOTE,
            3,
            args.group,
        )
