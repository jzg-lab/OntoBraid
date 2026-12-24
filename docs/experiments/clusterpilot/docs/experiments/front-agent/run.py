"""Interactive model harness, isolated from the offline answer key."""

import argparse
import getpass
import json
import random
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from adapter import TOOLS, Reader
from workspace import QUESTION, ROOT, SCRATCH, compact, fixture, write

sys.path.insert(0, str(ROOT.parent / "cognition"))
from provider import RemoteError, chat, transport


def context(group, lesson):
    prompt = TOOLS
    if group in ("B", "C"):
        prompt += "\n其他场景中发现的结构线索（须在本轮核实）" + compact(
            lesson["shape"]
        )
    if group == "C":
        prompt += "\n治理助手对该结构的说明（只作参考）" + lesson["advice"]
    return [
        {"role": "system", "content": prompt},
        {"role": "user", "content": QUESTION},
    ]


def session(send, model, path, case, group, index, prefix, lesson, reader=Reader):
    task = f"trial-{prefix}-{case}-{group}-{index}"
    messages = context(group, lesson)
    row = {
        "task": task,
        "case": case,
        "group": group,
        "model": model,
        "prefix": prefix,
        "turns": [],
        "status": "limit",
        "bytes": 0,
    }
    start = time.monotonic()
    with reader(path, task, case, prefix) as host:
        for _ in range(9):
            row["bytes"] += sum(len(m["content"].encode()) for m in messages)
            try:
                content, usage = chat(send, model, messages, 1400)
            except RemoteError as err:
                row["status"] = str(err)
                break
            turn = {"usage": usage}
            row["turns"].append(turn)
            try:
                action = json.loads(content)
            except ValueError:
                action = None
            if (
                not isinstance(action, dict)
                or len(content) > 3000
                or re.search("(?i)bearer |sk-|authorization|reasoning_content", content)
            ):
                row["status"] = "format"
                break
            turn["action"] = action
            if "answer" in action:
                row["status"] = "answer"
                break
            if host.calls >= 8:
                break
            before = time.monotonic()
            result = host.call(action)
            turn.update(
                reply=result, tool_ms=round(1000 * (time.monotonic() - before), 2)
            )
            messages.extend(
                [
                    {"role": "assistant", "content": compact(action)},
                    {"role": "user", "content": compact(result)},
                ]
            )
            if host.stopped:
                row["status"] = "stopped"
                break
    row.update(host.close_record(), elapsed_ms=round(1000 * (time.monotonic() - start)))
    return row


def run(args, send):
    folder = ROOT / "evidence" / args.tag
    lesson = json.loads((ROOT / "evidence/practice.json").read_text())["lesson"]
    jobs = [
        (c, g, i)
        for c in ("full", "limited", "paged")
        for g in "ABC"
        for i in range(1, args.repeat + 1)
    ]
    if args.retry:
        previous = ROOT / "evidence" / args.retry
        jobs = []
        for path in sorted(previous.glob("*.json")):
            old = json.loads(path.read_text())
            if old["model"] != args.model:
                raise ValueError("keep the same model")
            if old["status"] not in ("answer", "format", "limit", "stopped"):
                jobs.append((old["case"], old["group"], int(path.stem.split("-")[-1])))
        if not jobs and not args.continuation:
            raise ValueError("no transport failures to retest")
    if args.continuation:
        if not args.retry:
            jobs = []
        jobs.extend(("continuation", "A", i) for i in range(1, args.repeat + 1))
    rng = random.Random(2951)
    rng.shuffle(jobs)
    used = {
        int(json.loads(p.read_text())["prefix"])
        for p in (ROOT / "evidence").glob("*/*.json")
    }
    prefixes = random.SystemRandom().sample(
        [i for i in range(100, 1000) if i not in used], len(jobs)
    )
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        path = Path(tmp) / "trial"
        fixture(path)
        folder.mkdir(exist_ok=False)

        def one(n):
            c, g, i = jobs[n]
            row = session(send, args.model, path, c, g, i, str(prefixes[n]), lesson)
            write(folder / f"{c}-{g}-{i}.json", row)
            return (c, g, i, row["status"], row["tools"])

        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(one, n) for n in range(len(jobs))]
            for f in as_completed(futures):
                result = f.result()
                print(result, flush=True)
                if result[3] in ("HTTP 401", "HTTP 403", "HTTP 429"):
                    for pending in futures:
                        pending.cancel()
                    break


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("tag")
    cli.add_argument(
        "--recover-once",
        action="store_true",
        help="keep failures and retry transport errors once as separate sessions",
    )
    cli.add_argument(
        "--continuation",
        action="store_true",
        help="additional paged A trials with a bounded continuation",
    )
    cli.add_argument(
        "--retry", help="new conversations for only the prior run's transport failures"
    )
    cli.add_argument("--model", default="gpt-6.2-sol")
    cli.add_argument("--repeat", type=int, choices=range(1, 6), default=3)
    opts = cli.parse_args()
    if (
        not re.fullmatch("[a-z0-9-]{1,32}", opts.tag)
        or (opts.retry and not re.fullmatch("[a-z0-9-]{1,32}", opts.retry))
        or not re.fullmatch("[a-zA-Z0-9./_-]{1,80}", opts.model)
    ):
        cli.error("invalid run name")
    if not sys.stdin.isatty() or not __debug__:
        cli.error("run in terminal without -O")
    send = transport(getpass.getpass("API key (hidden): ").strip())
    run(opts, send)
    if opts.recover_once:
        paths = (ROOT / "evidence" / opts.tag).glob("*.json")
        status = {json.loads(p.read_text())["status"] for p in paths}
        if status & {
            "timeout",
            "ConnectionResetError",
            "RemoteDisconnected",
            "HTTP 502",
            "HTTP 503",
            "HTTP 504",
        } and not status & {"HTTP 401", "HTTP 403", "HTTP 429"}:
            opts.retry = opts.tag
            opts.tag += "-recovery"
            opts.continuation = False
            run(opts, send)
